from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlmodel import Session

from app import handler_support, views
from app.application.context import keyboard as to_keyboard
from app.billing.meter import admit, commit
from app.cache import get_cached, put_cached
from app.client_set import PerUserClients
from app.commands import (
    CommandError,
    parse_basic_add,
    parse_correct_reply_marker,
    parse_item_id_arg,
    parse_list_filter,
    parse_snooze_args,
)
from app.correction_service import (
    NullDiff,
    ProposeCorrectError,
    add_payload_to_json,
    correct_payload_to_json,
    item_snapshot_to_json,
    propose_add,
    propose_correct,
)
from app.i18n import t
from app.llm import LLMProviderNotConfigured
from app.messaging.adapters.legacy import message_entry
from app.models import PantryItem, User
from app.normalization import normalize
from app.pantry_service import (
    NotOwnerOrMissing,
    compute_stats,
    list_active,
    mark_eaten,
    mark_removed,
    mark_tossed,
    snooze_item,
)
from app.pending_service import (
    create_pending,
    mark_cancelled,
    set_message_id,
)
from app.progress import clear_progress, finish_progress, start_progress
from app.renderer import (
    build_apply_cancel_keyboard,
    render_add_diff,
    render_correction_diff,
    render_stats,
)
from app.shelf_life_defaults import lookup_default

_SessionFactory = Callable[[], Session]
NowProvider = Callable[[str], datetime]
log = logging.getLogger(__name__)


_noop_user_created = handler_support.noop_user_created
_require_today = handler_support.require_today
_request = handler_support.request


@message_entry
async def handle_list(
    msg,
    *,
    session_factory: _SessionFactory,
    now_provider: NowProvider,
    on_user_created: Callable[[User], None] = _noop_user_created,
    translation_llm=None,
) -> None:
    async with _request(
        msg,
        session_factory=session_factory,
        on_user_created=on_user_created,
        now_provider=now_provider,
    ) as ctx:
        if ctx is None:
            return
        session, user, today = ctx.session, ctx.user, _require_today(ctx.today)
        try:
            list_filter = parse_list_filter(list((msg.text or "").split()[1:]))
        except CommandError as exc:
            await msg.reply(str(exc))
            return
        items = list_active(
            session, household_id=user.household_id, f=list_filter, today=today
        )
        view = await views.pantry_list(
            session,
            items,
            user=user,
            today=today,
            translation_llm=translation_llm,
        )
        if ctx.is_current():
            await msg.reply(view.text)


@message_entry
async def handle_pantry(
    msg,
    *,
    session_factory: _SessionFactory,
    now_provider: NowProvider,
    on_user_created: Callable[[User], None] = _noop_user_created,
    translation_llm=None,
) -> None:
    async with _request(
        msg,
        session_factory=session_factory,
        on_user_created=on_user_created,
        now_provider=now_provider,
    ) as ctx:
        if ctx is None:
            return
        session, user, today = ctx.session, ctx.user, _require_today(ctx.today)
        from app.application.pantry import pantry_view

        parts = (msg.text or "").split(maxsplit=1)
        view = await pantry_view(
            session, user=user, args=parts[1].split() if len(parts) == 2 else [],
            today=today, now=now_provider(user.tz), translation_llm=translation_llm,
        )
        if ctx.is_current():
            await msg.reply(view.text, actions=to_keyboard(view.rows))


def _admit_edit(ctx: handler_support.RequestContext, now: datetime) -> str | None:
    provider = ctx.user.llm_provider
    decision = admit(
        ctx.session, household_id=ctx.authorization.household_id,
        op="edit", provider=provider, now=now,
    )
    # Admission can create a usage row. Never hold the writer while parsing.
    ctx.session.commit()
    return provider if decision.allowed else None


