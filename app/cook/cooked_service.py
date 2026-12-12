"""Cooked-meal lifecycle (v5.5): open a consume sheet, toggle it, confirm it.

The `CookedMeal` row is both the pending sheet and the permanent record: it is
created unconfirmed on the first ✅ tap, mutated by each checkbox tap, and
finalized by `confirm`. Only confirmed rows count as cooked anywhere, so an
abandoned sheet is an absence of knowledge rather than a claim that a meal was
skipped. Telegram caps callback_data at 64 bytes, which is why the checkbox set
lives here rather than in the payload.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import update
from sqlmodel import Session, col, select

from app.cook.models import ScoredCandidate
from app.cook.novelty import count_confirmed, recipe_key
from app.models import CookedMeal, CookSession, MealPlanEntry, PantryItem
from app.normalization import normalize
from app.pantry_service import ListFilter, list_active, set_terminal


@dataclass(frozen=True)
class ConsumeCandidate:
    item_id: int
    raw_name: str


@dataclass(frozen=True)
class CookedSheet:
    cooked_id: int
    recipe_title: str
    candidates: list[ConsumeCandidate]
    selected_ids: set[int]


@dataclass(frozen=True)
class ConfirmResult:
    eaten_names: list[str]
    skipped: int


def _selection_state(raw: str | None) -> tuple[list[int] | None, set[int]]:
    """Decode legacy plan selections and source-independent cook selections."""
    try:
        payload = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return None, set()
    if isinstance(payload, list):
        return None, {value for value in payload if isinstance(value, int)}
    if isinstance(payload, dict):
        candidate_ids = payload.get("candidate_ids", [])
        selected_ids = payload.get("selected_ids", [])
        return (
            [value for value in candidate_ids if isinstance(value, int)],
            {value for value in selected_ids if isinstance(value, int)},
        )
    return None, set()


def _cook_selection(candidate_ids: list[int], selected_ids: set[int]) -> str:
    return json.dumps(
        {
            "candidate_ids": candidate_ids,
            "selected_ids": sorted(selected_ids),
        },
        separators=(",", ":"),
    )


def _matching_items(
    session: Session, *, household_id: int, candidate: ScoredCandidate, today: date
) -> list[PantryItem]:
    """Active pantry rows the recipe uses — the complement of `shopping_list`."""
    recipe_norm = {normalize(i.name) for i in candidate.recipe.ingredients}
    return [
        item
        for item in list_active(
            session, household_id=household_id, f=ListFilter.default(), today=today
        )
        if item.expires_on >= today and item.normalized_name in recipe_norm
    ]


def _sheet(session: Session, row: CookedMeal, *, today: date) -> CookedSheet:
    assert row.id is not None
    _candidate_ids, selected = _selection_state(row.selection_json)
    candidates = [
        ConsumeCandidate(item_id=item.id, raw_name=item.raw_name)
        for item in _candidates_for(session, row, today=today)
        if item.id is not None
    ]
    known = {c.item_id for c in candidates}
    return CookedSheet(
        cooked_id=row.id,
        recipe_title=row.recipe_title,
        candidates=candidates,
        selected_ids=selected & known,
    )


def _candidates_for(
    session: Session, row: CookedMeal, *, today: date
) -> list[PantryItem]:
    candidate_ids, _selected = _selection_state(row.selection_json)
    if row.plan_entry_id is None and candidate_ids is not None:
        items = session.exec(
            select(PantryItem).where(
                col(PantryItem.id).in_(candidate_ids),
                PantryItem.household_id == row.household_id,
                PantryItem.status == "active",
                col(PantryItem.expires_on) >= today,
            )
        )
        by_id = {item.id: item for item in items}
        return [by_id[item_id] for item_id in candidate_ids if item_id in by_id]
    entry = (
        session.get(MealPlanEntry, row.plan_entry_id)
        if row.plan_entry_id is not None
        else None
    )
    if entry is None:
        return []
    candidate = ScoredCandidate.model_validate_json(entry.recipe_json)
    return _matching_items(
        session, household_id=row.household_id, candidate=candidate, today=today
    )


def open_sheet(
    session: Session, *, household_id: int, entry: MealPlanEntry, today: date
) -> CookedSheet:
    """Get-or-create the unconfirmed sheet for one planned day."""
    candidate = ScoredCandidate.model_validate_json(entry.recipe_json)
    key = recipe_key(candidate)
    existing = session.exec(
        select(CookedMeal).where(
            CookedMeal.household_id == household_id,
            CookedMeal.plan_entry_id == entry.id,
            CookedMeal.recipe_key == key,
            CookedMeal.confirmed_at.is_(None),  # type: ignore[union-attr]
        )
    ).first()
    if existing is not None:
        return _sheet(session, existing, today=today)

    matched = _matching_items(
        session, household_id=household_id, candidate=candidate, today=today
    )
    row = CookedMeal(
        household_id=household_id,
        source="plan",
        plan_entry_id=entry.id,
        recipe_key=key,
        recipe_title=candidate.recipe.title,
        cooked_on=today,
        selection_json=json.dumps([i.id for i in matched if i.id is not None]),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return _sheet(session, row, today=today)


def _chosen_candidate(cook: CookSession) -> ScoredCandidate | None:
    try:
        cards = [
            ScoredCandidate.model_validate(card)
            for card in json.loads(cook.candidates_json or "[]")
        ]
    except (TypeError, ValueError):
        return None
    if not cards:
        return None
    index = cook.chosen_index or 0
    return cards[index] if 0 <= index < len(cards) else cards[0]


def open_cook_sheet(
    session: Session, *, household_id: int, cook: CookSession, today: date
) -> CookedSheet:
    """Open the consume sheet for the selected result of an ad-hoc cook run."""
    if cook.household_id != household_id or cook.status != "done":
        raise ValueError("cook result is not available")
    candidate = _chosen_candidate(cook)
    if candidate is None:
        raise ValueError("cook result has no selected recipe")
    key = recipe_key(candidate)
    existing = session.exec(
        select(CookedMeal).where(
            CookedMeal.household_id == household_id,
            CookedMeal.source == "cook",
            CookedMeal.recipe_key == key,
            CookedMeal.confirmed_at.is_(None),  # type: ignore[union-attr]
        )
    ).first()
    if existing is not None:
        return _sheet(session, existing, today=today)

    matched = _matching_items(
        session, household_id=household_id, candidate=candidate, today=today
    )
    item_ids = [item.id for item in matched if item.id is not None]
    row = CookedMeal(
        household_id=household_id,
        source="cook",
        recipe_key=key,
        recipe_title=candidate.recipe.title,
        cooked_on=today,
        selection_json=_cook_selection(item_ids, set(item_ids)),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return _sheet(session, row, today=today)


def list_history(
    session: Session, *, household_id: int, limit: int = 20
) -> list[CookedMeal]:
    """Return confirmed household meals, newest first."""
    return list(
        session.exec(
            select(CookedMeal)
            .where(
                CookedMeal.household_id == household_id,
                CookedMeal.confirmed_at.is_not(None),  # type: ignore[union-attr]
            )
            .order_by(
                CookedMeal.cooked_on.desc(),  # type: ignore[union-attr]
                CookedMeal.confirmed_at.desc(),  # type: ignore[union-attr]
            )
            .limit(limit)
        ).all()
    )


def _recipe_is_current(session: Session, row: CookedMeal) -> bool:
    """A day swap keeps the entry ID but invalidates the old recipe's sheet."""
    if row.plan_entry_id is None:
        return True
    entry = session.get(MealPlanEntry, row.plan_entry_id, populate_existing=True)
    return entry is not None and recipe_key(
        ScoredCandidate.model_validate_json(entry.recipe_json)
    ) == row.recipe_key


