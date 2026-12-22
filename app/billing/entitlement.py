from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlmodel import Session

from app.billing.plans import PERIOD_DAYS, Sku, limits_for
from app.models import QuotaUsage, Subscription

PERIOD = timedelta(days=PERIOD_DAYS)


def utc_naive(value: datetime) -> datetime:
    if value.tzinfo is not None:
        return value.astimezone(UTC).replace(tzinfo=None)
    return value


def effective_tier(sub: Subscription) -> str:
    return sub.tier if sub.status == "active" else "free"


def has_active_paid_subscription(sub: Subscription | None, *, now: datetime) -> bool:
    """Check a paid term without requiring a prior quota read to roll it over."""
    return (
        sub is not None
        and effective_tier(sub) == "family"
        and bool(sub.telegram_charge_id)
        and utc_naive(sub.period_end) > utc_naive(now)
    )


def purchase_conflict(
    sub: Subscription | None, *, sku: Sku, now: datetime, allow_renewal: bool = False
) -> str | None:
    """Apply the same entitlement rules to offers, new invoices and pre-checkout.

    A successful recurring payment can extend a term that is still active.
    """
    if sub is not None and effective_tier(sub) == "unlimited":
        return "unlimited accounts need no purchase"
    if sku.kind == "subscription" and not allow_renewal and has_active_paid_subscription(sub, now=now):
        return "household already subscribes"
    return None


def get_or_create_subscription(
    session: Session, *, household_id: int, now: datetime
) -> Subscription:
    sub = session.get(Subscription, household_id)
    if sub is not None:
        return sub
    moment = utc_naive(now)
    sub = Subscription(
        household_id=household_id,
        period_start=moment,
        period_end=moment + PERIOD,
        created_at=moment,
        updated_at=moment,
    )
    session.add(sub)
    session.flush()
    return sub


def get_or_create_usage(
    session: Session, *, household_id: int, period_start: datetime
) -> QuotaUsage:
    start = utc_naive(period_start)
    usage = session.get(QuotaUsage, (household_id, start))
    if usage is not None:
        return usage
    usage = QuotaUsage(household_id=household_id, period_start=start)
    session.add(usage)
    session.flush()
    return usage


def roll_period_if_due(
    session: Session, *, sub: Subscription, now: datetime
) -> Subscription:
    moment = utc_naive(now)
    end = utc_naive(sub.period_end)
    if moment < end:
        return sub
    skipped = (moment - end) // PERIOD
    sub.period_start = end + PERIOD * skipped
    sub.period_end = sub.period_start + PERIOD
    sub.period_charge_id = None
    if sub.tier not in {"free", "unlimited"}:
        # Any elapsed non-free period reverts to free unless it was renewed
        # (apply_subscription would have pushed period_end into the future
        # before this ever runs). This also covers subscriptions with no
        # telegram_charge_id, e.g. migration-backfilled grandfather rows and
        # operator grants of a tier - without this they would never expire.
        sub.status = "expired"
        sub.seat_cap = limits_for("free").seats
    sub.updated_at = moment
    session.add(sub)
    session.flush()
    return sub


def apply_subscription(
    session: Session,
    *,
    household_id: int,
    sku: Sku,
    charge_id: str,
    payer_telegram_id: int,
    expires_at: datetime,
    now: datetime,
    is_first_recurring: bool = False,
) -> Subscription:
    moment = utc_naive(now)
    sub = get_or_create_subscription(session, household_id=household_id, now=moment)
    # A late confirmation still belongs in the ledger, but can't replace the
    # charge for a newer paid term (or refill the same term).
    if (
        has_active_paid_subscription(sub, now=moment)
        and utc_naive(expires_at) <= utc_naive(sub.period_end)
    ):
        return sub
    tier = sku.grants_tier or "free"
    sub.tier = tier
    sub.status = "active"
    sub.cancel_at_period_end = False
    # Cancellation targets the first charge of this subscription. A renewal
    # keeps it, while a new purchase replaces any previous subscription's ID.
    if is_first_recurring or sub.telegram_charge_id is None:
        sub.telegram_charge_id = charge_id
    sub.period_charge_id = charge_id
    sub.payer_telegram_id = payer_telegram_id
    sub.period_end = utc_naive(expires_at)
    sub.period_start = sub.period_end - PERIOD
    sub.seat_cap = limits_for(tier).seats
    sub.updated_at = moment
    session.add(sub)
    session.flush()
    return sub


def apply_topup(
    session: Session, *, household_id: int, sku: Sku, now: datetime
) -> QuotaUsage:
    sub = get_or_create_subscription(session, household_id=household_id, now=now)
    roll_period_if_due(session, sub=sub, now=now)
    usage = get_or_create_usage(
        session, household_id=household_id, period_start=sub.period_start
    )
    usage.receipts_granted += sku.grants_receipts
    usage.actions_granted += sku.grants_actions
    usage.cost_micros_granted += sku.grants_cost_micros
    session.add(usage)
    session.flush()
    return usage


def apply_refund(
    session: Session, *, household_id: int, charge_id: str, now: datetime
) -> bool:
    """Recheck the paid term after contacting the rail, inside the ledger write."""
    sub = session.get(Subscription, household_id)
    if (
        sub is None
        or not has_active_paid_subscription(sub, now=now)
        or sub.period_charge_id != charge_id
    ):
        return False
    sub.status = "cancelled"
    sub.period_charge_id = None
    sub.seat_cap = limits_for("free").seats
    sub.updated_at = utc_naive(now)
    session.add(sub)
    session.flush()
    return True


def revoke_topup(
    session: Session, *, household_id: int, sku: Sku, purchased_at: datetime, now: datetime
) -> QuotaUsage | None:
    """Remove one top-up's remaining period grants without changing the tier."""
    sub = get_or_create_subscription(session, household_id=household_id, now=now)
    roll_period_if_due(session, sub=sub, now=now)
    if utc_naive(purchased_at) < utc_naive(sub.period_start):
        # This grant already expired. The new period may have its own top-ups.
        return None
    usage = get_or_create_usage(
        session, household_id=household_id, period_start=sub.period_start
    )
    usage.receipts_granted = max(0, usage.receipts_granted - sku.grants_receipts)
    usage.actions_granted = max(0, usage.actions_granted - sku.grants_actions)
    usage.cost_micros_granted = max(
        0, usage.cost_micros_granted - sku.grants_cost_micros
    )
    session.add(usage)
    session.flush()
    return usage
