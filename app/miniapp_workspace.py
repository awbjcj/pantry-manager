"""In-app presentation of the canonical command and callback workflows.

The browser never supplies Telegram identities, callback payloads, or reply text.
It selects buttons on server-owned cards. Domain handlers retain responsibility
for authorization, household scoping, quotas, and confirmation transactions.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import logging
import secrets
import time
from copy import copy
from dataclasses import dataclass, field
from datetime import datetime
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

from aiohttp import web

from app.bot import _MESSAGE_COMMANDS, _QUICK_ACCESS_COMMANDS
from app.callback_dispatch import apply
from app.callbacks import CallbackContext
from app.callbacks.routes import build_callback_registry
from app.commands import CommandError, parse_callback_request, parse_group_id
from app.handlers.meta import handle_nl_message, handle_photo
from app.handlers.pantry import handle_correct_reply
from app.i18n import t
from app.kitchen_commands import COMMAND_NAMES, LIMITS, available_actions
from app.messaging.identity_service import AuthorizationStamp, stamped_user
from app.renderer import build_undo_keyboard, render_ingest_reply
from app.telegram_ui import to_aiogram_keyboard
from app.views import cached_names, ingest_texts

log = logging.getLogger(__name__)
COMMANDS = {
    name: (handler, deps) for name, handler, deps in _MESSAGE_COMMANDS if name in COMMAND_NAMES
}
# Viewing the current plan must never fall through to paid generation.
COMMANDS["plan_current"] = _QUICK_ACCESS_COMMANDS["qa_plan"][1:]
MAX_IMAGE_BYTES: int = LIMITS["imageBytes"]


@dataclass
class Workspace:
    telegram_id: int
    authorization: AuthorizationStamp | None
    lang: str = "en"
    id: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    cards: dict[int, Any] = field(default_factory=dict)
    task: asyncio.Task | None = None
    notices: list[str] = field(default_factory=list)
    error: str | None = None
    touched: float = field(default_factory=time.monotonic)
    requests: set[str] = field(default_factory=set)

    @property
    def busy(self):
        return self.task is not None and not self.task.done()

    def snapshot(self):
        return {
            "id": self.id,
            "busy": self.busy,
            "cards": [card.payload() for card in self.cards.values()],
            "notices": self.notices,
            "error": self.error,
        }


class AppMessage:
    def __init__(self, transport, *, text="", message_id=None):
        self.bot = transport
        self.from_user = SimpleNamespace(id=transport.workspace.telegram_id)
        self.chat = SimpleNamespace(id=transport.workspace.telegram_id, type="private")
        # Negative, random IDs cannot collide with real Telegram message IDs.
        self.message_id = message_id or -secrets.randbits(52)
        self.text = text
        self.reply_markup = None
        self.reply_to_message = None
        self.photo = []
        self.document = None
        self.revision = secrets.token_urlsafe(12)
        self.receipt_view = None

    def model_copy(self, *, update):
        result = copy(self)
        for key, value in update.items():
            setattr(result, key, value)
        return result

    async def answer(self, text, reply_markup=None, **_kwargs):
        result = AppMessage(self.bot, text=text)
        result.reply_markup = reply_markup
        self.bot.workspace.cards[result.message_id] = result
        return result

    async def edit_text(self, text, reply_markup=None, **_kwargs):
        self.receipt_view = None
        self.text = text
        self.reply_markup = reply_markup
        self.revision = secrets.token_urlsafe(12)
        return self

    async def edit_reply_markup(self, reply_markup=None, **_kwargs):
        self.reply_markup = reply_markup
        self.revision = secrets.token_urlsafe(12)
        return self

    async def delete(self):
        self.bot.workspace.cards.pop(self.message_id, None)

    async def answer_document(self, document, caption="", **_kwargs):
        result = await self.answer(caption)
        result.document = {
            "name": document.filename,
            "data": base64.b64encode(document.data).decode("ascii"),
        }
        return result

    def payload(self):
        keyboard = getattr(self.reply_markup, "inline_keyboard", [])
        return {
            "id": self.message_id,
            "text": self.text,
            "buttons": [
                [
                    {
                        "text": button.text,
                        "url": button.url,
                        "action": f"{self.revision}:{row_index}:{index}"
                        if button.callback_data
                        else None,
                    }
                    for index, button in enumerate(row)
                    if button.callback_data or button.url
                ]
                for row_index, row in enumerate(keyboard)
            ],
            "reply": bool(getattr(self.reply_markup, "force_reply", False)),
            "document": self.document,
        }


class AppTransport:
    def __init__(self, workspace, bot):
        self.workspace = workspace
        self.real_bot = bot

    async def get_me(self):
        return await self.real_bot.get_me()

    async def send_chat_action(self, **_kwargs):
        return True

    async def send_message(self, chat_id, text, **kwargs):
        if chat_id == self.workspace.telegram_id:
            return await AppMessage(self).answer(text, **kwargs)
        # Existing household join notifications still go to the other members.
        return await self.real_bot.send_message(chat_id=chat_id, text=text, **kwargs)

    async def edit_message_text(self, *, chat_id, message_id, text, **kwargs):
        if chat_id != self.workspace.telegram_id or message_id not in self.workspace.cards:
            raise ValueError("card no longer available")
        return await self.workspace.cards[message_id].edit_text(text, **kwargs)


@dataclass
class AppCallback:
    data: str | None
    message: object | None
    from_user: Any
    workspace: Workspace

    async def answer(self, text="", *, show_alert=False):
        if text:
            self.workspace.notices.append(text)


class WorkspaceRuntime:
    def __init__(
        self,
        *,
        session_factory,
        clients,
        bot=None,
        reschedule=None,
        unschedule=None,
        translation_llm=None,
        recipe_sources=(),
        intent_agent=None,
        composer=None,
        payments=None,
        hosted_features_enabled=True,
    ):
        self.workspaces: dict[int, Workspace] = {}
        self.bot = bot
        self.capabilities = {
            name
            for name, service in (("bot", bot), ("payments", payments), ("intent_agent", intent_agent))
            if service is not None
        }
        self.deps = {
            "session_factory": session_factory,
            "clients": clients,
            "now_provider": lambda tz: datetime.now(ZoneInfo(tz)),
            "on_user_created": reschedule or (lambda _user: None),
            "reschedule": reschedule or (lambda _user: None),
            "unschedule": unschedule or (lambda _id: None),
            "translation_llm": translation_llm,
            "recipe_sources": recipe_sources,
            "intent_agent": intent_agent,
            "composer": composer,
            "payments": payments,
            "hosted_features_enabled": hosted_features_enabled,
        }

    def actions_for(self, role: str | None) -> list[str]:
        return available_actions(
            role=role, hosted=self.deps["hosted_features_enabled"], capabilities=self.capabilities
        )

    def get(self, telegram_id: int, authorization: AuthorizationStamp | None, lang="en"):
        now = time.monotonic()
        for key, old in list(self.workspaces.items()):
            if not old.busy and now - old.touched > 3600:
                del self.workspaces[key]
        workspace = self.workspaces.get(telegram_id)
        if workspace is None or workspace.authorization != authorization:
            if workspace is None and len(self.workspaces) >= 1000:
                raise web.HTTPServiceUnavailable(text=t("miniapp.capacity", lang))
            # Isolate late answers from the previous membership. Keep the
            # cancelling job tracked until its child tasks have stopped.
            task = workspace.task if workspace is not None and workspace.busy else None
            if task is not None:
                task.cancel()
            workspace = Workspace(telegram_id, authorization, task=task)
            self.workspaces[telegram_id] = workspace
        workspace.lang = lang
        workspace.touched = now
        if not workspace.busy:
            self._refresh_receipts(workspace)
        return workspace

    def _refresh_receipts(self, workspace):
        for card in workspace.cards.values():
            if card.receipt_view is None:
                continue
            summary, today, refined_ids, rendered_lang = card.receipt_view
            if rendered_lang == workspace.lang:
                continue
            with self.deps["session_factory"]() as session:
                names = cached_names(
                    session, lang=workspace.lang, texts=ingest_texts(summary)
                )
            card.text = render_ingest_reply(
                summary,
                today=today,
                refined_ids=refined_ids,
                lang=workspace.lang,
                names=names,
            )
            card.reply_markup = (
                to_aiogram_keyboard(
                    build_undo_keyboard(
                        receipt_id=summary.receipt_id, lang=workspace.lang
                    )
                )
                if summary.receipt_id is not None and summary.inserted_food_count
                else None
            )
            card.revision = secrets.token_urlsafe(12)
            card.receipt_view = (summary, today, refined_ids, workspace.lang)

    async def close(self, _app):
        tasks = [
            space.task
            for space in self.workspaces.values()
            if space.task is not None and space.busy
        ]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def _check_membership(self, workspace: Workspace) -> str | None:
        if workspace.authorization is None:
            return None
        with self.deps["session_factory"]() as session:
            user = stamped_user(session, workspace.authorization)
            if user is None or user.telegram_id != workspace.telegram_id:
                raise web.HTTPConflict(text=t("miniapp.expired", workspace.lang))
            return user.role

    def submit(self, workspace, body, *, image=None):
        request_id = body.get("requestId")
        if not isinstance(request_id, str) or not 1 <= len(request_id) <= 100:
            raise web.HTTPBadRequest(text=t("miniapp.request_id", workspace.lang))
        if (
            self.workspaces.get(workspace.telegram_id) is not workspace
            or body.get("workspaceId") != workspace.id
        ):
            raise web.HTTPConflict(text=t("miniapp.expired", workspace.lang))
        self._check_membership(workspace)
        if request_id in workspace.requests:
            return
        if workspace.busy:
            raise web.HTTPConflict(text=t("miniapp.busy", workspace.lang))
        kind = body.get("kind")
        if not isinstance(kind, str):
            raise web.HTTPBadRequest(text=t("miniapp.invalid_kind", workspace.lang))
        text = body.get("text", "")
        if not isinstance(text, str) or len(text) > LIMITS["text"]:
            raise web.HTTPBadRequest(text=t("miniapp.text_length", workspace.lang))
        message = None
        callback_data = None
        if kind in {"callback", "reply"}:
            if type(body.get("cardId")) is not int:
                raise web.HTTPBadRequest(text=t("miniapp.invalid_card", workspace.lang))
            message = workspace.cards.get(body.get("cardId"))
            if message is None:
                raise web.HTTPConflict(text=t("miniapp.card_expired", workspace.lang))
            if kind == "callback":
                try:
                    revision, raw_row, raw_col = body["action"].split(":")
                    if revision != message.revision:
                        raise web.HTTPConflict(
                            text=t("miniapp.card_changed", workspace.lang)
                        )
                    row, col = int(raw_row), int(raw_col)
                    if row < 0 or col < 0:
                        raise ValueError
                    callback_data = message.reply_markup.inline_keyboard[row][
                        col
                    ].callback_data
                    if not callback_data:
                        raise ValueError
                except (
                    AttributeError,
                    KeyError,
                    IndexError,
                    TypeError,
                    ValueError,
                ) as exc:
                    raise web.HTTPBadRequest(
                        text=t("miniapp.invalid_action", workspace.lang)
                    ) from exc
            elif not getattr(message.reply_markup, "force_reply", False):
                raise web.HTTPBadRequest(text=t("miniapp.no_reply", workspace.lang))
        elif kind == "command":
            if not isinstance(body.get("command"), str) or body["command"] not in COMMANDS:
                raise web.HTTPBadRequest(
                    text=t("miniapp.unknown_command", workspace.lang)
                )
            if body["command"] == "bind":
                try:
                    body = {**body, "groupId": parse_group_id(text)}
                except CommandError as exc:
                    raise web.HTTPBadRequest(text=t("miniapp.invalid_request", workspace.lang)) from exc
        elif kind == "photo":
            if image is None:
                raise web.HTTPBadRequest(
                    text=t("miniapp.receipt_required", workspace.lang)
                )
        elif kind != "text" or not text.strip():
            raise web.HTTPBadRequest(text=t("miniapp.invalid_request", workspace.lang))
        # Retain retry IDs for the lifetime of this workspace, with a hard bound.
        if len(workspace.requests) >= 2000:
            raise web.HTTPConflict(text=t("miniapp.limit", workspace.lang))
        workspace.requests.add(request_id)
        workspace.notices = []
        workspace.error = None
        workspace.task = asyncio.create_task(
            self._run(workspace, body, message, callback_data, image)
        )

    async def _run(self, workspace, body, source_message, callback_data, image):
        children = []
        transport = AppTransport(workspace, self.bot)

        def spawn(coro):
            task = asyncio.create_task(coro)
            children.append(task)
            return task

        async def photo_downloader(_id):
            return image

        def on_receipt_rendered(message, summary, today, refined_ids, lang):
            from app.application.context import CommandContext
            from app.messaging.adapters.legacy import TelegramMessenger

            if isinstance(message, CommandContext):
                assert isinstance(message.transport, TelegramMessenger)
                message = message.transport.messages[
                    (message.conversation_key, message.message_key)
                ]
            message.receipt_view = (summary, today, refined_ids, lang)

        deps = {
            **self.deps,
            "bot": transport,
            "spawn": spawn,
            "photo_downloader": photo_downloader,
            "on_receipt_rendered": on_receipt_rendered,
        }

        async def invoke(handler, names, event):
            await handler(event, **{name: deps[name] for name in names})

        async def quick_access(payload, event):
            route = _QUICK_ACCESS_COMMANDS.get(payload)
            if route is None:
                return False
            command, handler, names = route
            await invoke(
                handler, names, event.model_copy(update={"text": f"/{command}"})
            )
            return True

        deps["quick_access"] = quick_access
        event = AppMessage(transport, text=body.get("text", ""))
        try:
            role = self._check_membership(workspace)
            kind = body["kind"]
            if kind == "command":
                command = body["command"]
                event.text = f"/{command} {event.text}".strip()
                if command == "bind":
                    if not self.deps["hosted_features_enabled"] or self.bot is None:
                        raise web.HTTPServiceUnavailable(
                            text=t("miniapp.binding_unavailable", workspace.lang)
                        )
                    # Avoid Telegram lookups for non-owners. The binding service
                    # checks the owner again after both network requests.
                    if role != "owner":
                        await event.answer(t("group.bind.owner_required", workspace.lang))
                        return
                    group_id = body["groupId"]
                    chat = await self.bot.get_chat(group_id)
                    member = await self.bot.get_chat_member(group_id, workspace.telegram_id)
                    self._check_membership(workspace)
                    if chat.type not in {
                        "group",
                        "supergroup",
                    } or member.status not in {"creator", "administrator"}:
                        raise web.HTTPForbidden(
                            text=t("miniapp.group_admin", workspace.lang)
                        )
                    event.chat = SimpleNamespace(id=group_id, type=chat.type)
                handler, names = COMMANDS[command]
                await invoke(handler, names, event)
            elif kind == "callback":
                from app.messaging.adapters.legacy import (
                    TelegramMessenger,
                    action_context,
                )

                callback = AppCallback(
                    data=callback_data,
                    message=source_message,
                    from_user=event.from_user,
                    workspace=workspace,
                )
                context = CallbackContext(
                    callback=action_context(callback),
                    session_factory=deps["session_factory"],
                    now_provider=deps["now_provider"],
                    clients=deps["clients"],
                    translation_llm=deps["translation_llm"],
                    bot=TelegramMessenger(bot=transport),
                    spawn=spawn,
                    recipe_sources=deps["recipe_sources"],
                )
                result = await build_callback_registry().dispatch(
                    parse_callback_request(callback_data), context
                )
                await apply(callback, result)
            elif kind == "reply":
                event.reply_to_message = source_message
                await invoke(
                    handle_correct_reply,
                    ("session_factory", "now_provider", "clients", "on_user_created"),
                    event,
                )
            elif kind == "photo":
                event.photo = [
                    SimpleNamespace(
                        file_id="miniapp:" + hashlib.sha256(image).hexdigest()
                    )
                ]
                await invoke(
                    handle_photo,
                    (
                        "session_factory",
                        "now_provider",
                        "clients",
                        "photo_downloader",
                        "on_receipt_rendered",
                        "on_user_created",
                        "spawn",
                        "bot",
                        "translation_llm",
                    ),
                    event,
                )
            elif deps["intent_agent"] is not None:
                await invoke(
                    handle_nl_message,
                    (
                        "session_factory",
                        "now_provider",
                        "intent_agent",
                        "clients",
                        "on_user_created",
                        "translation_llm",
                        "composer",
                        "recipe_sources",
                    ),
                    event,
                )
            else:
                await event.answer(t("miniapp.assistant_unavailable", workspace.lang))
            # Receipt refinement and cook generation can spawn further work.
            index = 0
            while index < len(children):
                await children[index]
                index += 1
        except web.HTTPException as exc:
            workspace.error = exc.text
        except Exception:
            log.exception("mini_app_action_failed", extra={"kind": body.get("kind")})
            workspace.error = t("miniapp.failed", workspace.lang)
        finally:
            for child in children:
                if not child.done():
                    child.cancel()
            await asyncio.gather(*children, return_exceptions=True)
            while len(workspace.cards) > 100:
                del workspace.cards[next(iter(workspace.cards))]
