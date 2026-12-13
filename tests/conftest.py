from __future__ import annotations

import os
from pathlib import Path
import shutil
import sqlite3
from typing import Iterator

from fastapi.testclient import TestClient
import pytest

from app.core.security import create_access_token
from app.main import create_app

TEST_TOTP_SECRET = "pytest-deterministic-totp-secret-2026"
TEST_JWT_SECRET = "pytest-deterministic-jwt-secret-2026"


def login_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200, f"Login failed for {email}: {resp.text}"
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session", autouse=True)
def _fast_sqlite_for_tests() -> Iterator[None]:
    real_connect = sqlite3.connect

    def _connect_no_fsync(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        conn.execute("PRAGMA synchronous = OFF")
        return conn

    sqlite3.connect = _connect_no_fsync  # type: ignore[assignment]
    try:
        yield
    finally:
        sqlite3.connect = real_connect  # type: ignore[assignment]


@pytest.fixture(scope="session")
def _app():
    return create_app()


@pytest.fixture(scope="session")
def _seeded_session_bundle(
    tmp_path_factory: pytest.TempPathFactory,
    _app,
) -> tuple[Path, dict[str, dict[str, str]]]:
    base_dir = tmp_path_factory.mktemp("santa_seed_template")
    template_db = base_dir / "template.db"
    export_dir = base_dir / "exports"

    env_overrides = {
        "SANTA_DB_PATH": str(template_db),
        "SANTA_EXPORT_DIR": str(export_dir),
        "SANTA_AUTO_SEED": "true",
        "TOTP_SECRET": TEST_TOTP_SECRET,
        "SANTA_JWT_SECRET": TEST_JWT_SECRET,
    }
    previous = {key: os.environ.get(key) for key in env_overrides}
    os.environ.update(env_overrides)
    try:
        with TestClient(_app):
            pass
        conn = sqlite3.connect(str(template_db))
        conn.row_factory = sqlite3.Row
        try:
            rows = {
                row["email"]: dict(row)
                for row in conn.execute(
                    "SELECT id, email, role, email_verified FROM users"
                ).fetchall()
            }
        finally:
            conn.close()

        def _bearer(email: str) -> dict[str, str]:
            u = rows[email]
            token = create_access_token(
                user_id=int(u["id"]),
                email=u["email"],
                role=u["role"],
                email_verified=bool(u["email_verified"]),
            )
            return {"Authorization": f"Bearer {token}"}

        headers_map = {
            "organizer": _bearer("organizer@gmail.com"),
            "stage": _bearer("stage@gmail.com"),
            "alice": _bearer("alice@gmail.com"),
            "bob": _bearer("bob@gmail.com"),
        }
    finally:
        for key, old_val in previous.items():
            if old_val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old_val

    return template_db, headers_map


@pytest.fixture()
def client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    _app,
    _seeded_session_bundle: tuple[Path, dict[str, dict[str, str]]],
) -> Iterator[TestClient]:
    template_db, _ = _seeded_session_bundle
    db_path = tmp_path / "santa_revolver_test.db"
    export_dir = tmp_path / "exports"
    shutil.copy2(template_db, db_path)

    monkeypatch.setenv("SANTA_DB_PATH", str(db_path))
    monkeypatch.setenv("SANTA_EXPORT_DIR", str(export_dir))
    monkeypatch.setenv("SANTA_AUTO_SEED", "true")
    monkeypatch.setenv("TOTP_SECRET", TEST_TOTP_SECRET)
    monkeypatch.setenv("SANTA_JWT_SECRET", TEST_JWT_SECRET)

    with TestClient(_app) as test_client:
        yield test_client


@pytest.fixture()
def organizer_headers(
    _seeded_session_bundle: tuple[Path, dict[str, dict[str, str]]],
) -> dict[str, str]:
    return dict(_seeded_session_bundle[1]["organizer"])


@pytest.fixture()
def stage_headers(
    _seeded_session_bundle: tuple[Path, dict[str, dict[str, str]]],
) -> dict[str, str]:
    return dict(_seeded_session_bundle[1]["stage"])


@pytest.fixture()
def alice_headers(
    _seeded_session_bundle: tuple[Path, dict[str, dict[str, str]]],
) -> dict[str, str]:
    return dict(_seeded_session_bundle[1]["alice"])


@pytest.fixture()
def bob_headers(
    _seeded_session_bundle: tuple[Path, dict[str, dict[str, str]]],
) -> dict[str, str]:
    return dict(_seeded_session_bundle[1]["bob"])
