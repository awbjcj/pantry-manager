"""Meal-plan orchestrator (v5.2): gather -> compose -> fetch-with-allocation -> persist.

WeekComposer falls back to heuristic composition. Each day searches the
configured recipe sources, which can include an LLM fallback. Reserve
ingredients used by earlier days and check expiry against the meal date.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Sequence
from datetime import date, datetime, timedelta

from sqlalchemy import update
from sqlmodel import Session, col, func, select

from app.cook.affinity import affinity, list_recent_signals, steering_summary
from app.cook.logic import (
    blended_score,
    expiry_utilization,
    violates_exclusions,
)
from app.cook.models import Purpose, ScoredCandidate
from app.cook.novelty import list_recent_cooks, novelty, recipe_key
from app.cook.recipe_source import build_criteria
from app.cook.service import MIN_USABLE_ITEMS, URGENT_DAYS
from app.models import MealPlan, MealPlanEntry, PantryItem
from app.normalization import normalize
from app.preference_service import build_preference_profile
from app.week_composer import DaySpec, heuristic_compose

log = logging.getLogger(__name__)

PLAN_PAGE = 6  # candidates per search page; swap advances offset by this
PLAN_COST_CEILING_MICROS = 150_000  # overwritten from Settings at bootstrap


class NotEnoughItemsToPlan(Exception):
    pass


def tonight_entry(
    session: Session, *, household_id: int, today: date
) -> MealPlanEntry | None:
    """The active plan's entry for today, if any."""
    return session.exec(
        select(MealPlanEntry)
        .join(MealPlan, MealPlan.id == MealPlanEntry.plan_id)  # type: ignore[arg-type]
        .where(
            MealPlan.household_id == household_id,
            MealPlan.status == "active",
            MealPlanEntry.date == today,
        )
    ).first()


def cancel_active_plans(session: Session, *, household_id: int, commit: bool = True) -> int:
    rows = session.execute(
        update(MealPlan)
        .where(
            col(MealPlan.household_id) == household_id, col(MealPlan.status) == "active"
        )
        .values(status="cancelled")
        .returning(col(MealPlan.id))
    ).all()
    if commit:
        session.commit()
    return len(rows)