async def _run_add_flow(
    msg,
    *,
    ctx: handler_support.RequestContext,
    now: datetime,
    provider: str,
    raw_text: str,
    clients: PerUserClients,
    progress,
) -> None:
    if not ctx.is_current() or ctx.user.llm_provider != provider:
        await clear_progress(progress)
        return
    session, user, today = ctx.session, ctx.user, _require_today(ctx.today)
    household_id = ctx.authorization.household_id
    cost = None
    try:
        selected_text_llm = clients.text(user)
        selected_search = clients.search(user)
        proposals, cost = await propose_add(
            session,
            llm=selected_text_llm,
            household_id=household_id,
            user_text=raw_text,
            today=today,
            tz=user.tz,
            search=selected_search,
            is_current=ctx.is_current,
        )
    except LLMProviderNotConfigured:
        await finish_progress(
            progress,
            msg,
            f"LLM provider {user.llm_provider!r} is not configured. Use /llm.",
        )
        return
    except Exception as exc:  # noqa: BLE001 - /add must never crash the bot
        session.rollback()
        log.warning(
            "add_propose_failed",
            extra={
                "user_id": user.id,
                "error_class": type(exc).__name__,
            },
        )
        await finish_progress(
            progress, msg, "couldn't parse that add - try simpler wording"
        )
        return
    finally:
        commit(session, household_id=household_id, op="edit", provider=provider,
               cost_micros=cost, now=now)
    if not proposals:
        if not ctx.is_current():
            await clear_progress(progress)
            return
        await finish_progress(
            progress, msg, "usage: /add <free text - name, category, expiry>"
        )
        return

    await clear_progress(progress)
    for proposal in proposals:
        if not ctx.is_current():
            return
        payload = proposal.payload
        if payload.shelf_life_source == "websearch":
            # Persist with the pending action, after all provider calls.
            put_cached(
                session, household_id, normalize(payload.name), days=payload.shelf_life_days,
                category=payload.category, confidence=0.9, commit=False,
            )
        pending = create_pending(
            session,
            household_id=household_id,
            action_type="add",
            item_id=None,
            proposed_json=add_payload_to_json(payload),
            snapshot_json=None,
            cost_micros_usd=proposal.cost_share,
            chat_id=msg.conversation_key,
            now=datetime.now(UTC),
        )
        assert pending.id is not None
        text = render_add_diff(
            pending_id=pending.id, payload=payload, lang=user.lang
        )
        keyboard = to_keyboard(
            build_apply_cancel_keyboard(pending_id=pending.id, lang=user.lang)
        )
        try:
            sent = await msg.reply(text, actions=keyboard)
        except Exception as exc:  # noqa: BLE001 - message send is best-effort
            log.warning(
                "add_send_failed",
                extra={"pending_id": pending.id, "error_class": type(exc).__name__},
            )
            mark_cancelled(session, pending=pending)
            session.commit()
            continue
        set_message_id(session, pending=pending, message_id=sent.message_key)


@message_entry
async def handle_add(
    msg,
    *,
    session_factory: _SessionFactory,
    now_provider: NowProvider,
    clients: PerUserClients,
    on_user_created: Callable[[User], None] = _noop_user_created,
) -> None:
    async with _request(
        msg,
        session_factory=session_factory,
        on_user_created=on_user_created,
        now_provider=now_provider,
    ) as ctx:
        if ctx is None:
            return
        session, user, today = ctx.session, ctx.user, _require_today(ctx.today)
        parts = (msg.text or "").split(maxsplit=1)
        if len(parts) != 2 or not parts[1].strip():
            await msg.reply("usage: /add <free text - name, category, expiry>")
            return
        now = now_provider(user.tz)
        raw_text = parts[1].strip()
        provider = _admit_edit(ctx, now)
        if provider is None:
            replies = []
            for basic_item in parse_basic_add(raw_text):
                normalized = normalize(basic_item.name)
                cached = get_cached(session, user.household_id, normalized)
                default = lookup_default(normalized)
                days = cached.days if cached is not None else default.days if default else 7
                category = (
                    cached.category
                    if cached is not None
                    else default.category
                    if default is not None
                    else None
                )
                session.add(
                    PantryItem(
                        household_id=user.household_id,
                        raw_name=basic_item.name,
                        normalized_name=normalized,
                        category=category,
                        qty=basic_item.qty,
                        unit=basic_item.unit,
                        purchased_on=today,
                        shelf_life_days=days,
                        shelf_life_source="manual_fallback",
                        ingest_shelf_life_source="manual_fallback",
                        expires_on=today + timedelta(days=days),
                        created_via="manual",
                        created_at=datetime.now(UTC),
                    )
                )
                replies.append(t("quota.degraded.add", user.lang, name=basic_item.name, days=days))
            session.commit()
            for reply in replies:
                await msg.reply(reply)
            return
        progress = await start_progress(msg, t("progress.parsing_add", user.lang))
        await _run_add_flow(
            msg, ctx=ctx, now=now, provider=provider, raw_text=raw_text,
            clients=clients, progress=progress,
        )


