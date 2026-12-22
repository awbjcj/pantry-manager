from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import update
from sqlmodel import Session, col, select

from app.messaging.identity_service import AuthorizationStamp, stamped_user
from app.models import CookSession
from app.pending_service import utc_naive

COOK_TTL_MINUTES = 10
ALLOWED_COOK_STATUSES = {"collecting", "ready", "done", "cancelled", "expired"}


@dataclass
class CookSearch:
    """A ready session belongs to the original membership until superseded."""

    session: Session
    cook_id: int
    authorization: AuthorizationStamp
    _cards: str | None = field(default=None, init=False, repr=False)
    _offset: int | None = field(default=None, init=False)

    def is_current(self) -> bool:
        # Read the live status even if this session cached the old cook before I/O.
        return stamped_user(self.session, self.authorization) is not None and (
            self.session.exec(
                select(CookSession.status).where(
                    CookSession.id == self.cook_id,
                    CookSession.household_id == self.authorization.household_id,
                )
            ).one_or_none() == "ready"
        )

    def stage(self, cards_json: str, *, offset: int | None) -> None:
        """Keep pending cards outside the ORM until the view is ready."""
        self._cards = cards_json
        self._offset = offset

    def finish(self, status: Literal["done", "cancelled"], *, publish: bool = False) -> bool:
        """Replace cards and release our claim together, only if the search still owns it."""
        statement = (
            update(CookSession)
            .where(
                col(CookSession.id) == self.cook_id,
                col(CookSession.household_id) == self.authorization.household_id,
                col(CookSession.status) == "ready",
            )
            .values(status=status)
        )
        if publish and status == "done" and self._cards is not None:
            statement = statement.values(candidates_json=self._cards, chosen_index=0)
            if self._offset is not None:
                statement = statement.values(search_offset=self._offset)
        changed = self.session.connection().execute(statement)
        self.session.commit()
        return changed.rowcount == 1


def supersede_active(session: Session, *, household_id: int) -> int:
    rows = list(
        session.exec(
            select(CookSession).where(
                CookSession.household_id == household_id,
                CookSession.status.in_(("collecting", "ready")),  # type: ignore[attr-defined]
            )
        ).all()
    )
    for row in rows:
        row.status = "cancelled"
        session.add(row)
    if rows:
        session.flush()
    return len(rows)


def create_cook_session(
    session: Session, *, household_id: int, chat_id: int, now: datetime
) -> CookSession:
    supersede_active(session, household_id=household_id)
    created = utc_naive(now)
    row = CookSession(
        household_id=household_id,
        status="collecting",
        chat_id=chat_id,
        selected_item_ids="[]",
        created_at=created,
        expires_at=created + timedelta(minutes=COOK_TTL_MINUTES),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def load_cook_session(
    session: Session, *, household_id: int, cook_id: int
) -> CookSession | None:
    row = session.get(CookSession, cook_id)
    if row is None or row.household_id != household_id:
        return None
    return row


def set_message_id(session: Session, *, cook: CookSession, message_id: int) -> None:
    cook.message_id = message_id
    session.add(cook)
    session.commit()


def accrue_cost(
    session: Session, *, cook: CookSession, add_micros: int | None
) -> None:
    if not add_micros:
        return
    cook.llm_cost_micros_usd = (cook.llm_cost_micros_usd or 0) + add_micros
    session.add(cook)
    session.commit()


def mark_status(session: Session, *, cook: CookSession, status: str) -> None:
    if status not in ALLOWED_COOK_STATUSES:
        raise ValueError(f"Invalid cook status: {status}")
    cook.status = status
    session.add(cook)
    session.commit()


def sweep_expired_cooks(session: Session, *, now: datetime) -> int:
    now = utc_naive(now)
    rows = list(
        session.exec(
            select(CookSession).where(
                CookSession.status.in_(("collecting", "ready")),  # type: ignore[attr-defined]
                CookSession.expires_at < now,
            )
        ).all()
    )
    for row in rows:
        row.status = "expired"
        session.add(row)
    if rows:
        session.commit()
    return len(rows)
