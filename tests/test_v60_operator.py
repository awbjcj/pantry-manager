from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlmodel import Session, select

from app.billing.entitlement import apply_subscription, apply_topup, effective_tier
from app.billing.ledger import find_event, record_payment
from app.billing.plans import SKUS
from app.models import Household, PaymentEvent, QuotaUsage, Subscription, User
from app.operator import auth
from app.operator.bot import (
    handle_grant,
    handle_reconcile,
    handle_refund,
    handle_tier,
    handle_whois,
)
from tests.fakes import FakePaymentProvider

NOW = datetime(2026, 7, 28, 12, tzinfo=UTC)


@pytest.fixture
def factory(monkeypatch, memory_engine):
    monkeypatch.setattr(auth, "OPERATOR_IDS", frozenset({7}))
    with Session(memory_engine) as db:
        household = Household(created_at=NOW)
        db.add(household)
        db.commit()
        assert household.id is not None
        db.add(
            User(telegram_id=42, chat_id=42, household_id=household.id, created_at=NOW)
        )
        db.add(
            User(telegram_id=7, chat_id=7, household_id=household.id, created_at=NOW)
        )
        db.commit()
    return lambda: Session(memory_engine)


def _message(text: str, sender: int = 7):
    msg = MagicMock()
    msg.from_user.id = sender
    msg.text = text
    msg.answer = AsyncMock()
    return msg


@pytest.mark.parametrize("handler,command", [
    (handle_whois, "/whois 42"), (handle_tier, "/tier 42 unlimited"),
])
async def test_former_member_cannot_identify_an_operator_target(factory, handler, command):
    with factory() as db:
        db.get(User, 42).membership_active = False
        db.commit()
    msg = _message(command)
    await handler(msg, session_factory=factory, now_provider=lambda _tz: NOW)
    msg.answer.assert_awaited_once_with("no current household for user 42")
    with factory() as db:
        assert db.get(Subscription, 1) is None
        assert not db.exec(select(PaymentEvent)).all()


@pytest.mark.parametrize("command", ["/grant 1 -1 10", "/grant 999 1 1"])
async def test_grant_rejects_negative_quota_or_unknown_household(factory, command):
    msg = _message(command)
    await handle_grant(msg, session_factory=factory, now_provider=lambda _tz: NOW)
    with factory() as db:
        assert db.exec(select(PaymentEvent)).all() == []


@pytest.mark.asyncio
async def test_operator_can_make_own_household_unlimited(factory):
    msg = _message("/tier me unlimited")

    await handle_tier(msg, session_factory=factory, now_provider=lambda _tz: NOW)

    with factory() as db:
        sub = db.get(Subscription, 1)
        assert sub is not None
        assert effective_tier(sub) == "unlimited"
        event = db.exec(select(PaymentEvent)).one()
        assert event.sku == "operator_tier_unlimited"
        assert event.payer_telegram_id == 7
    assert "free -> unlimited" in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_operator_can_set_a_timed_family_tier_by_user_id(factory):
    msg = _message("/tier 42 family 90")

    await handle_tier(msg, session_factory=factory, now_provider=lambda _tz: NOW)

    with factory() as db:
        sub = db.get(Subscription, 1)
        assert sub is not None
        assert effective_tier(sub) == "family"
        assert sub.period_end == (NOW + timedelta(days=90)).replace(tzinfo=None)


@pytest.mark.asyncio
async def test_tier_change_refuses_to_overwrite_a_live_paid_subscription(factory):
    with factory() as db:
        apply_subscription(
            db,
            household_id=1,
            sku=SKUS["family_monthly"],
            charge_id="still-renewing",
            payer_telegram_id=42,
            expires_at=NOW + timedelta(days=30),
            now=NOW,
        )
        db.commit()
    msg = _message("/tier 42 unlimited")

    await handle_tier(msg, session_factory=factory, now_provider=lambda _tz: NOW)

    assert "refund or cancel" in msg.answer.await_args.args[0]
    with factory() as db:
        sub = db.get(Subscription, 1)
        assert sub is not None
        assert effective_tier(sub) == "family"


