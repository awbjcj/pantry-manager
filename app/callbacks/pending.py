from __future__ import annotations

import logging
from datetime import UTC, date, datetime

from sqlmodel import Session

from app.application.context import keyboard as to_keyboard
from app.callback_dispatch import edit_or_resend
from app.correction_service import (
    add_payload_from_json,
    apply_add,
    apply_correct,
    correct_payload_from_json,
    item_snapshot_to_json,
)
from app.i18n import t
from app.models import PantryItem
from app.pending_service import (
    PendingNotPending,
    expire_for_item,
    load_pending,
    mark_applied,
    mark_cancelled,
    mark_expired,
    utc_naive,
)
from app.renderer import (
    build_undo_add_keyboard,
    render_applied_add,
    render_applied_correction,
    render_terminal_state,
)

log = logging.getLogger(__name__)


async def _transition_or_report(cb, *, session, pending, transition, lang: str) -> bool:
    try:
        transition(session, pending=pending)
    except PendingNotPending as exc:
        # Discard this worker's transaction, then report the state that won.
        session.rollback()
        terminal = str(exc)
        await edit_or_resend(cb, render_terminal_state(terminal, lang=lang))
        await cb.ack(t("toast.already_status", lang, status=terminal))
        return False
    return True


async def _handle_pending_callback(
    cb,
    *,
    session: Session,
    today: date,
    household_id: int,
    pending_id: int,
    verb: str,
    lang: str = "en",
) -> None:
    pending = load_pending(session, household_id=household_id, pending_id=pending_id)
    if pending is None:
        await cb.ack(t("toast.not_found", lang))
        return

    now = utc_naive(datetime.now(UTC))
    if pending.status != "pending" or pending.expires_at <= now:
        terminal = pending.status if pending.status != "pending" else "expired"
        if terminal == "expired" and pending.status == "pending":
            if not await _transition_or_report(
                cb, session=session, pending=pending, transition=mark_expired, lang=lang
            ):
                return
            session.commit()
        await edit_or_resend(cb, render_terminal_state(terminal, lang=lang))
        await cb.ack(t("toast.already_status", lang, status=terminal))
        return

    if verb == "cancel":
        if not await _transition_or_report(
            cb, session=session, pending=pending, transition=mark_cancelled, lang=lang
        ):
            return
        session.commit()
        await edit_or_resend(cb, render_terminal_state("cancelled", lang=lang))
        await cb.ack(t("toast.cancelled", lang))
        return

    if pending.action_type == "correct":
        payload = correct_payload_from_json(pending.proposed_json)
        assert pending.item_id is not None
        # Claim the action before fetching the current lot. Both the check and
        # the correction then run under the same SQLite write transaction.
        if not await _transition_or_report(
            cb, session=session, pending=pending, transition=mark_applied, lang=lang
        ):
            return
        item = session.get(PantryItem, pending.item_id, populate_existing=True)
        if item is None or item.household_id != household_id:
            pending.status = "cancelled"
            session.commit()
            await edit_or_resend(cb, t("pending.item_gone_body", lang))
            await cb.ack(t("toast.item_gone", lang))
            return
        if item.status != "active":
            pending.status = "cancelled"
            session.commit()
            await edit_or_resend(cb, t("pending.item_inactive_body", lang))
            await cb.ack(t("toast.item_inactive", lang))
            return
        if (
            pending.original_snapshot_json is not None
            and pending.original_snapshot_json != item_snapshot_to_json(item)
        ):
            pending.status = "stale"
            session.commit()
            await edit_or_resend(cb, render_terminal_state("stale", lang=lang))
            await cb.ack(t("toast.already_status", lang, status="stale"))
            return
        assert item.id is not None
        expire_for_item(
            session,
            household_id=household_id,
            item_id=item.id,
            exclude_pending_id=pending.id,
        )
        apply_correct(session, household_id=household_id, item=item, payload=payload)
        session.commit()
        await edit_or_resend(
            cb, render_applied_correction(item_id=item.id, payload=payload, lang=lang)
        )
        log.info(
            "item_action_applied",
            extra={
                "user_id": cb.actor_id,
                "item_id": item.id,
                "action": "correct",
            },
        )
        await cb.ack(t("toast.applied", lang))
        return

    if pending.action_type != "add":
        log.warning(
            "unknown_pending_action_type", extra={"action_type": pending.action_type}
        )
        await cb.ack(t("toast.unknown_action", lang))
        return
    payload = add_payload_from_json(pending.proposed_json)
    if not await _transition_or_report(
        cb, session=session, pending=pending, transition=mark_applied, lang=lang
    ):
        return
    new_id = apply_add(session, household_id=household_id, payload=payload, today=today)
    session.commit()
    await edit_or_resend(
        cb,
        render_applied_add(item_id=new_id, payload=payload, lang=lang),
        to_keyboard(build_undo_add_keyboard(item_id=new_id, lang=lang)),
    )
    log.info(
        "item_action_applied",
        extra={"user_id": cb.actor_id, "item_id": new_id, "action": "add"},
    )
    await cb.ack(t("toast.added", lang))