def _load_row(
    session: Session, *, household_id: int, cooked_id: int
) -> CookedMeal | None:
    row = session.get(CookedMeal, cooked_id)
    if row is None or row.household_id != household_id or row.confirmed_at is not None:
        return None
    return row if _recipe_is_current(session, row) else None


def load_sheet(
    session: Session, *, household_id: int, cooked_id: int, today: date
) -> CookedSheet | None:
    row = _load_row(session, household_id=household_id, cooked_id=cooked_id)
    return None if row is None else _sheet(session, row, today=today)


def toggle(
    session: Session, *, household_id: int, cooked_id: int, item_id: int, today: date
) -> CookedSheet | None:
    row = _load_row(session, household_id=household_id, cooked_id=cooked_id)
    if row is None:
        return None
    candidate_ids, selected = _selection_state(row.selection_json)
    known_ids = {item.id for item in _candidates_for(session, row, today=today)}
    if item_id not in known_ids:
        return _sheet(session, row, today=today)
    selected.symmetric_difference_update({item_id})
    row.selection_json = (
        json.dumps(sorted(selected))
        if candidate_ids is None
        else _cook_selection(candidate_ids, selected)
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return _sheet(session, row, today=today)


def confirm(
    session: Session,
    *,
    household_id: int,
    cooked_id: int,
    today: date,
    now: datetime,
    consume: bool = True,
    user_id: int | None = None,
) -> ConfirmResult | None:
    """Claim the sheet, eat the still-available selections and commit once.

    `consume=False` is the "Nothing used" path — records the meal, touches no
    pantry row.
    """
    eaten: list[str] = []
    skipped = 0
    try:
        claimed = session.connection().execute(
            update(CookedMeal)
            .where(
                col(CookedMeal.id) == cooked_id,
                col(CookedMeal.household_id) == household_id,
                col(CookedMeal.confirmed_at).is_(None),
            )
            .values(confirmed_at=now, cooked_on=today)
        )
        if claimed.rowcount != 1:
            session.rollback()
            return None
        # Refresh the recipe, selections and pantry after acquiring the write lock.
        session.expire_all()
        row = session.get(CookedMeal, cooked_id)
        assert row is not None
        if not _recipe_is_current(session, row):
            session.rollback()
            return None
        if consume:
            _, selected_ids = _selection_state(row.selection_json)
            by_id = {item.id: item for item in _candidates_for(session, row, today=today)}
            for item_id in sorted(selected_ids):
                item = by_id.get(item_id)
                if item is None:
                    skipped += 1
                    continue
                result = set_terminal(session, item, "eaten", today=today, user_id=user_id)
                if result.applied:
                    eaten.append(item.raw_name)
                else:
                    skipped += 1
        session.commit()
    except Exception:
        session.rollback()
        raise
    return ConfirmResult(eaten_names=eaten, skipped=skipped)


__all__ = [
    "ConfirmResult",
    "ConsumeCandidate",
    "CookedSheet",
    "confirm",
    "count_confirmed",
    "list_history",
    "load_sheet",
    "open_cook_sheet",
    "open_sheet",
    "toggle",
]
