from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlmodel import Session, select

from app.billing.entitlement import get_or_create_usage
from app.billing.ledger import find_event, revenue_stars
from app.billing.payment import StarsPaymentProvider, invoice_payload
from app.billing.plans import SKUS
from app.handlers.billing import (
    handle_billing,
    handle_buy,
    handle_pre_checkout,
    handle_quota,
    handle_successful_payment,
)
from app.models import Household, PaymentEvent, Subscription, User
from tests.fakes import FakePaymentProvider

NOW = datetime(2026, 7, 28, 12, tzinfo=UTC)


@pytest.fixture
def factory(memory_engine):
    with Session(memory_engine) as db:
        household = Household(created_at=NOW)
        db.add(household)
        db.commit()
        assert household.id is not None
        db.add(
            User(telegram_id=42, chat_id=42, household_id=household.id, created_at=NOW)
        )
        db.add(
            User(
                telegram_id=99,
                chat_id=99,
                household_id=household.id + 1,
                created_at=NOW,
            )
        )
        db.commit()
    return lambda: Session(memory_engine)


def _query(payload: str, *, user_id: int = 42, amount: int = 500):
    query = MagicMock()
    query.from_user.id = user_id
    query.invoice_payload = payload
    query.currency = "XTR"
    query.total_amount = amount
    query.answer = AsyncMock()
    return query


def _message(household_id: int, *, charge: str = "chg-1", sku: str = "family_monthly"):
    payment = MagicMock()
    payment.currency = "XTR"
    payment.total_amount = SKUS[sku].stars
    payment.invoice_payload = invoice_payload(sku, household_id)
    payment.telegram_payment_charge_id = charge
    payment.is_recurring = sku == "family_monthly"
    payment.is_first_recurring = bool(payment.is_recurring)
    payment.subscription_expiration_date = (
        int((NOW + timedelta(days=30)).timestamp()) if payment.is_recurring else None
    )
    msg = MagicMock()
    msg.from_user.id = 42
    msg.successful_payment = payment
    msg.answer = AsyncMock()
    return msg


@pytest.mark.parametrize("hosted,configured,allowed", [
    (False, True, False), (True, False, False), (True, True, True),
])
async def test_dispatcher_checks_purchase_gate_for_existing_invoices(
    factory, hosted, configured, allowed
):
    from app.bot import build_dispatcher
    from app.client_set import EMPTY_CLIENTS

    dispatcher = build_dispatcher(
        bot=MagicMock(),
        session_factory=factory,
        clients=EMPTY_CLIENTS,
        now_provider=lambda _tz: NOW,
        on_user_created=MagicMock(),
        reschedule=MagicMock(),
        payments=MagicMock() if configured else None,
        hosted_features_enabled=hosted,
    )
    query = _query(invoice_payload("family_monthly", 1))
    await dispatcher.pre_checkout_query.trigger(query)
    assert query.answer.await_args.kwargs["ok"] is allowed


@pytest.mark.parametrize("payload,user_id,amount", [
    (invoice_payload("family_monthly", 1), 99, 500),
    (invoice_payload("family_monthly", 1), 42, 1),
    ('{"sku":"family_monthly","hh":true}', 42, 500),
])
async def test_checkout_rejects_invalid_payer_amount_or_household(factory, payload, user_id, amount):
    query = _query(payload, user_id=user_id, amount=amount)
    await handle_pre_checkout(
        query, session_factory=factory, now_provider=lambda _tz: NOW, purchases_enabled=True
    )
    assert query.answer.await_args.kwargs["ok"] is False


@pytest.mark.asyncio
async def test_checkout_rejects_purchases_for_an_unlimited_household(factory):
    with factory() as db:
        now = NOW.replace(tzinfo=None)
        db.add(
            Subscription(
                household_id=1,
                tier="unlimited",
                status="active",
                period_start=now,
                period_end=now + timedelta(days=30),
                created_at=now,
                updated_at=now,
            )
        )
        db.commit()
    query = _query(invoice_payload("family_monthly", 1))

    await handle_pre_checkout(
        query, session_factory=factory, now_provider=lambda _tz: NOW, purchases_enabled=True
    )

    assert query.answer.await_args.kwargs["ok"] is False


