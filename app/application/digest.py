"""Prepare a daily reminder before either direct delivery or outbox enqueue."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

from sqlmodel import Session

from app import views
from app.messaging.identity_service import AuthorizationStamp, stamped_user
from app.models import DigestRun, PantryItem, User
from app.pantry_service import list_digest_due
from app.renderer import CallbackButton, build_digest_keyboard

LocalClock = Callable[[str], datetime]


@dataclass(frozen=True)
class DigestPayload:
    user: User
    items: list[PantryItem]


def build_digest_payload(
    session: Session, *, user_id: int, today: date
) -> DigestPayload | None:
    user = session.get(User, user_id)
    if user is None:
        return None
    rows = list_digest_due(session, household_id=user.household_id, today=today)
    return DigestPayload(user, rows) if rows else None


def due_date(user: User, local_now: datetime) -> date | None:
    today = local_now.date()
    if (
        user.banned or not user.membership_active or local_now.hour < user.digest_hour
        or (user.last_digest_date is not None and user.last_digest_date >= today)
    ):
        return None
    return today


@dataclass(frozen=True)
class DailyDigest:
    today: date
    view: views.LocalizedDigestView | None
    keyboard: list[list[CallbackButton]]


async def prepare_daily_digest(
    session: Session, *, user: User, now_provider: LocalClock, translation_llm=None,
) -> DailyDigest | None:
    """None skips this attempt. A due day with no view is a completed silent day."""
    today = due_date(user, now_provider(user.tz))
    if today is None or session.get(DigestRun, (user.id, today)) is not None:
        return None
    payload = build_digest_payload(session, user_id=user.id, today=today)
    if payload and translation_llm is not None and user.lang != "en":
        stamp = AuthorizationStamp.from_user(user)
        await views.prepare_digest_names(
            session, payload.items, user=user, today=today, translation_llm=translation_llm,
        )
        # Translation may have committed its cache while the recipient, their
        # local day, or the set of active and unsnoozed lots changed.
        current = stamped_user(session, stamp)
        if (
            current is None or due_date(current, now_provider(current.tz)) != today
            or session.get(DigestRun, (stamp.user_id, today)) is not None
        ):
            return None
        payload = build_digest_payload(session, user_id=stamp.user_id, today=today)
    if payload is None:
        return DailyDigest(today, None, [])
    view = views.digest_cached(
        session, payload.items, lang=user.lang, today=today, household_id=user.household_id,
    )
    keyboard = build_digest_keyboard(
        view.rendered_items, has_more=view.has_more, today=today, lang=user.lang, names=view.names,
    )
    return DailyDigest(today, view, keyboard)
