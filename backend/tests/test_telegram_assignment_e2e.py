"""End-to-end Telegram teacher assignment workflow against SQLite.

Groq and Telegram network calls are stubbed; the HTTP webhook, SQLAlchemy
persistence, authorization, draft confirmation, and assignment domain service
run as they do in the application.
"""

from __future__ import annotations

from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api import telegram
from app.core.config import get_settings
from app.db.base import Base
from app.db.models import (
    Assignment, AssignmentRecipient, ClassMembership, ClassRole, Classroom,
    MembershipStatus, School, TelegramIdentity, User,
)
from app.db.session import get_db
from app.dependencies import auth as auth_dependencies
from app.main import app


@pytest.mark.asyncio
async def test_teacher_can_preview_confirm_and_retry_assignment_once(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    await engine.begin().__aenter__()  # keep connection lifecycle explicit
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    teacher_id, student_one_id, student_two_id = uuid4(), uuid4(), uuid4()
    classroom_id = uuid4()
    async with session_factory() as session:
        session.add_all([
            School(id=uuid4(), name="SIM Demo Academy", timezone="Asia/Kolkata"),
        ])
        await session.flush()
        school = await session.scalar(select(School).where(School.name == "SIM Demo Academy"))
        teacher = User(
            id=teacher_id, full_name="Teacher", email="teacher-e2e@example.com",
            password_hash="test", is_active=True,
        )
        student_one = User(
            id=student_one_id, full_name="Student One", email="student1-e2e@example.com",
            password_hash="test", is_active=True,
        )
        student_two = User(
            id=student_two_id, full_name="Student Two", email="student2-e2e@example.com",
            password_hash="test", is_active=True,
        )
        classroom = Classroom(id=classroom_id, school_id=school.id, name="Class 10-A")
        session.add_all([
            teacher, student_one, student_two, classroom,
            TelegramIdentity(user_id=teacher_id, telegram_user_id=900001),
            ClassMembership(
                classroom_id=classroom_id, user_id=teacher_id,
                role=ClassRole.TEACHER, status=MembershipStatus.ACTIVE,
            ),
            ClassMembership(
                classroom_id=classroom_id, user_id=student_one_id,
                role=ClassRole.STUDENT, status=MembershipStatus.ACTIVE,
            ),
            ClassMembership(
                classroom_id=classroom_id, user_id=student_two_id,
                role=ClassRole.STUDENT, status=MembershipStatus.ACTIVE,
            ),
        ])
        await session.commit()

    original_overrides = app.dependency_overrides.copy()

    async def override_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_bot_token", "test-bot-token")
    monkeypatch.setattr(settings, "telegram_webhook_secret", "s" * 32)

    async def fake_intent(*args, **kwargs):
        from app.schemas.natural_language import AssignmentIntent
        return AssignmentIntent(
            title="Algebra exercises",
            instructions="Complete exercises 5.1 and 5.2.",
            classroom_reference="Class 10-A",
            target_type="class",
            due_date_phrase=None,
        )

    sent = {}

    async def fake_send(self, *, chat_id, text, parse_mode=None, reply_markup=None):
        sent.update(chat_id=chat_id, text=text, reply_markup=reply_markup)
        return {}

    async def fake_answer(self, *, callback_query_id, text=None):
        sent["callback_answer"] = text
        return {}

    monkeypatch.setattr(telegram, "extract_assignment_intent", fake_intent)
    monkeypatch.setattr(telegram.TelegramBotClient, "send_message", fake_send)
    monkeypatch.setattr(telegram.TelegramBotClient, "answer_callback_query", fake_answer)

    try:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            headers = {"X-Telegram-Bot-Api-Secret-Token": "s" * 32}
            preview = await client.post(
                "/api/v1/telegram/webhook",
                headers=headers,
                json={
                    "update_id": 7001,
                    "message": {
                        "message_id": 11,
                        "chat": {"id": 900001, "type": "private"},
                        "from": {"id": 900001, "username": "teacher"},
                        "text": "Assign algebra exercises to Class 10-A.",
                    },
                },
            )
            assert preview.status_code == 200
            assert "Algebra exercises" in sent["text"]
            keyboard = sent["reply_markup"]["inline_keyboard"]
            confirm_data = keyboard[0][0]["callback_data"]

            confirmed = await client.post(
                "/api/v1/telegram/webhook",
                headers=headers,
                json={
                    "update_id": 7002,
                    "callback_query": {
                        "id": "callback-confirm-1",
                        "from": {"id": 900001, "username": "teacher"},
                        "message": {
                            "message_id": 12,
                            "chat": {"id": 900001, "type": "private"},
                            "from": {"id": 900001},
                            "text": "Assignment preview",
                        },
                        "data": confirm_data,
                    },
                },
            )
            assert confirmed.status_code == 200
            assert sent["callback_answer"].startswith("Assignment created")

            duplicate = await client.post(
                "/api/v1/telegram/webhook",
                headers=headers,
                json={
                    "update_id": 7002,
                    "callback_query": {
                        "id": "callback-confirm-1-retry",
                        "from": {"id": 900001, "username": "teacher"},
                        "message": {
                            "message_id": 12,
                            "chat": {"id": 900001, "type": "private"},
                            "from": {"id": 900001},
                            "text": "Assignment preview",
                        },
                        "data": confirm_data,
                    },
                },
            )
            assert duplicate.status_code == 200

        async with session_factory() as session:
            assignment_count = await session.scalar(select(func.count()).select_from(Assignment))
            recipient_count = await session.scalar(
                select(func.count()).select_from(AssignmentRecipient)
            )
            assert assignment_count == 1
            assert recipient_count == 2
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)
        await engine.dispose()