async def _terminal_cmd(
    msg,
    session_factory,
    now_provider,
    *,
    fn,
    action_word,
    on_user_created: Callable[[User], None] = _noop_user_created,
):
    async with _request(
        msg,
        session_factory=session_factory,
        on_user_created=on_user_created,
        now_provider=now_provider,
    ) as ctx:
        if ctx is None:
            return
        session, user, today = ctx.session, ctx.user, _require_today(ctx.today)
        parts = (msg.text or "").split(maxsplit=1)
        if len(parts) != 2:
            await msg.reply(f"usage: /{action_word} <item_id>")
            return
        item_id: int
        try:
            item_id = parse_item_id_arg(parts[1].strip())
        except CommandError as exc:
            await msg.reply(str(exc))
            return
        try:
            result = fn(
                session,
                household_id=user.household_id,
                item_id=item_id,
                today=today,
                user_id=user.id,
            )
        except NotOwnerOrMissing:
            await msg.reply(t("pantry.no_item", user.lang, id=item_id))
            return
        if result.applied:
            log.info(
                "item_action_applied",
                extra={
                    "user_id": user.id,
                    "item_id": item_id,
                    "action": action_word,
                },
            )
            await msg.reply(t(f"pantry.marked.{action_word}", user.lang, id=item_id))
        elif result.was_already:
            await msg.reply(t("pantry.already_inactive", user.lang, id=item_id))


@message_entry
async def handle_ate(
    msg,
    *,
    session_factory,
    now_provider,
    on_user_created: Callable[[User], None] = _noop_user_created,
):
    await _terminal_cmd(
        msg,
        session_factory,
        now_provider,
        fn=mark_eaten,
        action_word="ate",
        on_user_created=on_user_created,
    )


@message_entry
async def handle_toss(
    msg,
    *,
    session_factory,
    now_provider,
    on_user_created: Callable[[User], None] = _noop_user_created,
):
    await _terminal_cmd(
        msg,
        session_factory,
        now_provider,
        fn=mark_tossed,
        action_word="toss",
        on_user_created=on_user_created,
    )


@message_entry
async def handle_delete(
    msg,
    *,
    session_factory,
    now_provider,
    on_user_created: Callable[[User], None] = _noop_user_created,
):
    await _terminal_cmd(
        msg,
        session_factory,
        now_provider,
        fn=mark_removed,
        action_word="delete",
        on_user_created=on_user_created,
    )


