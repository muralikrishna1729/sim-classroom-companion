"""Teacher-authorized Telegram assignment draft workflow."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Assignment,
    AssignmentTargetType,
    ClassMembership,
    ClassRole,
    Classroom,
    MembershipStatus,
    School,
    TelegramAssignmentDraft,
    TelegramIdentity,
    User,
)
from app.domains.assignments import DomainRuleViolation, create_assignment
from app.schemas.natural_language import AssignmentIntent
from app.services.telegram_notifications import (
    notify_assignment_recipients_via_telegram,
)


DRAFT_TTL = timedelta(minutes=10)


class TelegramAssignmentError(RuntimeError):
    """Raised when a Telegram assignment operation is not permitted."""


async def get_teacher_context(
    session: AsyncSession,
    *,
    telegram_user_id: int,
) -> tuple[User, list[tuple[Classroom, str]]]:
    """Resolve the linked active teacher and their authorized classrooms."""
    result = await session.execute(
        select(User)
        .join(TelegramIdentity, TelegramIdentity.user_id == User.id)
        .where(
            TelegramIdentity.telegram_user_id == telegram_user_id,
            User.is_active.is_(True),
        )
    )
    teacher = result.scalar_one_or_none()
    if teacher is None:
        raise TelegramAssignmentError(
            "Your Telegram account is not linked to an active SIM account. "
            "Use the SIM website to link it first."
        )

    result = await session.execute(
        select(Classroom, School.timezone)
        .join(School, School.id == Classroom.school_id)
        .join(ClassMembership, ClassMembership.classroom_id == Classroom.id)
        .where(
            ClassMembership.user_id == teacher.id,
            ClassMembership.role == ClassRole.TEACHER,
            ClassMembership.status == MembershipStatus.ACTIVE,
            School.is_active.is_(True),
        )
        .order_by(Classroom.name)
    )
    classrooms = list(result.all())
    if not classrooms:
        raise TelegramAssignmentError(
            "Your SIM account does not have an active teacher membership "
            "in any classroom."
        )
    return teacher, classrooms


def match_authorized_classroom(
    classrooms: list[tuple[Classroom, str]],
    classroom_reference: str,
) -> tuple[Classroom, str]:
    """Match a classroom name exactly within the teacher's authorized list."""
    normalized = classroom_reference.strip().casefold()
    matches = [
        (classroom, timezone_name)
        for classroom, timezone_name in classrooms
        if classroom.name.strip().casefold() == normalized
    ]
    if len(matches) != 1:
        available = ", ".join(classroom.name for classroom, _ in classrooms)
        raise TelegramAssignmentError(
            "I couldn't identify one exact classroom from your request. "
            f"Please use one of these classroom names: {available}"
        )
    return matches[0]


async def save_assignment_draft(
    session: AsyncSession,
    *,
    teacher_id: UUID,
    classroom_id: UUID,
    telegram_chat_id: int,
    intent: AssignmentIntent,
    due_at: datetime | None,
    timezone_name: str,
) -> TelegramAssignmentDraft:
    """Replace the teacher's previous pending preview in this chat."""
    now = datetime.now(timezone.utc)
    result = await session.execute(
        select(TelegramAssignmentDraft)
        .where(
            TelegramAssignmentDraft.teacher_id == teacher_id,
            TelegramAssignmentDraft.telegram_chat_id == telegram_chat_id,
            TelegramAssignmentDraft.status == "pending",
        )
        .with_for_update()
    )
    for previous in result.scalars().all():
        previous.status = "cancelled"

    draft = TelegramAssignmentDraft(
        teacher_id=teacher_id,
        classroom_id=classroom_id,
        telegram_chat_id=telegram_chat_id,
        intent_data=intent.model_dump(mode="json"),
        due_at=due_at,
        timezone=timezone_name,
        status="pending",
        expires_at=now + DRAFT_TTL,
    )
    session.add(draft)
    await session.flush()
    return draft


async def cancel_assignment_draft(
    session: AsyncSession,
    *,
    draft_id: UUID,
    teacher_id: UUID,
    telegram_chat_id: int,
) -> bool:
    """Cancel a pending draft only when it belongs to this teacher and chat."""
    result = await session.execute(
        select(TelegramAssignmentDraft)
        .where(
            TelegramAssignmentDraft.id == draft_id,
            TelegramAssignmentDraft.teacher_id == teacher_id,
            TelegramAssignmentDraft.telegram_chat_id == telegram_chat_id,
        )
        .with_for_update()
    )
    draft = result.scalar_one_or_none()
    if draft is None or draft.status != "pending":
        return False
    draft.status = "cancelled"
    await session.commit()
    return True


async def confirm_assignment_draft(
    session: AsyncSession,
    *,
    draft_id: UUID,
    telegram_user_id: int,
    telegram_chat_id: int,
) -> Assignment:
    """Atomically create an assignment from an authorized pending draft."""
    result = await session.execute(
        select(TelegramAssignmentDraft)
        .where(
            TelegramAssignmentDraft.id == draft_id,
            TelegramAssignmentDraft.telegram_chat_id == telegram_chat_id,
            TelegramAssignmentDraft.status == "pending",
        )
        .with_for_update()
    )
    draft = result.scalar_one_or_none()
    if draft is None:
        raise TelegramAssignmentError(
            "This assignment preview is no longer available. "
            "Please send the assignment request again."
        )

    now = datetime.now(timezone.utc)
    expires_at = draft.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        draft.status = "expired"
        await session.commit()
        raise TelegramAssignmentError(
            "This assignment preview has expired. Please send it again."
        )

    identity_result = await session.execute(
        select(User)
        .join(TelegramIdentity, TelegramIdentity.user_id == User.id)
        .where(
            TelegramIdentity.telegram_user_id == telegram_user_id,
            TelegramIdentity.user_id == draft.teacher_id,
            User.is_active.is_(True),
        )
    )
    teacher = identity_result.scalar_one_or_none()
    if teacher is None:
        raise TelegramAssignmentError(
            "Your Telegram identity no longer matches this assignment preview."
        )

    membership_result = await session.execute(
        select(ClassMembership.id)
        .join(Classroom, Classroom.id == ClassMembership.classroom_id)
        .join(School, School.id == Classroom.school_id)
        .where(
            ClassMembership.classroom_id == draft.classroom_id,
            ClassMembership.user_id == teacher.id,
            ClassMembership.role == ClassRole.TEACHER,
            ClassMembership.status == MembershipStatus.ACTIVE,
            School.is_active.is_(True),
        )
    )
    if membership_result.scalar_one_or_none() is None:
        raise TelegramAssignmentError(
            "You no longer have teacher access to this classroom. "
            "The assignment was not created."
        )

    intent = AssignmentIntent.model_validate(draft.intent_data)
    if intent.target_type != "class":
        raise TelegramAssignmentError(
            "This version supports class-wide assignments only."
        )

    try:
        assignment = await create_assignment(
            session,
            actor_user_id=teacher.id,
            classroom_id=draft.classroom_id,
            title=intent.title or "",
            instructions=intent.instructions or "",
            target_type=AssignmentTargetType.CLASS,
            timezone_name=draft.timezone,
            due_at=draft.due_at,
        )
    except DomainRuleViolation as exc:
        raise TelegramAssignmentError(str(exc)) from exc

    draft.status = "confirmed"
    await session.commit()
    await session.refresh(assignment)

    await notify_assignment_recipients_via_telegram(
        session,
        assignment_id=assignment.id,
        assignment_title=assignment.title,
        due_at=assignment.due_at,
        timezone_name=assignment.timezone,
    )
    return assignment
