"""School creation and school-level access rules."""
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.models import ClassMembership, MembershipStatus, School, SchoolMembership, SchoolRole

class SchoolRuleViolation(Exception):
    """Raised when an actor is not allowed to create a school."""


async def create_school(db: AsyncSession, *, actor_user_id, name: str, timezone: str) -> School:
    # First-time users may create their initial school. Existing classroom
    # members may create another school only if they already coordinate one.
    has_active_coordinator = exists(
        select(SchoolMembership.id).where(
            SchoolMembership.user_id == actor_user_id,
            SchoolMembership.role == SchoolRole.COORDINATOR,
            SchoolMembership.status == MembershipStatus.ACTIVE,
        )
    )
    has_class_membership = exists(
        select(ClassMembership.id).where(
            ClassMembership.user_id == actor_user_id,
            ClassMembership.status == MembershipStatus.ACTIVE,
        )
    )
    access_result = await db.execute(select(has_active_coordinator, has_class_membership))
    is_coordinator, has_class_role = access_result.one()
    if has_class_role and not is_coordinator:
        raise SchoolRuleViolation(
            "Only a school coordinator can create another school. Ask your coordinator to grant access."
        )

    school = School(name=name, timezone=timezone, is_active=True)
    db.add(school)
    await db.flush()
    db.add(SchoolMembership(school_id=school.id, user_id=actor_user_id, role=SchoolRole.COORDINATOR, status=MembershipStatus.ACTIVE))
    await db.flush()
    return school

async def list_user_schools(db: AsyncSession, *, user_id):
    result = await db.execute(
        select(School).join(SchoolMembership, SchoolMembership.school_id == School.id)
        .where(SchoolMembership.user_id == user_id, SchoolMembership.status == MembershipStatus.ACTIVE, School.is_active.is_(True))
    )
    return list(result.scalars().all())
