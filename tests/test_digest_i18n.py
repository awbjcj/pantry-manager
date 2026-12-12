"""Daily digest delivery and membership checks around translation."""
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock

import pytest

from app.models import NotificationDestination, PantryItem, User
from app.scheduler import send_digest_once
from tests.fakes import FakeTranslationLLM

TODAY = date(2026, 5, 26)


def _seed_milk(session_factory, *, lang):
    with session_factory() as db:
        user = db.get(User, 1)
        assert user is not None
        user.lang = lang
        db.add(PantryItem(
            household_id=user.household_id,
            raw_name="Milk",
            normalized_name="milk",
            category="dairy",
            unit="gal",
            purchased_on=TODAY,
            shelf_life_days=0,
            shelf_life_source="llm",
            ingest_shelf_life_source="llm",
            expires_on=TODAY,
            created_via="manual",
            created_at=datetime.now(UTC),
        ))
        db.commit()


@pytest.mark.parametrize("lang,name", [("zh", "牛奶"), ("en", "Milk")])
async def test_digest_uses_recipient_language(session_factory, lang, name):
    _seed_milk(session_factory, lang=lang)
    bot = AsyncMock()
    sent = await send_digest_once(
        user_id=1,
        bot=bot,
        session_factory=session_factory,
        today_provider=lambda tz: TODAY,
        translation_llm=FakeTranslationLLM(table={"Milk": "牛奶"}) if lang == "zh" else None,
    )
    assert sent
    assert name in bot.send_message.await_args.kwargs["text"]


@pytest.mark.parametrize("change", ["rejoined", "opted_out", "banned", "chat_changed"])
async def test_digest_rechecks_recipient_after_translation(session_factory, change):
    _seed_milk(session_factory, lang="zh")

    async def translate(*, texts, lang):
        with session_factory() as db:
            user = db.get(User, 1)
            assert user is not None
            if change == "rejoined":
                user.membership_generation += 1
            elif change == "opted_out":
                db.add(NotificationDestination(
                    user_id=user.id, connection_id="legacy-telegram",
                    external_conversation_id=str(user.chat_id), opted_in=False,
                ))
            elif change == "banned":
                user.banned = True
            else:
                user.chat_id = 2
            db.commit()
        return ["牛奶"], 0

    bot = AsyncMock()
    llm = AsyncMock()
    llm.translate.side_effect = translate
    sent = await send_digest_once(
        user_id=1, bot=bot, session_factory=session_factory,
        today_provider=lambda tz: TODAY, translation_llm=llm,
    )
    llm.translate.assert_awaited_once()
    assert not sent
    bot.send_message.assert_not_awaited()
    with session_factory() as db:
        assert db.get(User, 1).last_digest_date is None
