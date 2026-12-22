from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from datetime import date

from sqlmodel import Session

from app.cook.llm import SelectionLLMClient
from app.cook.logic import shopping_list
from app.cook.models import Purpose, RecipeCandidate, ScoredCandidate
from app.cook.novelty import list_recent_cooks
from app.cook.ranking import RecipeRanking
from app.cook.recipe_source import RecipeSource, build_criteria
from app.cook.session_service import CookSearch, accrue_cost
from app.models import CookSession, PantryItem
from app.pantry_service import ListFilter, active_pantry_names, list_active
from app.profile_service import FoodProfile

log = logging.getLogger(__name__)

MIN_USABLE_ITEMS = 3
COOK_COST_CEILING_MICROS = 100_000


class NotEnoughItems(Exception):
    pass


def _over_ceiling(cook: CookSession) -> bool:
    return (cook.llm_cost_micros_usd or 0) > COOK_COST_CEILING_MICROS


def _ingredient_names(candidate: RecipeCandidate) -> list[str]:
    return [ingredient.name for ingredient in candidate.ingredients]


def _item_payload(item: PantryItem, *, today: date) -> dict:
    return {
        "id": item.id,
        "name": item.normalized_name,
        "raw_name": item.raw_name,
        "category": item.category,
        "qty": item.qty,
        "unit": item.unit,
        "expires_on": item.expires_on.isoformat(),
        "days_to_expiry": (item.expires_on - today).days,
    }


def _prompt_json(**payload) -> str:
    return json.dumps(payload, sort_keys=True)


def _purpose_of(cook: CookSession) -> Purpose:
    try:
        return Purpose(cook.purpose) if cook.purpose else Purpose.SURPRISE
    except ValueError:
        return Purpose.SURPRISE


def _remaining_cost_budget(cook: CookSession) -> int:
    return max(0, COOK_COST_CEILING_MICROS - (cook.llm_cost_micros_usd or 0))


def _available_items(session: Session, *, household_id: int, today: date) -> dict[int, PantryItem]:
    items = list_active(session, household_id=household_id, f=ListFilter.default(), today=today)
    return {item.id: item for item in items if item.id is not None and item.expires_on >= today}


def _selected_ids(ids: Iterable[int], available: dict[int, PantryItem]) -> list[int]:
    # Count separate lots of the same food, but never count one lot twice.
    return list(dict.fromkeys(item_id for item_id in ids if item_id in available))


def _stored_candidates(cook: CookSession) -> list[ScoredCandidate]:
    try:
        raw_cards = json.loads(cook.candidates_json or "[]")
    except (TypeError, ValueError):
        return []
    out: list[ScoredCandidate] = []
    for card in raw_cards:
        try:
            out.append(ScoredCandidate.model_validate(card))
        except ValueError:
            continue
    return out


def _save_results(
    session: Session, cook: CookSession, cards: list[ScoredCandidate],
    *, search: CookSearch | None, offset: int | None = None,
) -> None:
    encoded = json.dumps([candidate.model_dump() for candidate in cards])
    if search is not None:
        search.stage(encoded, offset=offset)
        return
    cook.candidates_json = encoded
    cook.chosen_index = 0
    if offset is not None:
        cook.search_offset = offset
    session.add(cook)
    session.commit()


