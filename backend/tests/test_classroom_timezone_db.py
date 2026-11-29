"""Database-backed coverage for classroom school-timezone projection."""

import asyncio
from uuid import uuid4

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.models import (
    ClassMembership,
    ClassRole,
    Classroom,
    MembershipStatus,
    School,
    User,
)
from app.domains.classrooms import list_user_classrooms


def test_teacher_classroom_listing_includes_school_timezone():
    async def scenario():
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with sessions() as session:
            school = School(
                name=f"Timezone School {uuid4()}",
                timezone="Asia/Kolkata",
                is_active=True,
            )
            teacher = User(
                full_name="Classroom Teacher",
                email=f"teacher-{uuid4()}@test.local",
                password_hash="test",
                is_active=True,
            )
            session.add_all([school, teacher])
            await session.flush()

            classroom = Classroom(
                school_id=school.id,
                name="Class 9-A",
                grade_label="Grade 9",
            )
            session.add(classroom)
            await session.flush()
            session.add(
                ClassMembership(
                    classroom_id=classroom.id,
                    user_id=teacher.id,
                    role=ClassRole.TEACHER,
                    status=MembershipStatus.ACTIVE,
                )
            )
            await session.commit()

            rows = await list_user_classrooms(session, user_id=teacher.id)

            assert len(rows) == 1
            returned_classroom, school_timezone = rows[0]
            assert returned_classroom.id == classroom.id
            assert school_timezone == "Asia/Kolkata"

        await engine.dispose()

    asyncio.run(scenario())