def _purchase(factory, charge, now, *, first=True):
    with factory() as db:
        record_payment(
            db,
            household_id=1,
            charge_id=charge,
            kind="subscription",
            sku="family_monthly",
            stars=500,
            payer_telegram_id=42,
            payload_json="{}",
            now=now,
        )
        apply_subscription(
            db,
            household_id=1,
            sku=SKUS["family_monthly"],
            charge_id=charge,
            payer_telegram_id=42,
            expires_at=now + timedelta(days=30),
            now=now,
            is_first_recurring=first,
        )
        db.commit()


@pytest.mark.asyncio
async def test_refund_retry_does_not_call_the_rail_twice(factory):
    _purchase(factory, "charge-1", NOW)
    payments = FakePaymentProvider()
    for _ in range(2):
        await handle_refund(
            _message("/refund charge-1"),
            session_factory=factory,
            now_provider=lambda _tz: NOW,
            payments=payments,
        )
    assert payments.refunds == [(42, "charge-1")]
    with factory() as db:
        assert find_event(db, charge_id="refund:charge-1") is not None
        assert effective_tier(db.get(Subscription, 1)) == "free"


@pytest.mark.parametrize("renewal_timing", ["before", "during"])
async def test_refund_only_revokes_the_matching_term(factory, renewal_timing):
    _purchase(factory, "first", NOW)
    renewal_time = NOW + timedelta(days=29)

    class Payments(FakePaymentProvider):
        async def refund(self, *, user_id, charge_id):
            if charge_id == "first" and renewal_timing == "during":
                _purchase(factory, "renewal", renewal_time, first=False)
            return await super().refund(user_id=user_id, charge_id=charge_id)

    if renewal_timing == "before":
        _purchase(factory, "renewal", renewal_time, first=False)
    payments = Payments()
    for charge in ("first", "renewal"):
        msg = _message(f"/refund {charge}")
        await handle_refund(
            msg, session_factory=factory, now_provider=lambda _tz: renewal_time,
            payments=payments,
        )
        with factory() as db:
            sub = db.get(Subscription, 1)
            assert find_event(db, charge_id=f"refund:{charge}") is not None
            if charge == "first":
                assert "tier unchanged" in msg.answer.await_args.args[0]
                assert sub.telegram_charge_id == "first"
                assert sub.period_charge_id == "renewal"
                assert sub.seat_cap == 10 and effective_tier(sub) == "family"
            else:
                assert sub.seat_cap == 2 and effective_tier(sub) == "free"
    assert payments.refunds == [(42, "first"), (42, "renewal")]


async def test_unlinked_legacy_paid_term_requires_review_before_refund(factory):
    _purchase(factory, "first", NOW)
    with factory() as db:
        sub = db.get(Subscription, 1)
        sub.period_charge_id = None
        db.commit()
    payments = FakePaymentProvider()
    msg = _message("/refund first")
    await handle_refund(
        msg, session_factory=factory, now_provider=lambda _tz: NOW, payments=payments
    )
    assert payments.refunds == []
    assert "Review" in msg.answer.await_args.args[0]
    with factory() as db:
        assert find_event(db, charge_id="refund:first") is None
        assert effective_tier(db.get(Subscription, 1)) == "family"


async def test_refund_does_not_revoke_subsequent_operator_grant(factory):
    _purchase(factory, "old", NOW)
    now = NOW + timedelta(days=31)
    await handle_tier(
        _message("/tier 42 unlimited"), session_factory=factory, now_provider=lambda _tz: now
    )
    await handle_refund(
        _message("/refund old"), session_factory=factory, now_provider=lambda _tz: now,
        payments=FakePaymentProvider(),
    )
    with factory() as db:
        assert effective_tier(db.get(Subscription, 1)) == "unlimited"
        assert find_event(db, charge_id="refund:old") is not None


