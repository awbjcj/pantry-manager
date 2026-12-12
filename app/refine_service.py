from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

from sqlmodel import Session

from app.billing import meter
from app.cache import put_cached
from app.messaging.identity_service import AuthorizationStamp, stamped_user
from app.models import PantryItem, Receipt

# The shelf-life search contract now lives in its own module. Re-exported here so
# existing `from app.refine_service import ShelfLifeSearchResult, ...` callers and
# tests keep working; new code should import from app.shelf_life_search.
from app.shelf_life_search import (  # noqa: F401
    SEARCH_MIN_CONFIDENCE,
    SHELF_LIFE_DAYS_MAX,
    SHELF_LIFE_DAYS_MIN,
    ShelfLifeSearchClient,
    ShelfLifeSearchResult,
    resolve_search_days,
)
from app.storage_state import DEFAULT, compute_expiry


@dataclass(frozen=True)
class RefineResult:
    updated_ids: list[int]
    total_cost_micros: int | None


async def refine_receipt_items(
    session: Session,
    search: ShelfLifeSearchClient,
    *,
    household_id: int,
    item_ids: list[int],
    today: date,
    may_update: Callable[[], bool] | None = None,
) -> RefineResult:
    from app.pantry_service import (
        is_untouched,  # local import to avoid circular at module level
    )

    # Snapshot phase: pick the items eligible at the start and capture the plain
    # values the search needs, so the concurrent phase never touches the Session
    # (SQLAlchemy sessions are not safe to use across concurrent coroutines).
    # Items already touched here are skipped before any search is fired, so they
    # cost nothing.
    snapshots: list[tuple[int, str, str | None]] = []
    for item_id in item_ids:
        item = session.get(PantryItem, item_id)
        if item is None or item.household_id != household_id or not is_untouched(item):
            continue
        if item.storage != DEFAULT:
            continue
        snapshots.append((item_id, item.raw_name, item.category))

    if not snapshots:
        session.commit()
        return RefineResult([], None)

    # Fan-out phase: one shelf-life lookup per eligible item, concurrently, so a
    # multi-item receipt costs ~one round-trip of latency instead of N.
    results = await asyncio.gather(
        *(
            search.lookup_shelf_life(name=name, category=category)
            for _item_id, name, category in snapshots
        )
    )

    # Apply phase: sequential and single-session. Re-check is_untouched so a user
    # edit committed during the search is never clobbered; accrue search cost even
    # when the write is skipped, matching the pre-concurrency behaviour.
    costs = [r.cost_micros_usd for r in results if r.cost_micros_usd is not None]
    total_cost = sum(costs) if costs else None
    if may_update is not None and not may_update():
        return RefineResult([], total_cost)
    updated: list[int] = []
    for (item_id, name, category), result in zip(snapshots, results):
        days = resolve_search_days(result)
        if days is None:
            continue
        item = session.get(PantryItem, item_id, populate_existing=True)
        if item is None:
            continue
        # A rename or category correction leaves the item active, but the
        # search describes the old food and must not populate the new cache key.
        if (
            item.household_id != household_id
            or item.storage != DEFAULT
            or not is_untouched(item)
            or (item.raw_name, item.category) != (name, category)
        ):
            continue
        item.shelf_life_days = days
        item.shelf_life_source = "websearch"
        item.expires_on = compute_expiry(item)
        session.add(item)
        put_cached(
            session, household_id, item.normalized_name,
            days=days, category=item.category, confidence=result.confidence,
            source="llm", commit=False, replace_automatic=True,
        )
        assert item.id is not None
        updated.append(item.id)
    session.commit()
    return RefineResult(updated, total_cost)


def _accrue_receipt_cost(
    session: Session, receipt_id: int, add_micros: int | None, *,
    household_id: int, provider: str, now: datetime,
) -> Receipt | None:
    # Undo can delete the receipt during the search, but the provider still billed us.
    receipt = session.get(Receipt, receipt_id, populate_existing=True)
    if receipt is not None and receipt.household_id != household_id:
        receipt = None
    if not add_micros:
        return receipt
    if receipt is not None:
        receipt.llm_cost_micros_usd = (receipt.llm_cost_micros_usd or 0) + add_micros
        session.add(receipt)
    if meter.METERING_ENABLED:
        meter.commit(
            session, household_id=household_id, op="search", provider=provider,
            cost_micros=add_micros, charge_action=False, now=now,
        )
    else:
        session.commit()
    return receipt


