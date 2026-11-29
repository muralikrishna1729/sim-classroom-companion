"""API authorization and response tests for classroom rosters."""
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.db.models import User
from app.main import app


class FakeResult:
    def __init__(self, scalar=None, rows=None):
        self.scalar = scalar
        self.rows = rows or []

    def scalar_one_or_none(self):
        return self.scalar

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self, results):
        self.results = iter(results)

    async def execute(self, statement):
        return next(self.results)


@pytest.fixture
def client():
    original_overrides = app.dependency_overrides.copy()

    async def override_db():
        yield None

    app.dependency_overrides[get_db] = override_db
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    app.dependency_overrides.update(original_overrides)


def user():
    return User(
        id=uuid4(),
        full_name="Roster Viewer",
        email="viewer@example.com",
        password_hash="not-used",
        is_active=True,
    )


def set_dependencies(actor, session):
    async def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = lambda: actor


def roster_fixture():
    classroom = SimpleNamespace(id=uuid4(), school_id=uuid4())
    student = SimpleNamespace(
        id=uuid4(),
        full_name="Demo Student",
        email="student@example.com",
    )
    membership = SimpleNamespace(status=SimpleNamespace(value="active"))
    telegram = SimpleNamespace(telegram_username="demo_student")
    return classroom, student, membership, telegram


def test_classroom_teacher_can_view_own_roster(client):
    actor = user()
    classroom, student, membership, telegram = roster_fixture()
    session = FakeSession([
        FakeResult(scalar=classroom),
        FakeResult(scalar=None),  # not a coordinator
        FakeResult(scalar=uuid4()),  # active teacher membership
        FakeResult(rows=[(student, membership, telegram)]),
    ])
    set_dependencies(actor, session)

    response = client.get(f"/api/v1/classrooms/{classroom.id}/students")

    assert response.status_code == 200
    assert response.json() == [{
        "user_id": str(student.id),
        "full_name": "Demo Student",
        "email": "student@example.com",
        "membership_status": "active",
        "telegram_linked": True,
        "telegram_username": "demo_student",
    }]


def test_school_coordinator_can_view_classroom_roster(client):
    actor = user()
    classroom, student, membership, _ = roster_fixture()
    session = FakeSession([
        FakeResult(scalar=classroom),
        FakeResult(scalar=uuid4()),  # active coordinator membership
        # The teacher membership query is still executed by the endpoint.
        FakeResult(scalar=None),
        FakeResult(rows=[(student, membership, None)]),
    ])
    set_dependencies(actor, session)

    response = client.get(f"/api/v1/classrooms/{classroom.id}/students")

    assert response.status_code == 200
    assert response.json()[0]["telegram_linked"] is False
    assert response.json()[0]["telegram_username"] is None


def test_unrelated_user_cannot_view_classroom_roster(client):
    actor = user()
    classroom, _, _, _ = roster_fixture()
    session = FakeSession([
        FakeResult(scalar=classroom),
        FakeResult(scalar=None),
        FakeResult(scalar=None),
    ])
    set_dependencies(actor, session)

    response = client.get(f"/api/v1/classrooms/{classroom.id}/students")

    assert response.status_code == 403
    assert response.json()["detail"] == "You cannot view this classroom roster."


def test_inactive_or_missing_classroom_is_not_exposed(client):
    actor = user()
    classroom_id = uuid4()
    session = FakeSession([FakeResult(scalar=None)])
    set_dependencies(actor, session)

    response = client.get(f"/api/v1/classrooms/{classroom_id}/students")

    assert response.status_code == 404
    assert response.json()["detail"] == "Classroom not found."