@pytest.mark.asyncio
async def test_refunding_a_topup_does_not_cancel_a_family_subscription(factory):
    with factory() as db:
        apply_subscription(
            db,
            household_id=1,
            sku=SKUS["family_monthly"],
            charge_id="subscription",
            payer_telegram_id=42,
            expires_at=NOW + timedelta(days=30),
            now=NOW,
        )
        apply_topup(db, household_id=1, sku=SKUS["topup_receipts_50"], now=NOW)
        record_payment(
            db,
            household_id=1,
            charge_id="topup",
            kind="topup",
            sku="topup_receipts_50",
            stars=250,
            payer_telegram_id=42,
            payload_json="{}",
            now=NOW,
        )
        db.commit()
    msg = _message("/refund topup")
    await handle_refund(
        msg,
        session_factory=factory,
        now_provider=lambda _tz: NOW,
        payments=FakePaymentProvider(),
    )
    with factory() as db:
        sub = db.get(Subscription, 1)
        assert effective_tier(sub) == "family"
        usage = db.get(QuotaUsage, (1, sub.period_start))
        assert usage.receipts_granted == 0
    assert "downgraded" not in msg.answer.await_args.args[0]


@pytest.mark.asyncio
async def test_refund_of_expired_topup_preserves_current_period_grants(factory):
    later = NOW + timedelta(days=31)
    sku = SKUS["topup_receipts_50"]
    with factory() as db:
        for charge, timestamp in [("expired", NOW), ("current", later)]:
            record_payment(
                db,
                household_id=1,
                charge_id=charge,
                kind=sku.kind,
                sku=sku.code,
                stars=sku.stars,
                payer_telegram_id=42,
                payload_json="{}",
                now=timestamp,
            )
            apply_topup(db, household_id=1, sku=sku, now=timestamp)
        db.commit()
    await handle_refund(
        _message("/refund expired"),
        session_factory=factory,
        now_provider=lambda _tz: later,
        payments=FakePaymentProvider(),
    )
    with factory() as db:
        assert find_event(db, charge_id="refund:expired") is not None
        sub = db.get(Subscription, 1)
        usage = db.get(QuotaUsage, (1, sub.period_start))
        assert usage.receipts_granted == sku.grants_receipts
        assert usage.cost_micros_granted == sku.grants_cost_micros


@pytest.mark.asyncio
async def test_unknown_topup_fails_before_contacting_payment_provider(factory):
    with factory() as db:
        record_payment(
            db,
            household_id=1,
            charge_id="historical",
            kind="topup",
            sku="retired-pack",
            stars=250,
            payer_telegram_id=42,
            payload_json="{}",
            now=NOW,
        )
        db.commit()
    payments = FakePaymentProvider()
    msg = _message("/refund historical")
    await handle_refund(
        msg, session_factory=factory, now_provider=lambda _tz: NOW, payments=payments
    )
    assert payments.refunds == []
    assert "unknown top-up SKU" in msg.answer.await_args.args[0]
    with factory() as db:
        assert find_event(db, charge_id="refund:historical") is None


@pytest.mark.asyncio
async def test_reconcile_paginates_and_reports_amount_mismatch(factory):
    class PagedPayments(FakePaymentProvider):
        async def list_transactions(self, *, offset: int, limit: int):
            from app.billing.payment import LedgerRow

            rows = [LedgerRow(f"remote-{index}", 1, 42) for index in range(100)]
            rows.append(LedgerRow("local", 999, 42))
            return rows[offset : offset + limit]

    with factory() as db:
        record_payment(
            db,
            household_id=1,
            charge_id="local",
            kind="topup",
            sku="topup_actions_150",
            stars=250,
            payer_telegram_id=42,
            payload_json="{}",
            now=NOW,
        )
        db.commit()
    msg = _message("/reconcile")
    await handle_reconcile(msg, session_factory=factory, payments=PagedPayments())
    text = msg.answer.await_args.args[0]
    assert "amount" in text.lower()
    assert "remote-99" in text