@message_entry
async def handle_snooze(
    msg,
    *,
    session_factory,
    now_provider,
    on_user_created: Callable[[User], None] = _noop_user_created,
):
    async with _request(
        msg,
        session_factory=session_factory,
        on_user_created=on_user_created,
        now_provider=now_provider,
    ) as ctx:
        if ctx is None:
            return
        session, user, today = ctx.session, ctx.user, _require_today(ctx.today)
        item_id: int
        try:
            item_id, days = parse_snooze_args(list((msg.text or "").split()[1:]))
        except CommandError as exc:
            await msg.reply(str(exc))
            return
        try:
            result = snooze_item(
                session,
                household_id=user.household_id,
                item_id=item_id,
                today=today,
                days=days,
            )
        except NotOwnerOrMissing:
            await msg.reply(t("pantry.no_item", user.lang, id=item_id))
            return
        except ValueError as exc:
            await msg.reply(str(exc))
            return
        if result.applied:
            log.info(
                "item_action_applied",
                extra={
                    "user_id": user.id,
                    "item_id": item_id,
                    "action": "snooze",
                },
            )
            await msg.reply(t("pantry.snoozed", user.lang, id=item_id, days=days))
        else:
            await msg.reply(t("pantry.not_active", user.lang, id=item_id))


async def _propose_and_send_correction(
    msg,
    *,
    ctx: handler_support.RequestContext,
    now: datetime,
    item: PantryItem,
    user_text: str,
    clients: PerUserClients,
    progress=None,
) -> None:
    session, user, today = ctx.session, ctx.user, _require_today(ctx.today)
    assert item.id is not None
    item_id = item.id
    household_id = ctx.authorization.household_id
    provider = _admit_edit(ctx, now)
    if provider is None:
        await finish_progress(progress, msg, t("quota.degraded.correction", user.lang))
        return
    await clear_progress(progress)
    if not ctx.is_current() or user.llm_provider != provider:
        return
    if item.household_id != household_id or item.status != "active":
        await msg.reply(t("pantry.no_item", user.lang, id=item_id))
        return
    snapshot = item_snapshot_to_json(item)
    cost = None
    try:
        selected_text_llm = clients.text(user)
        payload, cost = await propose_correct(
            session,
            llm=selected_text_llm,
            household_id=user.household_id,
            item=item,
            user_text=user_text,
            today=today,
        )
    except LLMProviderNotConfigured:
        await msg.reply(
            f"LLM provider {user.llm_provider!r} is not configured. Use /llm."
        )
        return
    except ProposeCorrectError as exc:
        cost = exc.cost
        await msg.reply(t("correct.no_changes", user.lang) if isinstance(exc, NullDiff) else str(exc))
        return
    except Exception as exc:  # noqa: BLE001 - /correct must never crash the bot
        log.warning(
            "correction_propose_failed",
            extra={
                "user_id": user.id,
                "item_id": item_id,
                "error_class": type(exc).__name__,
            },
        )
        await msg.reply(t("correct.parse_failed", user.lang))
        return
    finally:
        commit(session, household_id=household_id, op="edit", provider=provider,
               cost_micros=cost, now=now)

    if not ctx.is_current():
        return
    pending = create_pending(
        session,
        household_id=user.household_id,
        action_type="correct",
        item_id=item_id,
        proposed_json=correct_payload_to_json(payload),
        snapshot_json=snapshot,
        cost_micros_usd=cost,
        chat_id=msg.conversation_key,
        now=datetime.now(UTC),
    )
    assert pending.id is not None
    text = render_correction_diff(
        pending_id=pending.id,
        payload=payload,
        item_id=item_id,
        item_raw_name=item.raw_name,
        lang=user.lang,
    )
    keyboard = to_keyboard(
        build_apply_cancel_keyboard(pending_id=pending.id, lang=user.lang)
    )
    try:
        sent = await msg.reply(text, actions=keyboard)
    except Exception as exc:  # noqa: BLE001 - message send is best-effort
        log.warning(
            "correct_send_failed",
            extra={"pending_id": pending.id, "error_class": type(exc).__name__},
        )
        mark_cancelled(session, pending=pending)
        session.commit()
        return
    set_message_id(session, pending=pending, message_id=sent.message_key)


