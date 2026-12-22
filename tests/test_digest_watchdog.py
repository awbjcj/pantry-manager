from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from app.models import PantryItem, User
from app.scheduler import catch_up_missed_digests, send_digest_once

NOON = datetime(2026, 7, 8, 12)
TODAY = NOON.date()


def _seed_due_item(session_factory) -> None:
    with session_factory() as db:
        user = db.get(User, 1)
        assert user is not None
        db.add(
            PantryItem(
                household_id=user.household_id,
                raw_name="milk",
                normalized_name="milk",
                category="dairy",
                qty=1.0,
                purchased_on=TODAY - timedelta(days=1),
                shelf_life_days=2,
                shelf_life_source="llm",
                ingest_shelf_life_source="llm",
                expires_on=TODAY + timedelta(days=1),
                status="active",
                created_via="manual",
                created_at=datetime.now(UTC),
            )
        )
        db.commit()


@pytest.mark.asyncio
async def test_send_digest_marks_last_digest_date(session_factory):
    _seed_due_item(session_factory)
    bot = AsyncMock()
    for expected in (True, False):
        sent = await send_digest_once(
            user_id=1, bot=bot, session_factory=session_factory, now_provider=lambda tz: NOON,
        )
        assert sent is expected
    bot.send_message.assert_awaited_once()
    with session_factory() as db:
        assert db.get(User, 1).last_digest_date == TODAY


async def test_early_job_does_not_consume_a_silent_day(session_factory):
    bot = AsyncMock()
    assert not await send_digest_once(
        user_id=1, bot=bot, session_factory=session_factory,
        now_provider=lambda tz: NOON.replace(hour=7, minute=59),
    )
    with session_factory() as db:
        assert db.get(User, 1).last_digest_date is None
    _seed_due_item(session_factory)
    assert await send_digest_once(
        user_id=1, bot=bot, session_factory=session_factory,
        now_provider=lambda tz: NOON.replace(hour=8),
    )
    bot.send_message.assert_awaited_once()


@pytest.mark.asyncio
async def test_silent_day_also_marks_last_digest_date(session_factory):
    sent = await send_digest_once(
        user_id=1,
        bot=AsyncMock(),
        session_factory=session_factory,
        now_provider=lambda tz: NOON,
    )
    assert sent is False
    with session_factory() as db:
        assert db.get(User, 1).last_digest_date == TODAY


@pytest.mark.asyncio
async def test_catch_up_sends_missed_digest(session_factory):
    send = AsyncMock()
    count = await catch_up_missed_digests(
        session_factory=session_factory,
        send=send,
        now_provider=lambda tz: datetime(2026, 7, 8, 9, 30, tzinfo=UTC),  # past digest_hour 8
    )
    assert count == 1
    send.assert_awaited_once_with(1)


@pytest.mark.parametrize("field,value", [
    ("banned", True), ("membership_active", False), ("chat_id", None),
])
async def test_catch_up_skips_ineligible_recipients(session_factory, field, value):
    with session_factory() as db:
        user = db.get(User, 1)
        assert user is not None
        setattr(user, field, value)
        db.commit()
    send = AsyncMock()
    count = await catch_up_missed_digests(
        session_factory=session_factory,
        send=send,
        now_provider=lambda tz: datetime(2026, 7, 8, 9, 30, tzinfo=UTC),
    )
    assert count == 0
    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_catch_up_skips_before_digest_hour(session_factory):
    send = AsyncMock()
    count = await catch_up_missed_digests(
        session_factory=session_factory,
        send=send,
        now_provider=lambda tz: datetime(2026, 7, 8, 7, 0, tzinfo=UTC),
    )
    assert count == 0
    send.assert_not_awaited()


@pytest.mark.asyncio
async def test_catch_up_skips_already_sent_today(session_factory):
    with session_factory() as db:
        user = db.get(User, 1)
        user.last_digest_date = date(2026, 7, 8)
        db.add(user)
        db.commit()
    send = AsyncMock()
    count = await catch_up_missed_digests(
        session_factory=session_factory,
        send=send,
        now_provider=lambda tz: datetime(2026, 7, 8, 9, 30, tzinfo=UTC),
    )
    assert count == 0
    send.assert_not_awaited()
