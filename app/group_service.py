from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.dialects.sqlite import insert
from sqlmodel import Session, select

from app.models import ConversationBinding, GroupBinding, User


class GroupBindingError(ValueError):
    pass


class GroupBindingUnauthorized(GroupBindingError):
    pass


class GroupBindingConflict(GroupBindingError):
    pass


@dataclass(frozen=True)
class BindResult:
    binding: GroupBinding
    created: bool


def get_group_binding(session: Session, *, chat_id: int) -> GroupBinding | None:
    return session.get(GroupBinding, chat_id)


def claim_binding(session: Session, binding: GroupBinding | ConversationBinding) -> bool:
    """Stage an owner-only, first-writer-wins binding. The caller owns the transaction."""
    actor = session.get(User, binding.bound_by_user_id, populate_existing=True)
    if (
        actor is None
        or actor.banned
        or not actor.membership_active
        or actor.role != "owner"
        or actor.household_id != binding.household_id
    ):
        raise GroupBindingUnauthorized("only an active household owner can bind a chat")

    # Never overwrite a concurrent claim, even when two owners bind at once.
    statement = insert(type(binding)).values(**binding.model_dump()).on_conflict_do_nothing()
    result = session.connection().execute(statement)
    if result.rowcount:
        return True
    if isinstance(binding, GroupBinding):
        existing = get_group_binding(session, chat_id=binding.chat_id)
    else:
        existing = session.get(
            ConversationBinding, (binding.connection_id, binding.external_conversation_id)
        )
    if existing is None or existing.household_id != binding.household_id:
        raise GroupBindingConflict("conversation already belongs to another household")
    return False


def bind_group(
    session: Session,
    *,
    chat_id: int,
    household_id: int,
    bound_by_user_id: int,
    created_at: datetime,
) -> BindResult:
    binding = GroupBinding(
        chat_id=chat_id,
        household_id=household_id,
        bound_by_user_id=bound_by_user_id,
        created_at=created_at,
    )
    created = claim_binding(session, binding)
    session.commit()
    stored = get_group_binding(session, chat_id=chat_id)
    assert stored is not None
    return BindResult(stored, created=created)


def transfer_group_bindings(
    session: Session,
    *,
    household_id: int,
    from_user_id: int,
    to_user_id: int,
) -> int:
    """Keep group-binding audit references valid when a member leaves."""
    replacement = session.get(User, to_user_id)
    if replacement is None or replacement.household_id != household_id:
        raise GroupBindingUnauthorized("replacement is not a household member")
    rows = session.exec(
        select(GroupBinding).where(
            GroupBinding.household_id == household_id,
            GroupBinding.bound_by_user_id == from_user_id,
        )
    ).all()
    for row in rows:
        row.bound_by_user_id = to_user_id
        session.add(row)
    return len(rows)