@message_entry
async def handle_correct(
    msg,
    *,
    session_factory,
    now_provider,
    clients: PerUserClients,
    on_user_created: Callable[[User], None] = _noop_user_created,
):
    async with _request(
        msg,
        session_factory=session_factory,
        on_user_created=on_user_created,
        now_provider=now_provider,
    ) as ctx:
        if ctx is None:
            return
        session, user = ctx.session, ctx.user
        parts = (msg.text or "").split(maxsplit=2)
        if len(parts) < 3 or not parts[2].strip():
            await msg.reply("usage: /correct <item_id> <free text>")
            return
        try:
            item_id = parse_item_id_arg(parts[1].strip())
        except CommandError as exc:
            await msg.reply(str(exc))
            return
        item = session.get(PantryItem, item_id)
        if item is None or item.household_id != user.household_id:
            await msg.reply(t("pantry.no_item", user.lang, id=item_id))
            return
        if item.status != "active":
            await msg.reply(t("correct.inactive", user.lang, id=item_id, status=t(f"item_status.{item.status}", user.lang)))
            return
        await _propose_and_send_correction(
            msg, ctx=ctx, now=now_provider(user.tz), item=item,
            user_text=parts[2].strip(), clients=clients,
        )


@message_entry
async def handle_correct_reply(
    msg,
    *,
    session_factory,
    now_provider,
    clients: PerUserClients,
    on_user_created: Callable[[User], None] = _noop_user_created,
):
    marker_text = getattr(getattr(msg, "reply_to", None), "text", None)
    item_id = parse_correct_reply_marker(marker_text)
    if item_id is None:
        return

    async with _request(
        msg,
        session_factory=session_factory,
        on_user_created=on_user_created,
        now_provider=now_provider,
    ) as ctx:
        if ctx is None:
            return
        session, user = ctx.session, ctx.user
        item = session.get(PantryItem, item_id)
        if item is None or item.household_id != user.household_id:
            await msg.reply(t("pantry.no_item", user.lang, id=item_id))
            return
        if item.status != "active":
            await msg.reply(t("correct.inactive", user.lang, id=item_id, status=t(f"item_status.{item.status}", user.lang)))
            return
        user_text = (msg.text or "").strip()
        if not user_text:
            await msg.reply(t("correct.reply_required", user.lang))
            return
        await _propose_and_send_correction(
            msg, ctx=ctx, now=now_provider(user.tz), item=item,
            user_text=user_text, clients=clients,
        )


@message_entry
async def handle_stats(
    msg,
    *,
    session_factory,
    now_provider,
    on_user_created: Callable[[User], None] = _noop_user_created,
):
    async with _request(
        msg,
        session_factory=session_factory,
        on_user_created=on_user_created,
    ) as ctx:
        if ctx is None:
            return
        session, user = ctx.session, ctx.user
        now = now_provider(user.tz)
        stats = compute_stats(
            session,
            household_id=user.household_id,
            now=now.astimezone(UTC),
        )
        await msg.reply(render_stats(stats, lang=user.lang))


COMMANDS = (
    (
        "list",
        handle_list,
        ("session_factory", "now_provider", "on_user_created", "translation_llm"),
    ),
    (
        "pantry",
        handle_pantry,
        ("session_factory", "now_provider", "on_user_created", "translation_llm"),
    ),
    (
        "add",
        handle_add,
        ("session_factory", "now_provider", "clients", "on_user_created"),
    ),
    ("ate", handle_ate, ("session_factory", "now_provider", "on_user_created")),
    ("toss", handle_toss, ("session_factory", "now_provider", "on_user_created")),
    ("delete", handle_delete, ("session_factory", "now_provider", "on_user_created")),
    ("snooze", handle_snooze, ("session_factory", "now_provider", "on_user_created")),
    (
        "correct",
        handle_correct,
        ("session_factory", "now_provider", "clients", "on_user_created"),
    ),
    ("stats", handle_stats, ("session_factory", "now_provider", "on_user_created")),
)