async def run_cook(
    session: Session,
    *,
    cook: CookSession,
    profile: FoodProfile,
    selection_llm: SelectionLLMClient,
    source: RecipeSource,
    today: date,
    search: CookSearch | None = None,
) -> list[ScoredCandidate]:
    item_by_id = _available_items(session, household_id=cook.household_id, today=today)
    if len(item_by_id) < MIN_USABLE_ITEMS:
        raise NotEnoughItems("not enough active pantry items to cook")

    selected_ids = _selected_ids(json.loads(cook.selected_item_ids or "[]"), item_by_id)
    if not selected_ids:
        profile_json = profile.model_dump()
        selection_prompt = _prompt_json(
            items=[_item_payload(item, today=today) for item in item_by_id.values()],
            meal_type=cook.meal_type,
            cuisine=cook.cuisine,
            profile=profile_json,
            purpose=_purpose_of(cook).value,
            today=today.isoformat(),
        )
        selected, selection_cost = await selection_llm.select_items(prompt=selection_prompt)
        accrue_cost(session, cook=cook, add_micros=selection_cost)
        if search is not None and not search.is_current():
            return []

        selected_ids = _selected_ids(selected.item_ids, item_by_id)
        if not selected_ids:
            selected_ids = list(item_by_id)
        cook.selected_item_ids = json.dumps(selected_ids)
        session.add(cook)
        session.commit()

        if _over_ceiling(cook):
            log.warning("cook_cost_ceiling_after_selection", extra={"cook_id": cook.id})
            return []

    return await _search_page(
        session, cook=cook, profile=profile, source=source, today=today, search=search,
        selected_items=[item_by_id[item_id] for item_id in selected_ids], more=False,
    )


async def run_cook_more(
    session: Session,
    *,
    cook: CookSession,
    profile: FoodProfile,
    source: RecipeSource,
    today: date,
    search: CookSearch | None = None,
) -> list[ScoredCandidate]:
    """Regenerate: page past already-shown results, keeping old cards on failure."""
    if _over_ceiling(cook):
        log.warning("cook_cost_ceiling_before_more", extra={"cook_id": cook.id})
        return []

    item_by_id = _available_items(session, household_id=cook.household_id, today=today)
    selected_ids = _selected_ids(json.loads(cook.selected_item_ids or "[]"), item_by_id)
    if not selected_ids:
        return []

    return await _search_page(
        session, cook=cook, profile=profile, source=source, today=today, search=search,
        selected_items=[item_by_id[item_id] for item_id in selected_ids], more=True,
    )


async def _search_page(
    session: Session, *, cook: CookSession, profile: FoodProfile, source: RecipeSource,
    today: date, search: CookSearch | None, selected_items: list[PantryItem], more: bool,
) -> list[ScoredCandidate]:
    # Keep the offset outside the ORM until after the provider has responded.
    # Autoflushing it here would hold SQLite's writer across the network call.
    offset = (cook.search_offset or 0) + (6 if more else 0)
    ranking = RecipeRanking.for_household(
        session, household_id=cook.household_id, today=today, exclusions=profile.exclusions,
    )
    criteria = build_criteria(
        include_ingredients=[item.normalized_name for item in selected_items],
        meal_type=cook.meal_type,
        cuisine=cook.cuisine,
        purpose=_purpose_of(cook),
        profile=profile,
        offset=offset,
        steering=ranking.steering,
    )
    sourced, cost = await source.search(
        criteria, remaining_cost_micros=_remaining_cost_budget(cook)
    )
    accrue_cost(session, cook=cook, add_micros=cost)
    if search is not None and not search.is_current():
        return []
    if more and _over_ceiling(cook):
        log.warning("cook_cost_ceiling_after_more_search", extra={"cook_id": cook.id})
        sourced = []

    previous = _stored_candidates(cook) if more else []
    scored = ranking.rank(
        sourced,
        lots=((item.normalized_name, (item.expires_on - today).days) for item in selected_items),
        taken_ids={card.external_id for card in previous if card.external_id},
        cooks=list_recent_cooks(session, household_id=cook.household_id, today=today),
    ) if sourced else []
    if not scored:
        if more:
            # Advance on a real miss, never on an undelivered page.
            cook.search_offset = offset
            session.commit()
        return []

    # Shopping uses the entire live pantry, including stock outside the selection.
    scored[0].shopping_list = shopping_list(
        recipe_names=_ingredient_names(scored[0].recipe),
        pantry_normalized=active_pantry_names(session, household_id=cook.household_id, today=today),
    )
    _save_results(
        session, cook, [*scored, *previous], search=search, offset=offset if more else None,
    )
    return scored