async def test_quota_and_buy_release_sqlite_before_network_calls(
    disk_user_engine, check_sqlite_writer, monkeypatch,
):
    from app import handler_support
    from app.db import make_session_factory

    monkeypatch.setattr(handler_support, "ALLOWED_TELEGRAM_USER_ID", 1)
    sessions = make_session_factory(disk_user_engine)
    msg = _message(1)
    msg.from_user.id, msg.chat.id, msg.chat.type = 1, 1, "private"
    msg.answer.side_effect = lambda *args, **kwargs: check_sqlite_writer()

    class CheckingProvider(FakePaymentProvider):
        async def create_checkout(self, *, sku, household_id):
            check_sqlite_writer()
            return await super().create_checkout(sku=sku, household_id=household_id)

    payments = CheckingProvider()
    await handle_buy(msg, session_factory=sessions, now_provider=lambda _tz: NOW, payments=payments)
    assert len(payments.checkouts) == len(SKUS)
    await handle_quota(msg, session_factory=sessions, now_provider=lambda _tz: NOW)
    assert msg.answer.await_count == 2


@pytest.mark.parametrize("expired", [False, True])
async def test_buy_only_offers_eligible_invoices(factory, expired):
    await handle_successful_payment(
        _message(1), session_factory=factory, now_provider=lambda _tz: NOW
    )
    payments = FakePaymentProvider()
    msg = _message(1)
    msg.chat.id, msg.chat.type = 42, "private"
    instant = NOW + timedelta(days=30) if expired else NOW
    await handle_buy(msg, session_factory=factory, now_provider=lambda _tz: instant, payments=payments)
    eligible = [sku for sku in SKUS.values() if expired or sku.kind == "topup"]
    assert payments.checkouts == [(sku.code, 1) for sku in eligible]
    keyboard = msg.answer.await_args.kwargs["reply_markup"].inline_keyboard
    assert len(keyboard) == len(eligible)


async def test_buy_stops_after_membership_changes_during_invoice_creation(factory):
    msg = _message(1)
    msg.chat.id, msg.chat.type = 42, "private"

    class SwitchingProvider(FakePaymentProvider):
        async def create_checkout(self, *, sku, household_id):
            with factory() as db:
                db.get(User, 42).membership_generation += 1
                db.commit()
            return await super().create_checkout(sku=sku, household_id=household_id)

    payments = SwitchingProvider()
    await handle_buy(msg, session_factory=factory, now_provider=lambda _tz: NOW, payments=payments)
    assert len(payments.checkouts) == 1
    msg.answer.assert_not_awaited()


@pytest.mark.asyncio
async def test_successful_payment_is_atomic_and_idempotent(factory):
    msg = _message(1)
    await handle_successful_payment(
        msg, session_factory=factory, now_provider=lambda _tz: NOW
    )
    await handle_successful_payment(
        msg, session_factory=factory, now_provider=lambda _tz: NOW
    )
    with factory() as db:
        assert len(db.exec(select(PaymentEvent)).all()) == 1
        assert db.get(Subscription, 1).tier == "family"


@pytest.mark.asyncio
async def test_billing_and_checkout_recognize_expiry_without_a_quota_read(factory):
    await handle_successful_payment(
        _message(1), session_factory=factory, now_provider=lambda _tz: NOW
    )
    expires = NOW + timedelta(days=30)
    for instant, allowed in [(NOW, False), (expires, True)]:
        query = _query(invoice_payload("family_monthly", 1))
        await handle_pre_checkout(
            query, session_factory=factory, now_provider=lambda _tz, at=instant: at,
            purchases_enabled=True,
        )
        assert query.answer.await_args.kwargs["ok"] is allowed

    msg = _message(1)
    msg.chat.id = 42
    msg.chat.type = "private"
    await handle_billing(msg, session_factory=factory, now_provider=lambda _tz: expires)
    assert "Plan: Free" in msg.answer.await_args.args[0]
    with factory() as db:
        assert db.get(Subscription, 1).status == "expired"


@pytest.mark.asyncio
async def test_renewal_preserves_cancellation_reference_but_new_purchase_replaces_it(
    factory,
):
    for day, charge, first, expected in [
        (0, "initial", True, "initial"),
        (30, "renewal", False, "initial"),
        (61, "new-purchase", True, "new-purchase"),
    ]:
        now = NOW + timedelta(days=day)
        msg = _message(1, charge=charge)
        msg.successful_payment.is_first_recurring = first
        msg.successful_payment.subscription_expiration_date = int(
            (now + timedelta(days=30)).timestamp()
        )
        await handle_successful_payment(
            msg, session_factory=factory, now_provider=lambda _tz, at=now: at
        )
        msg.answer.assert_awaited_once()
        with factory() as db:
            assert db.get(Subscription, 1).telegram_charge_id == expected
            assert db.get(Subscription, 1).period_charge_id == charge