def _refresh_summary_from_db(session, summary, receipt):
    for idx, item_id in enumerate(summary.inserted_item_ids):
        item = session.get(PantryItem, item_id)
        if (
            item is None
            or item.household_id != receipt.household_id
            or item.source_receipt_id != receipt.id
        ):
            continue
        summary.inserted_item_expires_on[idx] = item.expires_on
        summary.inserted_item_shelf_life_days[idx] = item.shelf_life_days


async def run_receipt_refine(
    session_factory,
    search: ShelfLifeSearchClient,
    *,
    item_ids: list[int],
    summary,
    authorization: AuthorizationStamp,
    receipt_id: int,
    provider: str,
    now: datetime,
    today: date,
) -> frozenset:
    with session_factory() as session:
        household_id = authorization.household_id
        receipt = session.get(Receipt, receipt_id)
        if (
            receipt is None
            or receipt.household_id != household_id
            or stamped_user(session, authorization) is None
        ):
            return frozenset()
        result = await refine_receipt_items(
            session, search, household_id=household_id, item_ids=item_ids, today=today,
            may_update=lambda: stamped_user(session, authorization) is not None,
        )
        receipt = _accrue_receipt_cost(
            session, receipt_id, result.total_cost_micros,
            household_id=household_id, provider=provider, now=now,
        )
        if receipt is None or not result.updated_ids:
            return frozenset()
        _refresh_summary_from_db(session, summary, receipt)
        return frozenset(result.updated_ids)


log = logging.getLogger(__name__)

SEARCH_SYSTEM_PROMPT = (
    "You research how long a grocery item stays good under normal home storage. "
    "Use web search to verify. Then reply with ONLY a JSON object: "
    '{"days": <int 1..730>, "confidence": <float 0..1>}. '
    "Use conservative estimates. No prose."
)


class AnthropicSearchClient(ShelfLifeSearchClient):
    def __init__(self, sdk, model: str, *, max_uses: int = 2):
        self._sdk = sdk
        self._model = model
        self._max_uses = max_uses

    async def lookup_shelf_life(self, *, name: str, category: str | None) -> ShelfLifeSearchResult:
        from app.llm import (  # local import avoids cycle
            _add_cost,
            _anthropic_search_cost_micros,
            _cost_micros,
            _reasoning_max_tokens,
        )
        prompt = f"Item: {name}" + (f" (category: {category})" if category else "")
        try:
            msg = await self._sdk.messages.create(
                model=self._model,
                max_tokens=_reasoning_max_tokens(self._model, 512),
                system=SEARCH_SYSTEM_PROMPT,
                tools=[{"type": "web_search_20250305", "name": "web_search",
                        "max_uses": self._max_uses}],
                messages=[{"role": "user", "content": prompt}],
            )
        except Exception as exc:  # noqa: BLE001 - search must degrade to unknown, not crash
            log.warning("search_transport_failed", extra={"error_class": type(exc).__name__})
            return ShelfLifeSearchResult(days=None, confidence=0.0, cost_micros_usd=None)

        cost = _add_cost(
            _cost_micros(msg, self._model), _anthropic_search_cost_micros(msg)
        )

        text = "".join(
            b.text for b in msg.content if getattr(b, "type", None) == "text"
        ).strip()
        try:
            data = json.loads(text[text.index("{"): text.rindex("}") + 1])
            return ShelfLifeSearchResult(
                days=int(data["days"]), confidence=float(data["confidence"]),
                cost_micros_usd=cost,
            )
        except Exception as exc:  # noqa: BLE001 - search must degrade to unknown, not crash
            log.warning("search_parse_failed", extra={"error_class": type(exc).__name__})
            return ShelfLifeSearchResult(days=None, confidence=0.0, cost_micros_usd=cost)
