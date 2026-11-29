"""HTTP endpoints for classroom management."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    ClassMembership,
    ClassRole,
    Classroom,
    MembershipStatus,
    School,
    SchoolMembership,
    SchoolRole,
    TelegramIdentity,
    User,
)
from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.domains.classrooms import (
    ClassroomRuleViolation,
    add_classroom_member,
    create_classroom,
    list_user_classrooms,
)
from app.schemas.classroom import (
    ClassroomCreateRequest,
    ClassroomMemberRequest,
    ClassroomTeacherEmailRequest,
    ClassroomStudentEmailRequest,
    ClassroomMembershipResponse,
    ClassroomResponse,
    ClassroomStudentResponse,
)

router = APIRouter(prefix="/classrooms", tags=["Classrooms"])


@router.post(
    "",
    response_model=ClassroomResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_classroom_endpoint(
    request: ClassroomCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ClassroomResponse:
    """Create a classroom as an authorized school coordinator."""

    try:
        classroom, school_timezone = await create_classroom(
            db,
            actor_user_id=current_user.id,
            school_id=request.school_id,
            name=request.name,
            grade_label=request.grade_label,
        )
        await db.commit()
        await db.refresh(classroom)

    except ClassroomRuleViolation as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from None

    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A classroom with this name may already exist in this school.",
        ) from None

    return ClassroomResponse(
        id=classroom.id,
        school_id=classroom.school_id,
        name=classroom.name,
        grade_label=classroom.grade_label,
        school_timezone=school_timezone,
    )


@router.get(
    "",
    response_model=list[ClassroomResponse],
)
async def get_classrooms(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[ClassroomResponse]:
    """List classrooms accessible to the authenticated user."""

    classrooms = await list_user_classrooms(
        db,
        user_id=current_user.id,
    )

    return [
        ClassroomResponse(
            id=classroom.id,
            school_id=classroom.school_id,
            name=classroom.name,
            grade_label=classroom.grade_label,
            school_timezone=school_timezone,
        )
        for classroom, school_timezone in classrooms
    ]


async def _add_member(
    *,
    classroom_id: UUID,
    request: ClassroomMemberRequest,
    role: ClassRole,
    current_user: User,
    db: AsyncSession,
) -> ClassroomMembershipResponse:
    try:
        membership = await add_classroom_member(
            db,
            actor_user_id=current_user.id,
            classroom_id=classroom_id,
            user_id=request.user_id,
            role=role,
        )

        await db.commit()
        await db.refresh(membership)

    except ClassroomRuleViolation as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from None

    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not create the classroom membership.",
        ) from None

    return ClassroomMembershipResponse(
        classroom_id=membership.classroom_id,
        user_id=membership.user_id,
        role=membership.role.value,
        status=membership.status.value,
    )


@router.post(
    "/{classroom_id}/teachers",
    response_model=ClassroomMembershipResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_teacher(
    classroom_id: UUID,
    request: ClassroomMemberRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ClassroomMembershipResponse:
    """Add a registered user as a classroom teacher."""

    return await _add_member(
        classroom_id=classroom_id,
        request=request,
        role=ClassRole.TEACHER,
        current_user=current_user,
        db=db,
    )


@router.post(
    "/{classroom_id}/teachers/by-email",
    response_model=ClassroomMembershipResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_teacher_by_email(
    classroom_id: UUID,
    request: ClassroomTeacherEmailRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ClassroomMembershipResponse:
    """Assign an already registered account as a teacher using its email."""
    result = await db.execute(
        select(User).where(func.lower(User.email) == request.email, User.is_active.is_(True))
    )
    target_user = result.scalar_one_or_none()
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active account was found for that email. Ask the teacher to register first.",
        )
    return await _add_member(
        classroom_id=classroom_id,
        request=ClassroomMemberRequest(user_id=target_user.id),
        role=ClassRole.TEACHER,
        current_user=current_user,
        db=db,
    )


@router.post(
    "/{classroom_id}/students/by-email",
    response_model=ClassroomMembershipResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_student_by_email(
    classroom_id: UUID,
    request: ClassroomStudentEmailRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ClassroomMembershipResponse:
    """Enroll an existing registered student by email."""
    result = await db.execute(
        select(User).where(func.lower(User.email) == request.email, User.is_active.is_(True))
    )
    target_user = result.scalar_one_or_none()
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active account was found for that email. Ask the student to register first.",
        )
    return await _add_member(
        classroom_id=classroom_id,
        request=ClassroomMemberRequest(user_id=target_user.id),
        role=ClassRole.STUDENT,
        current_user=current_user,
        db=db,
    )


@router.post(
    "/{classroom_id}/students",
    response_model=ClassroomMembershipResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_student(
    classroom_id: UUID,
    request: ClassroomMemberRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ClassroomMembershipResponse:
    """Add a registered user as a classroom student."""

    return await _add_member(
        classroom_id=classroom_id,
        request=request,
        role=ClassRole.STUDENT,
        current_user=current_user,
        db=db,
    )


@router.get(
    "/{classroom_id}/students",
    response_model=list[ClassroomStudentResponse],
)
async def list_classroom_students(
    classroom_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[ClassroomStudentResponse]:
    """List student memberships for an authorized classroom."""
    classroom_result = await db.execute(
        select(Classroom).join(School, School.id == Classroom.school_id).where(
            Classroom.id == classroom_id, School.is_active.is_(True),
        )
    )
    classroom = classroom_result.scalar_one_or_none()
    if classroom is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Classroom not found.")

    coordinator_result = await db.execute(select(SchoolMembership.id).where(
        SchoolMembership.school_id == classroom.school_id,
        SchoolMembership.user_id == current_user.id,
        SchoolMembership.role == SchoolRole.COORDINATOR,
        SchoolMembership.status == MembershipStatus.ACTIVE,
    ))
    teacher_result = await db.execute(select(ClassMembership.id).where(
        ClassMembership.classroom_id == classroom_id,
        ClassMembership.user_id == current_user.id,
        ClassMembership.role == ClassRole.TEACHER,
        ClassMembership.status == MembershipStatus.ACTIVE,
    ))
    if coordinator_result.scalar_one_or_none() is None and teacher_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You cannot view this classroom roster.")

    rows_result = await db.execute(
        select(User, ClassMembership, TelegramIdentity)
        .join(ClassMembership, ClassMembership.user_id == User.id)
        .outerjoin(TelegramIdentity, TelegramIdentity.user_id == User.id)
        .where(ClassMembership.classroom_id == classroom_id, ClassMembership.role == ClassRole.STUDENT)
        .order_by(User.full_name.asc(), User.email.asc())
    )
    return [ClassroomStudentResponse(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        membership_status=membership.status.value,
        telegram_linked=telegram_identity is not None,
        telegram_username=telegram_identity.telegram_username if telegram_identity else None,
    ) for user, membership, telegram_identity in rows_result.all()]