async def test_late_payment_is_recorded_without_replacing_a_newer_term(factory):
    renewal = _message(1, charge="new")
    renewal.successful_payment.subscription_expiration_date = int(
        (NOW + timedelta(days=60)).timestamp()
    )
    for msg in [renewal, _message(1, charge="old")]:
        await handle_successful_payment(
            msg, session_factory=factory, now_provider=lambda _tz: NOW
        )
    with factory() as db:
        assert find_event(db, charge_id="old") is not None
        sub = db.get(Subscription, 1)
        assert sub.period_charge_id == sub.telegram_charge_id == "new"
        assert sub.period_end == NOW.replace(tzinfo=None) + timedelta(days=60)


@pytest.mark.asyncio
async def test_replayed_topup_is_not_double_granted(factory):
    msg = _message(1, charge="topup-1", sku="topup_receipts_50")
    await handle_successful_payment(
        msg, session_factory=factory, now_provider=lambda _tz: NOW
    )
    await handle_successful_payment(
        msg, session_factory=factory, now_provider=lambda _tz: NOW
    )
    with factory() as db:
        sub = db.get(Subscription, 1)
        usage = get_or_create_usage(db, household_id=1, period_start=sub.period_start)
        assert usage.receipts_granted == 50


@pytest.mark.parametrize("sku,field,value", [
    ("family_monthly", "subscription_expiration_date", int(NOW.timestamp()) - 1),
    ("family_monthly", "telegram_payment_charge_id", ""),
    ("family_monthly", "invoice_payload", '{"sku":"family_monthly","hh":true}'),
    ("topup_receipts_50", "is_first_recurring", True),
    ("topup_receipts_50", "subscription_expiration_date", int(NOW.timestamp()) + 1),
])
async def test_invalid_payment_does_not_grant_entitlement(factory, sku, field, value):
    msg = _message(1, sku=sku)
    setattr(msg.successful_payment, field, value)

    await handle_successful_payment(
        msg, session_factory=factory, now_provider=lambda _tz: NOW
    )

    with factory() as db:
        assert not db.exec(select(PaymentEvent)).all()
        assert db.get(Subscription, 1) is None


def test_refunds_subtract_from_revenue(factory):
    with factory() as db:
        db.add(
            PaymentEvent(
                household_id=1,
                telegram_charge_id="buy",
                kind="subscription",
                sku="family_monthly",
                stars=500,
                payer_telegram_id=42,
                payload_json="{}",
                created_at=NOW,
            )
        )
        db.add(
            PaymentEvent(
                household_id=1,
                telegram_charge_id="refund:buy",
                kind="refund",
                sku="family_monthly",
                stars=500,
                payer_telegram_id=42,
                payload_json="{}",
                created_at=NOW,
            )
        )
        db.commit()
        assert revenue_stars(db, since=NOW - timedelta(days=1)) == 0
        assert find_event(db, charge_id="refund:buy") is not None


@pytest.mark.asyncio
async def test_stars_provider_uses_the_documented_invoice_shape():
    bot = MagicMock()
    bot.create_invoice_link = AsyncMock(return_value="https://t.me/i/1")
    provider = StarsPaymentProvider(bot)
    await provider.create_checkout(sku=SKUS["family_monthly"], household_id=1)
    kwargs = bot.create_invoice_link.await_args.kwargs
    assert kwargs["currency"] == "XTR"
    assert kwargs["provider_token"] == ""
    assert kwargs["subscription_period"] == 2_592_000
    assert len(kwargs["prices"]) == 1


@pytest.mark.asyncio
async def test_billing_reports_cancelled_renewal(factory):
    with factory() as db:
        db.add(
            Subscription(
                household_id=1,
                tier="family",
                status="active",
                period_start=NOW.replace(tzinfo=None),
                period_end=(NOW + timedelta(days=10)).replace(tzinfo=None),
                telegram_charge_id="charge-1",
                cancel_at_period_end=True,
                created_at=NOW.replace(tzinfo=None),
                updated_at=NOW.replace(tzinfo=None),
            )
        )
        db.commit()
    msg = MagicMock()
    msg.from_user.id = 42
    msg.chat.id = 42
    msg.chat.type = "private"
    msg.answer = AsyncMock()

    await handle_billing(msg, session_factory=factory, now_provider=lambda _tz: NOW)

    text = msg.answer.await_args.args[0]
    assert "Renewal cancelled" in text
    assert "Renews" not in text