def aggregate_shopping(entries: Sequence[MealPlanEntry]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for entry in entries:
        for name in json.loads(entry.shopping_json or "[]"):
            key = normalize(name)
            if key in seen:
                continue
            seen.add(key)
            out.append(name)
    return out


def _pantry_pool(session: Session, *, household_id: int, today: date) -> list[tuple[str, int]]:
    """Usable lots, earliest expiry first, with days remaining relative to today."""
    # Select only the live values. Previously loaded ORM objects can be stale
    # after another household member edits a lot during a recipe lookup.
    rows = session.exec(
        select(PantryItem.normalized_name, col(PantryItem.expires_on))
        .where(
            PantryItem.household_id == household_id,
            PantryItem.status == "active",
            col(PantryItem.expires_on) >= today,
        )
        .order_by(col(PantryItem.expires_on), col(PantryItem.id))
    )
    return [(name, (expires_on - today).days) for name, expires_on in rows]


def _allocate(
    pool: list[tuple[str, int]], candidate: ScoredCandidate,
) -> tuple[list[tuple[str, int]], list[str]]:
    """Reserve one earliest-expiring lot per ingredient and list the shortfall."""
    needed: dict[str, str] = {}
    for ingredient in candidate.recipe.ingredients:
        needed.setdefault(normalize(ingredient.name), ingredient.name)
    remaining = []
    for lot in pool:
        if needed.pop(lot[0], None) is None:
            remaining.append(lot)
    return remaining, list(needed.values())


def _score(
    sourced, *, urgent_names: list[str], signals, cooks, today: date, preferences=None,
) -> ScoredCandidate:
    names = [i.name for i in sourced.recipe.ingredients]
    expiry_use = expiry_utilization(recipe_names=names, urgent_names=urgent_names)
    candidate = ScoredCandidate(
        recipe=sourced.recipe,
        nutrition=sourced.nutrition,
        expiry_use=expiry_use,
        external_id=sourced.external_id,
        final_score=0.0,
    )
    return candidate.model_copy(
        update={
            "final_score": blended_score(
                health_0_1=sourced.nutrition.health_score / 100.0,
                expiry_use=expiry_use,
                deliciousness=sourced.recipe.deliciousness,
                affinity_0_1=affinity(
                    cuisine=sourced.recipe.cuisine, ingredient_names=names, signals=signals,
                    preferences=preferences,
                ),
                novelty_0_1=novelty(recipe_key(candidate), cooks, today),
            )
        }
    )


def _pick(
    sourced_list,
    *,
    exclusions,
    taken_ids: set[str],
    urgent_names: list[str],
    signals,
    cooks,
    today: date,
    preferences=None,
) -> ScoredCandidate | None:
    safe = [
        s
        for s in sourced_list
        if not violates_exclusions(
            [i.name for i in s.recipe.ingredients], exclusions=exclusions
        )
        and (s.external_id is None or s.external_id not in taken_ids)
    ]
    scored = sorted(
        (
            _score(s, urgent_names=urgent_names, signals=signals, cooks=cooks, today=today,
                   preferences=preferences)
            for s in safe
        ),
        key=lambda c: c.final_score,
        reverse=True,
    )
    return scored[0] if scored else None


async def _search_day(
    source,
    *,
    spec: DaySpec,
    include: list[str],
    profile,
    offset: int,
    remaining_cost_micros: int | None,
    steering: str | None = None,
    may_update: Callable[[], bool] | None = None,
):
    criteria = build_criteria(
        include_ingredients=include,
        meal_type="dinner",
        cuisine=spec.cuisine,
        purpose=Purpose(spec.purpose),
        profile=profile,
        offset=offset,
        steering=steering,
    )
    sourced, cost = await source.search(
        criteria, remaining_cost_micros=remaining_cost_micros
    )
    if not sourced and spec.cuisine is not None:  # relax cuisine once
        if may_update is not None and not may_update():
            return sourced, cost
        criteria = build_criteria(
            include_ingredients=include,
            meal_type="dinner",
            cuisine=None,
            purpose=Purpose(spec.purpose),
            profile=profile,
            offset=offset,
            steering=steering,
        )
        remaining_after = (
            None
            if remaining_cost_micros is None
            else max(0, remaining_cost_micros - (cost or 0))
        )
        more, extra = await source.search(
            criteria, remaining_cost_micros=remaining_after
        )
        return more, (cost or 0) + (extra or 0)
    return sourced, cost


async def build_plan(
    session: Session,
    *,
    household_id: int,
    days: int,
    profile,
    composer,
    source,
    today: date,
    chat_id: int,
    cost_ceiling_micros: int,
    created_at: datetime,
    may_update: Callable[[], bool] | None = None,
) -> tuple[MealPlan, list[MealPlanEntry]]:
    pantry = _pantry_pool(session, household_id=household_id, today=today)
    if len(pantry) < MIN_USABLE_ITEMS:
        raise NotEnoughItemsToPlan()

    cost = 0
    try:
        if composer is None:
            raise RuntimeError("composer disabled")
        specs = await composer.compose(
            pantry=pantry, profile=profile, days=days, today=today
        )
    except Exception as exc:  # noqa: BLE001 - composer is best-effort
        log.warning("plan_composer_failed", extra={"error_class": type(exc).__name__})
        specs = heuristic_compose(pantry=pantry, profile=profile, days=days)

    plan = MealPlan(
        household_id=household_id,
        start_date=today,
        days=days,
        chat_id=chat_id,
        created_at=created_at,
    )
    if may_update is not None and not may_update():
        return plan, []

    pool = pantry
    taken_ids: set[str] = set()
    meals: list[tuple[DaySpec, ScoredCandidate]] = []
    signals = list_recent_signals(session, household_id=household_id)
    preferences = build_preference_profile(session, household_id=household_id)
    cooks = list_recent_cooks(session, household_id=household_id, today=today)
    for spec in specs[:days]:
        # An item is usable through its expiry date, including the meal that day.
        pool = [pair for pair in pool if pair[1] >= spec.day_index]
        pool_names = [name for name, _ in pool]
        include = [f for f in spec.feature_items if normalize(f) in pool_names]
        if not include:
            include = pool_names[:2]
        remaining = max(0, cost_ceiling_micros - cost)
        sourced, day_cost = await _search_day(
            source,
            spec=spec,
            include=include,
            profile=profile,
            offset=0,
            remaining_cost_micros=remaining,
            steering=steering_summary(signals, preferences=preferences) or None,
            may_update=may_update,
        )
        cost += day_cost or 0
        if may_update is not None and not may_update():
            plan.cost_micros_usd = cost
            return plan, []
        urgent = [n for n, d in pool if d - spec.day_index <= URGENT_DAYS]
        candidate = _pick(
            sourced,
            exclusions=profile.exclusions,
            taken_ids=taken_ids,
            urgent_names=urgent,
            signals=signals,
            cooks=cooks,
            today=today,
            preferences=preferences,
        )
        if candidate is None:
            if cost > cost_ceiling_micros:
                break
            continue  # skip the day rather than fail the plan
        if candidate.external_id:
            taken_ids.add(candidate.external_id)
        pool, _ = _allocate(pool, candidate)
        meals.append((spec, candidate))
        if cost > cost_ceiling_micros:
            log.warning("plan_cost_ceiling", extra={"household_id": household_id})
            break

    plan.cost_micros_usd = cost
    if not meals:
        return plan, []

    # Publish only usable plans. Do all network work before taking SQLite's
    # write lock, then retire the previous plan and insert its replacement once.
    try:
        cancel_active_plans(session, household_id=household_id, commit=False)
        # Check again under SQLite's writer lock before publishing the replacement.
        if may_update is not None and not may_update():
            session.rollback()
            return plan, []
        plan.status = "active"
        session.add(plan)
        session.flush()
        assert plan.id is not None
        # Recompute gaps against the stock available when the plan is published.
        pool = _pantry_pool(session, household_id=household_id, today=today)
        entries = []
        for spec, candidate in meals:
            pool = [lot for lot in pool if lot[1] >= spec.day_index]
            pool, gap = _allocate(pool, candidate)
            entries.append(MealPlanEntry(
                plan_id=plan.id,
                day_index=spec.day_index,
                date=today + timedelta(days=spec.day_index),
                recipe_json=candidate.model_dump_json(),
                spec_json=spec.model_dump_json(),
                shopping_json=json.dumps(gap),
            ))
        session.add_all(entries)
        session.commit()
    except Exception:
        session.rollback()
        raise
    session.refresh(plan)
    for entry in entries:
        session.refresh(entry)
    return plan, entries


async def swap_day(
    session: Session,
    *,
    plan: MealPlan,
    entry: MealPlanEntry,
    profile,
    source,
    today: date,
    cost_ceiling_micros: int,
    may_update: Callable[[], bool] | None = None,
) -> MealPlanEntry | None:
    if plan.status != "active" or entry.plan_id != plan.id:
        return None
    spec = DaySpec.model_validate_json(entry.spec_json)
    siblings = session.exec(
        select(MealPlanEntry)
        .where(MealPlanEntry.plan_id == plan.id)
        .order_by(col(MealPlanEntry.date))
    ).all()
    taken_ids: set[str] = set()
    earlier: list[tuple[int, ScoredCandidate]] = []
    later: list[tuple[MealPlanEntry, ScoredCandidate]] = []
    for e in siblings:
        sibling = ScoredCandidate.model_validate_json(e.recipe_json)
        if sibling.external_id is not None:
            taken_ids.add(sibling.external_id)
        # Past meals are reflected in today's active stock. Reserving them
        # again would hide items restocked since those meals.
        if today <= e.date < entry.date:
            earlier.append(((e.date - today).days, sibling))
        elif e.date > entry.date >= today:
            later.append((e, sibling))

    offsets = {e.id: e.search_offset for e in siblings}
    next_offset = entry.search_offset + PLAN_PAGE
    meal_day = max(0, (entry.date - today).days)

    def available_lots() -> list[tuple[str, int]]:
        pool = _pantry_pool(session, household_id=plan.household_id, today=today)
        for day, recipe in earlier:
            pool = [lot for lot in pool if lot[1] >= day]
            pool, _ = _allocate(pool, recipe)
        return [lot for lot in pool if lot[1] >= meal_day]

    pantry_names = [name for name, _ in available_lots()]
    include = [f for f in spec.feature_items if normalize(f) in pantry_names]
    remaining = max(0, cost_ceiling_micros - (plan.cost_micros_usd or 0))
    signals = list_recent_signals(session, household_id=plan.household_id)
    preferences = build_preference_profile(session, household_id=plan.household_id)
    cooks = list_recent_cooks(session, household_id=plan.household_id, today=today)
    sourced, cost = await _search_day(
        source,
        spec=spec,
        include=include or pantry_names[:2],
        profile=profile,
        offset=next_offset,
        remaining_cost_micros=remaining,
        steering=steering_summary(signals, preferences=preferences) or None,
        may_update=may_update,
    )
    if may_update is not None and not may_update():
        return None
    # Take the write lock only after search. Preserve spend even when a
    # cancellation or another swap invalidated our recipe and stock snapshot.
    status = session.connection().execute(
        update(MealPlan)
        .where(col(MealPlan.id) == plan.id, col(MealPlan.household_id) == plan.household_id)
        .values(cost_micros_usd=func.coalesce(col(MealPlan.cost_micros_usd), 0) + (cost or 0))
        .returning(col(MealPlan.status))
    ).scalar_one_or_none()
    if may_update is not None and not may_update():
        session.rollback()
        return None
    current_offsets = dict(session.exec(
        select(MealPlanEntry.id, MealPlanEntry.search_offset)
        .where(MealPlanEntry.plan_id == plan.id)
    ).all())
    if status != "active" or offsets != current_offsets:
        session.commit()
        return None
    entry.search_offset = next_offset
    pool = available_lots()
    urgent = [n for n, d in pool if d - meal_day <= URGENT_DAYS]
    candidate = _pick(
        sourced,
        exclusions=profile.exclusions,
        taken_ids=taken_ids,
        urgent_names=urgent,
        signals=signals,
        cooks=cooks,
        today=today,
        preferences=preferences,
    )
    if candidate is None:
        session.commit()  # persist the advanced offset anyway
        return None
    entry.recipe_json = candidate.model_dump_json()
    # A swap can free a lot or take the last one from a later meal.
    for meal, recipe in [(entry, candidate), *later]:
        pool = [lot for lot in pool if lot[1] >= (meal.date - today).days]
        pool, gap = _allocate(pool, recipe)
        meal.shopping_json = json.dumps(gap)
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry
