from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlmodel import Session, create_engine, select

import app.bot as bot_mod
from app import handler_support
from app.billing import meter
from app.cache import get_cached
from app.client_set import PerUserClients
from app.correction_service import propose_add
from app.ingest_service import IngestSummary
from app.llm import LLMResult, ParsedItem, ParseResult, ProposedAddItem
from app.messaging.identity_service import AuthorizationStamp
from app.models import Household, PantryItem, QuotaUsage, Receipt, User
from app.pantry_service import compute_stats, move_to_storage, undo_receipt
from app.refine_service import (
    SEARCH_MIN_CONFIDENCE,
    AnthropicSearchClient,
    ShelfLifeSearchResult,
    _accrue_receipt_cost,
    refine_receipt_items,
    resolve_search_days,
    run_receipt_refine,
)
from tests.fakes import FakeLLMClient, FakeSearchClient, FakeTextLLMClient


def test_resolve_accepts_confident_in_range():
    r = ShelfLifeSearchResult(days=14, confidence=0.9, cost_micros_usd=500)
    assert resolve_search_days(r) == 14


def test_resolve_rejects_low_confidence():
    r = ShelfLifeSearchResult(
        days=14, confidence=SEARCH_MIN_CONFIDENCE - 0.01, cost_micros_usd=500
    )
    assert resolve_search_days(r) is None


@pytest.mark.parametrize("confidence", [float("nan"), float("inf"), 1.01])
def test_resolve_rejects_invalid_confidence(confidence):
    result = ShelfLifeSearchResult(days=14, confidence=confidence, cost_micros_usd=500)
    assert resolve_search_days(result) is None


def test_resolve_rejects_out_of_range_or_missing():
    assert (
        resolve_search_days(
            ShelfLifeSearchResult(days=None, confidence=0.9, cost_micros_usd=0)
        )
        is None
    )
    assert (
        resolve_search_days(
            ShelfLifeSearchResult(days=0, confidence=0.9, cost_micros_usd=0)
        )
        is None
    )
    assert (
        resolve_search_days(
            ShelfLifeSearchResult(days=999, confidence=0.9, cost_micros_usd=0)
        )
        is None
    )


@pytest.fixture
def session(user_engine):
    with Session(user_engine) as db:
        yield db


def _item(session, name, *, days=5, status="active", source="llm", rid=None):
    item = PantryItem(
        household_id=1,
        raw_name=name,
        normalized_name=name.lower(),
        category="dairy",
        qty=1.0,
        unit=None,
        purchased_on=date(2026, 5, 28),
        shelf_life_days=days,
        shelf_life_source=source,
        ingest_shelf_life_source="llm",
        expires_on=date(2026, 5, 28) + timedelta(days=days),
        status=status,
        created_via="receipt",
        source_receipt_id=rid,
        created_at=datetime.now(UTC),
    )
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@pytest.mark.asyncio
async def test_refine_updates_untouched_item_and_writes_cache(session):
    item = _item(session, "Kefir", days=7)
    assert item.id is not None
    search = FakeSearchClient(
        by_name={
            "Kefir": ShelfLifeSearchResult(
                days=14, confidence=0.9, cost_micros_usd=400
            ),
        }
    )
    result = await refine_receipt_items(
        session,
        search,
        household_id=1,
        item_ids=[item.id],
        today=date(2026, 5, 28),
    )
    assert result.updated_ids == [item.id]
    assert result.total_cost_micros == 400
    session.refresh(item)
    assert item.shelf_life_days == 14
    assert item.expires_on == date(2026, 5, 28) + timedelta(days=14)
    cached = get_cached(session, 1, "kefir")
    assert cached is not None and cached.days == 14


@pytest.mark.asyncio
async def test_refine_keeps_purchase_date_for_an_expired_default_item(session):
    item = _item(session, "Milk", days=7)
    assert item.id is not None
    today = date(2026, 6, 8)
    search = FakeSearchClient(
        default=ShelfLifeSearchResult(days=7, confidence=0.95, cost_micros_usd=100)
    )

    result = await refine_receipt_items(
        session, search, household_id=1, item_ids=[item.id], today=today,
    )

    session.refresh(item)
    assert result.updated_ids == [item.id]
    assert item.expires_on == date(2026, 6, 4)
    assert item.expires_on < today


@pytest.mark.asyncio
async def test_refine_skips_touched_items(session):
    corrected = _item(session, "Tofu", source="user_correction")
    eaten = _item(session, "Milk", status="eaten")
    assert corrected.id is not None and eaten.id is not None
    search = FakeSearchClient(
        default=ShelfLifeSearchResult(days=20, confidence=0.95, cost_micros_usd=100)
    )
    result = await refine_receipt_items(
        session,
        search,
        household_id=1,
        item_ids=[corrected.id, eaten.id],
        today=date(2026, 5, 28),
    )
    assert result.updated_ids == []
    assert search.calls == []


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["fridge", "frozen"])
async def test_refine_skips_items_already_moved_to_storage(session, state):
    item = _item(session, "Milk", days=7)
    assert item.id is not None
    today = date(2026, 6, 8)
    await move_to_storage(
        session, household_id=1, item_id=item.id, state=state, today=today,
    )
    expected = (item.shelf_life_days, item.expires_on, item.shelf_life_source)
    search = FakeSearchClient(
        default=ShelfLifeSearchResult(days=1, confidence=0.95, cost_micros_usd=100)
    )

    result = await refine_receipt_items(
        session, search, household_id=1, item_ids=[item.id], today=today,
    )

    session.refresh(item)
    assert (item.shelf_life_days, item.expires_on, item.shelf_life_source) == expected
    assert item.expires_on > today
    assert result.updated_ids == []
    assert result.total_cost_micros is None
    assert search.calls == []
    assert get_cached(session, 1, "milk") is None


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["fridge", "frozen"])
async def test_refine_preserves_storage_change_during_search(sqlite_db_path, state):
    engine = create_engine(f"sqlite:///{sqlite_db_path.as_posix()}")
    today = date(2026, 6, 8)
    try:
        with Session(engine) as session:
            session.add(Household(created_at=datetime.now(UTC)))
            session.commit()
            item = _item(session, "Milk", days=7)
            item_id = item.id
            assert item_id is not None

        class StoringSearch:
            async def lookup_shelf_life(self, *, name, category):
                # A separate request commits a storage move while refinement awaits.
                with Session(engine) as session:
                    await move_to_storage(
                        session, household_id=1, item_id=item_id,
                        state=state, today=today,
                    )
                return ShelfLifeSearchResult(
                    days=1, confidence=0.95, cost_micros_usd=100,
                )

        with Session(engine) as session:
            # Retain the old row in the identity map to exercise the refresh.
            original = session.get(PantryItem, item_id)
            assert original is not None and original.storage == "default"
            result = await refine_receipt_items(
                session, StoringSearch(), household_id=1,
                item_ids=[item_id], today=today,
            )

        with Session(engine) as session:
            stored = session.get(PantryItem, item_id)
            assert stored is not None
            expected_days = 7 if state == "fridge" else 90
            assert stored.storage == state
            assert stored.stored_on == today
            assert stored.shelf_life_days == expected_days
            assert stored.expires_on == today + timedelta(days=expected_days)
            assert stored.expires_on > today
            assert stored.shelf_life_source == f"{state}_foodkeeper"
            assert get_cached(session, 1, "milk") is None
        assert result.updated_ids == []
        assert result.total_cost_micros == 100
    finally:
        engine.dispose()


@pytest.mark.asyncio
async def test_refine_does_not_apply_search_for_original_name_after_correction(session):
    item = _item(session, "Kefir", days=7)
    assert item.id is not None

    class RenamingSearch:
        async def lookup_shelf_life(self, *, name, category):
            item.raw_name, item.normalized_name = "Yogurt", "yogurt"
            session.commit()
            return ShelfLifeSearchResult(days=14, confidence=0.95, cost_micros_usd=100)

    result = await refine_receipt_items(
        session, RenamingSearch(), household_id=1, item_ids=[item.id],
        today=date(2026, 5, 28),
    )

    assert result.updated_ids == []
    assert result.total_cost_micros == 100
    assert item.shelf_life_days == 7
    assert get_cached(session, 1, "yogurt") is None


@pytest.mark.asyncio
async def test_refine_skips_low_confidence_keeps_estimate(session):
    item = _item(session, "Brie", days=7)
    assert item.id is not None
    search = FakeSearchClient(
        default=ShelfLifeSearchResult(days=30, confidence=0.4, cost_micros_usd=200)
    )
    result = await refine_receipt_items(
        session,
        search,
        household_id=1,
        item_ids=[item.id],
        today=date(2026, 5, 28),
    )
    assert result.updated_ids == []
    session.refresh(item)
    assert item.shelf_life_days == 7


# ---------------------------------------------------------------------------
# Integration: handle_photo spawns background refine and edits the message
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "membership_change", [None, "during_download", "during_parse", "before_search", "during_search"]
)
async def test_handle_photo_spawns_refine_and_edits_message(
    monkeypatch, session_factory, membership_change, caplog
):
    monkeypatch.setattr(handler_support, "ALLOWED_TELEGRAM_USER_ID", 1)
    caplog.set_level("INFO", logger="app.handlers.meta")

    def rejoin():
        with session_factory() as session:
            user = session.get(User, 1)
            assert user is not None
            user.membership_generation += 1
            session.commit()

    # FakeLLMClient: returns one food item (Kefir, 7d, conf=0.9) → cache miss
    llm = FakeLLMClient(
        canned=LLMResult(
            parse=ParseResult(
                items=[
                    ParsedItem(
                        is_food=True,
                        name="Kefir",
                        category="dairy",
                        est_shelf_life_days=7,
                        confidence=0.9,
                        track_worthy=True,
                    )
                ]
            ),
            cost_micros_usd=100,
        )
    )

    # FakeSearchClient: returns 14d for any item
    search = FakeSearchClient(
        default=ShelfLifeSearchResult(days=14, confidence=0.95, cost_micros_usd=300)
    )

    # Stub bot with edit_message_text
    stub_bot = MagicMock()
    stub_bot.edit_message_text = AsyncMock()

    # spawn just captures the coroutine; does NOT run it
    captured: list = []

    # Stub message
    sent_msg = MagicMock()
    sent_msg.message_id = 99
    sent_msg.edit_text = AsyncMock()
    msg = MagicMock()
    msg.from_user = MagicMock(id=1)
    msg.chat = MagicMock(id=1, type="private")
    photo_obj = MagicMock()
    photo_obj.file_id = "fake_file_id"
    msg.photo = [photo_obj]
    msg.answer = AsyncMock(return_value=sent_msg)

    async def photo_downloader(file_id):
        if membership_change == "during_download":
            rejoin()
        return b"jpg"

    if membership_change == "during_parse":
        parse = llm.extract_items_from_image

        async def rejoin_during_parse(*args, **kwargs):
            rejoin()
            return await parse(*args, **kwargs)

        monkeypatch.setattr(llm, "extract_items_from_image", rejoin_during_parse)

    def now_provider(tz):
        return datetime(2026, 5, 28, tzinfo=UTC)

    await bot_mod.handle_photo(
        msg,
        session_factory=session_factory,
        now_provider=now_provider,
        clients=PerUserClients.for_tests(image=llm, search=search),
        photo_downloader=photo_downloader,
        spawn=captured.append,
        bot=stub_bot,
    )

    # The progress ack was sent once; the result was edited into it
    msg.answer.assert_awaited_once()
    if membership_change in {"during_download", "during_parse"}:
        assert llm.calls == ([] if membership_change == "during_download" else [b"jpg"])
        assert not captured
        sent_msg.edit_text.assert_not_awaited()
        with session_factory() as session:
            assert session.exec(select(Receipt)).all() == []
            assert session.exec(select(PantryItem)).all() == []
        return

    # Exactly one coroutine was captured (not yet run)
    assert len(captured) == 1

    if membership_change == "before_search":
        rejoin()
    elif membership_change == "during_search":
        lookup = search.lookup_shelf_life

        async def rejoin_during_search(**kwargs):
            rejoin()
            return await lookup(**kwargs)

        monkeypatch.setattr(search, "lookup_shelf_life", rejoin_during_search)

    await captured[0]
    assert all(not hasattr(record, "photo_file_id") for record in caplog.records)
    assert search.calls == ([] if membership_change == "before_search" else ["Kefir"])
    with session_factory() as session:
        usage = session.exec(select(QuotaUsage)).one()
        assert usage.cost_micros_used == (400 if search.calls else 100)
        assert (usage.receipts_used, usage.actions_used, usage.search_used) == (1, 0, 0)
    if membership_change:
        stub_bot.edit_message_text.assert_not_awaited()
        with session_factory() as session:
            assert session.exec(select(PantryItem)).one().shelf_life_days == 7
            receipt = session.exec(select(Receipt)).one()
            assert receipt.llm_cost_micros_usd == (400 if search.calls else 100)
        return

    # The bot should have edited the message
    stub_bot.edit_message_text.assert_awaited_once()
    call_kwargs = stub_bot.edit_message_text.await_args.kwargs
    edited_text = call_kwargs["text"]
    assert "Kefir" in edited_text
    assert "✓refined" in edited_text


@pytest.mark.asyncio
async def test_propose_add_uses_search_on_cache_miss(session):
    text_llm = FakeTextLLMClient(
        canned_add=(
            [
                ProposedAddItem(
                    name="Kefir",
                    explicit_user_expiry=False,
                    estimated_shelf_life_days=7,
                    confidence=0.9,
                )
            ],
            500,
        )
    )
    search = FakeSearchClient(
        default=ShelfLifeSearchResult(days=14, confidence=0.95, cost_micros_usd=200)
    )
    proposals, _ = await propose_add(
        session,
        llm=text_llm,
        household_id=1,
        user_text="kefir",
        today=date(2026, 5, 28),
        tz="America/Detroit",
        search=search,
    )
    assert proposals[0].payload.shelf_life_days == 14
    assert proposals[0].payload.shelf_life_source == "websearch"


@pytest.mark.asyncio
async def test_propose_add_skips_search_when_user_gave_expiry(session):
    text_llm = FakeTextLLMClient(
        canned_add=(
            [
                ProposedAddItem(
                    name="Kefir",
                    explicit_user_expiry=True,
                    shelf_life_days=3,
                    confidence=0.9,
                )
            ],
            500,
        )
    )
    search = FakeSearchClient(
        default=ShelfLifeSearchResult(days=14, confidence=0.95, cost_micros_usd=200)
    )
    proposals, _ = await propose_add(
        session,
        llm=text_llm,
        household_id=1,
        user_text="kefir keeps 3 days",
        today=date(2026, 5, 28),
        tz="America/Detroit",
        search=search,
    )
    assert proposals[0].payload.shelf_life_days == 3
    assert search.calls == []


@pytest.mark.asyncio
async def test_propose_add_no_search_client_uses_estimate(session):
    text_llm = FakeTextLLMClient(
        canned_add=(
            [
                ProposedAddItem(
                    name="Kumquat",
                    explicit_user_expiry=False,
                    estimated_shelf_life_days=9,
                    confidence=0.9,
                )
            ],
            500,
        )
    )
    proposals, _ = await propose_add(
        session,
        llm=text_llm,
        household_id=1,
        user_text="kumquat",
        today=date(2026, 5, 28),
        tz="America/Detroit",
    )
    # no search client passed -> falls through to LLM estimate (or default table if one exists)
    assert proposals[0].payload.shelf_life_days in (9,) or proposals[
        0
    ].payload.shelf_life_source in ("manual_fallback",)


@pytest.mark.asyncio
async def test_anthropic_search_client_parses_days_and_cost():
    msg = MagicMock()
    msg.content = [MagicMock(type="text", text='{"days": 14, "confidence": 0.9}')]
    msg.usage = MagicMock(input_tokens=100, output_tokens=10, server_tool_use=None)
    sdk = MagicMock()
    sdk.messages.create = AsyncMock(return_value=msg)
    client = AnthropicSearchClient(sdk=sdk, model="claude-sonnet-5-5")
    result = await client.lookup_shelf_life(name="Kefir", category="dairy")
    assert result.days == 14
    assert result.confidence == 0.9
    assert result.cost_micros_usd == 300  # 100*2 + 10*10 (Sonnet 5.5 pricing)


@pytest.mark.asyncio
async def test_anthropic_search_client_adds_web_search_tool_fee():
    msg = MagicMock()
    msg.content = [MagicMock(type="text", text='{"days": 14, "confidence": 0.9}')]
    msg.usage = MagicMock(
        input_tokens=100,
        output_tokens=10,
        server_tool_use=MagicMock(web_search_requests=1),
    )
    sdk = MagicMock()
    sdk.messages.create = AsyncMock(return_value=msg)
    client = AnthropicSearchClient(sdk=sdk, model="claude-sonnet-5-5")
    result = await client.lookup_shelf_life(name="Kefir", category="dairy")
    # 100*2 + 10*10 (Sonnet 5.5) + 10_000 ($10/1000 web_search_requests)
    assert result.cost_micros_usd == 300 + 10_000


@pytest.mark.asyncio
async def test_anthropic_search_client_handles_transport_error():
    sdk = MagicMock()
    sdk.messages.create = AsyncMock(side_effect=RuntimeError("boom"))
    client = AnthropicSearchClient(sdk=sdk, model="claude-sonnet-5-5")
    result = await client.lookup_shelf_life(name="Kefir", category=None)
    assert result.days is None
    assert result.confidence == 0.0
    assert result.cost_micros_usd is None


@pytest.mark.parametrize("metered", [False, True])
def test_accrued_search_cost_shows_in_stats(session, metered, monkeypatch):
    monkeypatch.setattr(meter, "METERING_ENABLED", metered)
    r = Receipt(
        household_id=1,
        photo_file_id="r1",
        purchase_date=date(2026, 5, 28),
        purchase_date_source="receipt",
        scanned_at=datetime.now(UTC),
        llm_cost_micros_usd=1000,
    )
    session.add(r)
    session.commit()
    assert r.id is not None
    _accrue_receipt_cost(
        session, r.id, 300, household_id=1, provider="anthropic", now=datetime.now(UTC)
    )
    session.rollback()  # Only committed spend should be visible.
    stats = compute_stats(session, household_id=1, now=datetime.now(UTC))
    assert stats.total_cost_micros_usd == 1300
    assert bool(session.exec(select(QuotaUsage)).all()) == metered


# ---------------------------------------------------------------------------
# Fix 1: /add inline websearch cost must flow into the proposal's cost_share
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_propose_add_search_cost_added_to_cost_share(session):
    text_llm = FakeTextLLMClient(
        canned_add=(
            [
                ProposedAddItem(
                    name="Kefir",
                    explicit_user_expiry=False,
                    estimated_shelf_life_days=7,
                    confidence=0.9,
                )
            ],
            500,
        )
    )
    search = FakeSearchClient(
        default=ShelfLifeSearchResult(days=14, confidence=0.95, cost_micros_usd=200)
    )
    proposals, _ = await propose_add(
        session,
        llm=text_llm,
        household_id=1,
        user_text="kefir",
        today=date(2026, 5, 28),
        tz="America/Detroit",
        search=search,
    )
    # single item: parse share 500 + search 200 = 700
    assert proposals[0].cost_share == 700


@pytest.mark.asyncio
async def test_propose_add_search_cost_when_parse_cost_unknown(session):
    text_llm = FakeTextLLMClient(
        canned_add=(
            [
                ProposedAddItem(
                    name="Kefir",
                    explicit_user_expiry=False,
                    estimated_shelf_life_days=7,
                    confidence=0.9,
                )
            ],
            None,
        )
    )  # unknown parse cost
    search = FakeSearchClient(
        default=ShelfLifeSearchResult(days=14, confidence=0.95, cost_micros_usd=200)
    )
    proposals, _ = await propose_add(
        session,
        llm=text_llm,
        household_id=1,
        user_text="kefir",
        today=date(2026, 5, 28),
        tz="America/Detroit",
        search=search,
    )
    assert proposals[0].cost_share == 200  # parse None -> just search cost


# ---------------------------------------------------------------------------
# Fix 2: refine_receipt_items must re-check is_untouched AFTER the search await
# ---------------------------------------------------------------------------


class _RemovingSearch:
    def __init__(self, session, item_id):
        self._session = session
        self._item_id = item_id
        self.calls = []

    async def lookup_shelf_life(self, *, name, category):
        self.calls.append(name)
        # simulate an undo/eaten committed during the search await
        target = self._session.get(PantryItem, self._item_id)
        target.status = "removed"
        self._session.add(target)
        self._session.commit()
        return ShelfLifeSearchResult(days=14, confidence=0.95, cost_micros_usd=100)


@pytest.mark.asyncio
async def test_refine_skips_item_touched_during_search(session):
    item = _item(session, "Kefir", days=7)  # _item helper already exists in this file
    assert item.id is not None
    search = _RemovingSearch(session, item.id)
    result = await refine_receipt_items(
        session,
        search,
        household_id=1,
        item_ids=[item.id],
        today=date(2026, 5, 28),
    )
    assert result.updated_ids == []  # write skipped after re-check
    assert result.total_cost_micros == 100  # but the search cost is still accrued
    session.refresh(item)
    assert item.shelf_life_days == 7  # estimate preserved
    assert item.status == "removed"


@pytest.mark.parametrize(
    "confidence,search_cost,undo_at,expected_days",
    [
        pytest.param(0.95, 300, None, 14, id="refreshed"),
        pytest.param(0.3, 200, None, 7, id="low-confidence-still-costs"),
        pytest.param(0.95, 300, "before", 7, id="undone-before-search"),
        pytest.param(0.95, 300, "during", 7, id="undone-during-search"),
    ],
)
async def test_run_receipt_refine(
    session_factory, confidence, search_cost, undo_at, expected_days, monkeypatch
):
    now = datetime(2026, 5, 28, tzinfo=UTC)
    today = now.date()
    with session_factory() as session:
        receipt = Receipt(
            household_id=1,
            photo_file_id="r1",
            purchase_date=today,
            purchase_date_source="receipt",
            scanned_at=now,
            llm_cost_micros_usd=1000,
        )
        session.add(receipt)
        session.flush()
        receipt_id = receipt.id
        item_id = _item(session, "Kefir", days=7, rid=receipt_id).id
        assert receipt_id is not None and item_id is not None
        if undo_at == "before":
            undo_receipt(session, household_id=1, receipt_id=receipt_id, now=now)

    summary = IngestSummary(
        receipt_id=receipt_id,
        inserted_food_count=1,
        inserted_item_ids=[item_id],
        inserted_item_names=["Kefir"],
        inserted_item_expires_on=[today + timedelta(days=7)],
        inserted_item_shelf_life_days=[7],
        purchase_date=today,
        cost_micros_usd=1000,
        uncached_item_ids=[item_id],
    )
    search = FakeSearchClient(
        default=ShelfLifeSearchResult(days=14, confidence=confidence, cost_micros_usd=search_cost)
    )
    if undo_at == "during":
        lookup = search.lookup_shelf_life

        async def undo_during_search(**kwargs):
            with session_factory() as session:
                undo_receipt(session, household_id=1, receipt_id=receipt_id, now=now)
            return await lookup(**kwargs)

        monkeypatch.setattr(search, "lookup_shelf_life", undo_during_search)

    refined = await run_receipt_refine(
        session_factory,
        search,
        item_ids=[item_id],
        summary=summary,
        authorization=AuthorizationStamp(user_id=1, household_id=1, generation=0),
        receipt_id=receipt_id,
        provider="anthropic",
        now=now,
        today=today,
    )
    assert refined == (frozenset({item_id}) if expected_days == 14 else frozenset())
    assert summary.inserted_item_shelf_life_days == [expected_days]
    assert summary.inserted_item_expires_on == [today + timedelta(days=expected_days)]
    with session_factory() as session:
        usage = session.exec(select(QuotaUsage)).one_or_none()
        if undo_at == "before":
            assert usage is None
            assert not search.calls
        else:
            assert usage is not None and usage.household_id == 1
            assert usage.period_start == now.replace(tzinfo=None)
            assert usage.cost_micros_used == search_cost
            assert (usage.receipts_used, usage.actions_used, usage.search_used) == (0, 0, 0)
        receipt = session.get(Receipt, receipt_id)
        if undo_at:
            assert receipt is None
        else:
            assert receipt is not None
            assert receipt.llm_cost_micros_usd == 1000 + search_cost
