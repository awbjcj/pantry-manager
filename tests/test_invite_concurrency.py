"""Real SQLite writers compete for one invitation or the last household seat."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace

import pytest
from sqlalchemy import event
from sqlmodel import Session, select

from app.application.messaging_commands import run_identity_command
from app.invite_service import (
    HouseholdFull,
    InviteInvalid,
    create_invite,
    redeem_invite,
    seats_used,
)
from app.messaging.identity_service import find_user
from app.models import HouseholdInvite, MessagingConnection, Subscription
from tests.test_messaging import NOW
from tests.test_messaging import event as incoming


@pytest.mark.parametrize(
    ("max_uses", "seats", "same_link", "successes"),
    [
        (1, 3, True, 1),
        (1, 2, False, 1),
        (None, 2, True, 1),
        (None, 3, True, 2),
    ],
    ids=["single-use", "last-seat", "family-last-seat", "family-two-seats"],
)
def test_competing_telegram_and_managed_joins(
    disk_user_engine, max_uses, seats, same_link, successes,
):
    with Session(disk_user_engine) as session:
        session.add(MessagingConnection(
            id="s", provider="slack", label="Test", enabled=True, created_at=NOW,
        ))
        tokens = [
            create_invite(session, household_id=1, created_by=1, now=NOW, max_uses=max_uses).token
            for _ in range(1 if same_link else 2)
        ]
        subscription = session.get(Subscription, 1)
        assert subscription is not None
        subscription.seat_cap = seats
        session.commit()

    first_writes = Barrier(2, timeout=10)

    def attempt(managed):
        # Let both requests reach their first write before either proceeds.
        # No sleeps or mocking the invitation rules.
        waiting = True

        def align(_conn, _cursor, statement, _params, _context, _many):
            nonlocal waiting
            if waiting and statement.startswith(("BEGIN IMMEDIATE", "INSERT", "UPDATE")):
                waiting = False
                first_writes.wait()

        with Session(disk_user_engine) as session:
            event.listen(session.connection(), "before_cursor_execute", align)
            if managed:
                runtime = SimpleNamespace(
                    now=lambda: NOW,
                    settings=SimpleNamespace(hosted_features_enabled=True, llm_provider="gemini"),
                )
                request = incoming(f"join {tokens[-1]}", user="U2")
                asyncio.run(run_identity_command(runtime, session, request, operation="join"))
                return find_user(session, request.actor) is not None
            try:
                redeem_invite(
                    session, token=tokens[0], telegram_user_id=2, chat_id=2, now=NOW,
                    tz="UTC", digest_hour=8, llm_provider="gemini",
                )
            except (HouseholdFull, InviteInvalid):
                return False
            return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, (False, True)))
    assert sum(outcomes) == successes
    with Session(disk_user_engine) as session:
        assert seats_used(session, household_id=1) == 1 + successes
        assert sum(session.exec(select(HouseholdInvite.uses))) == successes


def test_cached_invite_cannot_be_redeemed_twice(disk_user_engine):
    with Session(disk_user_engine) as stale:
        token = create_invite(stale, household_id=1, created_by=1, now=NOW).token
        sub = stale.get(Subscription, 1)
        assert sub is not None
        sub.seat_cap = 3
        stale.commit()
        cached = stale.exec(select(HouseholdInvite)).one()
        assert cached.uses == 0
        with Session(disk_user_engine) as other:
            redeem_invite(
                other, token=token, telegram_user_id=2, chat_id=2, now=NOW,
                tz="UTC", digest_hour=8, llm_provider="gemini",
            )
        with pytest.raises(InviteInvalid):
            redeem_invite(
                stale, token=token, telegram_user_id=3, chat_id=3, now=NOW,
                tz="UTC", digest_hour=8, llm_provider="gemini",
            )
        assert cached.uses == 1
