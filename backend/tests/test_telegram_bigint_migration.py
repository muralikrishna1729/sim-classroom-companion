"""Integration tests for the Telegram user ID type migration."""
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from sqlalchemy.engine import URL


BACKEND_DIR = Path(__file__).resolve().parents[1]
REVISION = "b8e4a6d2c913"
PREVIOUS_REVISION = "0cbd6a87d58f"


def _create_stamped_database(path: Path, telegram_user_id: int) -> None:
    connection = sqlite3.connect(path)
    try:
        connection.execute(
            """
            CREATE TABLE telegram_identities (
                id TEXT PRIMARY KEY NOT NULL,
                telegram_user_id INTEGER NOT NULL,
                telegram_username VARCHAR(64)
            )
            """
        )
        connection.execute(
            "INSERT INTO telegram_identities (id, telegram_user_id) "
            "VALUES ('identity-1', ?)",
            (telegram_user_id,),
        )
        connection.execute(
            "CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"
        )
        connection.execute(
            "INSERT INTO alembic_version (version_num) VALUES (?)",
            (PREVIOUS_REVISION,),
        )
        connection.commit()
    finally:
        connection.close()


def _run_alembic(path: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    backend_path = str(BACKEND_DIR)
    environment["PYTHONPATH"] = os.pathsep.join(
        filter(None, (backend_path, environment.get("PYTHONPATH")))
    )
    environment["DATABASE_URL"] = str(
        URL.create("sqlite+aiosqlite", database=str(path))
    )
    command = (
        "from alembic.config import CommandLine; "
        f"CommandLine().main(argv={list(arguments)!r})"
    )
    return subprocess.run(
        [sys.executable, "-c", command],
        cwd=BACKEND_DIR,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


def _column_type_and_value(path: Path) -> tuple[str, int]:
    connection = sqlite3.connect(path)
    try:
        column_type = next(
            row[2]
            for row in connection.execute(
                "PRAGMA table_info(telegram_identities)"
            )
            if row[1] == "telegram_user_id"
        )
        value = connection.execute(
            "SELECT telegram_user_id FROM telegram_identities "
            "WHERE id = 'identity-1'"
        ).fetchone()[0]
        return column_type, value
    finally:
        connection.close()


def test_bigint_migration_refuses_unsafe_downgrade(tmp_path: Path) -> None:
    database_path = tmp_path / "out-of-range.db"
    telegram_user_id = 9_876_543_210
    _create_stamped_database(database_path, telegram_user_id)

    upgrade = _run_alembic(database_path, "upgrade", REVISION)
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    assert _column_type_and_value(database_path) == ("BIGINT", telegram_user_id)

    downgrade = _run_alembic(
        database_path, "downgrade", PREVIOUS_REVISION
    )
    assert downgrade.returncode != 0
    assert "exceed the 32-bit signed integer range" in (
        downgrade.stdout + downgrade.stderr
    )
    assert _column_type_and_value(database_path) == ("BIGINT", telegram_user_id)


def test_bigint_migration_downgrades_in_range_value_without_loss(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "in-range.db"
    telegram_user_id = 1_234_567_890
    _create_stamped_database(database_path, telegram_user_id)

    upgrade = _run_alembic(database_path, "upgrade", REVISION)
    assert upgrade.returncode == 0, upgrade.stdout + upgrade.stderr
    assert _column_type_and_value(database_path) == ("BIGINT", telegram_user_id)

    downgrade = _run_alembic(
        database_path, "downgrade", PREVIOUS_REVISION
    )
    assert downgrade.returncode == 0, downgrade.stdout + downgrade.stderr
    assert _column_type_and_value(database_path) == ("INTEGER", telegram_user_id)
