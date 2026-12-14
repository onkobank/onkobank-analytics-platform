import os
from pathlib import Path
from urllib.parse import parse_qs
from uuid import UUID, uuid4

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://reader@localhost/kmplot")

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.auth.service import AuthUnavailable, AuthVerifier, LoginRejected, Profile, Sessions
from app.config import Settings
from app.http_requests import RequestService
from app.main import JsonFormatter, create_app

APPLICATION_ID = UUID("bff95a32-ea98-49b6-8140-3bb5e6413b17")
USER_ID = UUID("ffa954f2-4e90-42de-aae2-53957922e7ec")
ORIGIN = {"Origin": "http://testserver"}


def upstream_user() -> dict:
    return {
        "id": str(USER_ID),
        "enabled": True,
        "username": "<Example>",
        "email": "example@example.test",
        "attributes": [
            {"attribute_name": "institute", "value": "Example University"},
            {"attribute_name": "license", "value": "Academic"},
            {"attribute_name": "unrelated", "value": "private value"},
        ],
        "permissions": [
            {"application_id": str(APPLICATION_ID), "code": "bladder"},
            {"application_id": str(APPLICATION_ID), "code": "colon"},
            {"application_id": str(USER_ID), "code": "admin"},
        ],
    }


async def test_verifier_sends_urlencoded_form_and_selects_profile_fields(caplog) -> None:
    caplog.set_level("INFO", logger="app.http_requests")

    def respond(request: httpx2.Request) -> httpx2.Response:
        assert request.method == "POST"
        assert str(request.url) == "http://auth.test:8081/internal/api/v1/auth/verify"
        assert request.headers["X-Internal-Auth-Key"] == "test-key"
        assert request.headers["Content-Type"] == "application/x-www-form-urlencoded"
        assert parse_qs(request.read().decode(), keep_blank_values=True) == {
            "username": ["example"],
            "password": ["pass+word"],
        }
        return httpx2.Response(200, json={"user": upstream_user()})

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(respond)) as http:
        profile = await AuthVerifier(
            RequestService(http), "http://auth.test:8081", "test-key", APPLICATION_ID
        ).verify("example", "pass+word")
    assert profile == Profile(
        id=USER_ID,
        username="<Example>",
        email="example@example.test",
        institute="Example University",
        license="Academic",
        permissions=["bladder", "colon"],
    )

    record = next(record for record in caplog.records if record.name == "app.http_requests")
    assert record.request_body == {"username": "[REDACTED]", "password": "********"}
    assert record.response_body["fields"] == {"user": "[REDACTED]"}
    assert record.status_code == 200
    output = JsonFormatter().format(record)
    assert '"destination_host": "auth.test"' in output
    assert '"destination_port": 8081' in output
    assert '"destination_path": "/internal/api/v1/auth/verify"' in output
    for value in ("pass+word", "test-key", "example@example.test", "private value", "<Example>"):
        assert value not in output


@pytest.mark.parametrize(
    ("status", "user", "error"),
    [
        (401, {}, LoginRejected),
        (403, {}, LoginRejected),
        (200, {**upstream_user(), "enabled": False}, LoginRejected),
        (200, {}, AuthUnavailable),
        (302, {}, AuthUnavailable),
        (500, {}, AuthUnavailable),
    ],
)
async def test_verifier_errors(status: int, user: dict, error: type[Exception]) -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(status, json={"user": user})

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(respond)) as http:
        with pytest.raises(error):
            await AuthVerifier(
                RequestService(http), "http://auth.test", "test-key", APPLICATION_ID
            ).verify("example", "password")


async def test_verifier_timeout() -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("timeout")

    async with httpx2.AsyncClient(transport=httpx2.MockTransport(respond)) as http:
        with pytest.raises(AuthUnavailable):
            await AuthVerifier(
                RequestService(http), "http://auth.test", "test-key", APPLICATION_ID
            ).verify("example", "password")


class StubSessions:
    def __init__(self) -> None:
        self.profiles: dict[str, Profile] = {}
        self.issued = 0

    async def load(self, token: str) -> Profile | None:
        return self.profiles.get(token)

    async def replace(self, profile: Profile, previous_token: str | None) -> str:
        if previous_token:
            await self.revoke(previous_token)
        self.issued += 1
        token = f"test-session-{self.issued}"
        self.profiles[token] = profile
        return token

    async def revoke(self, token: str) -> None:
        self.profiles.pop(token, None)


class StubVerifier:
    async def verify(self, username: str, password: str) -> Profile:
        if password != "correct":
            raise LoginRejected
        return Profile(
            id=USER_ID,
            username="<Example>",
            email="example@example.test",
            institute="Example University",
            permissions=["colon"],
        )


def test_login_profile_and_revocation() -> None:
    app = create_app(Settings(database_url="postgresql+asyncpg://reader@localhost/kmplot"))
    with TestClient(app, follow_redirects=False) as client:
        assert client.get("/login").status_code == 503
        assert client.get("/profile").headers["location"] == "/login"
        app.state.auth_verifier = StubVerifier()
        app.state.auth_sessions = StubSessions()
        assert 'autocomplete="current-password"' in client.get("/login").text
        data = {"username": "example", "password": "incorrect"}
        assert client.post("/login", data=data).status_code == 403
        assert (
            client.post("/login", data=data, headers={"Origin": "https://other.test"}).status_code
            == 403
        )
        failed = client.post("/login", data=data, headers=ORIGIN)
        assert failed.status_code == 401
        assert "incorrect" not in failed.text
        assert "set-cookie" not in failed.headers

        data["password"] = "correct"
        logged_in = client.post("/login", data=data, headers=ORIGIN)
        assert logged_in.status_code == 303
        assert logged_in.headers["location"] == "/profile"
        assert "HttpOnly" in logged_in.headers["set-cookie"]
        assert "SameSite=lax" in logged_in.headers["set-cookie"]
        assert "Max-Age=28800" in logged_in.headers["set-cookie"]
        assert logged_in.headers["cache-control"] == "no-store"
        old_token = client.cookies["onkobank_session"]

        profile = client.get("/profile")
        assert profile.status_code == 200
        assert profile.headers["cache-control"] == "no-store"
        assert "&lt;Example&gt;" in profile.text
        assert "example@example.test" in profile.text
        assert "Example University" in profile.text
        assert "Not provided" in profile.text
        assert "colon" not in profile.text
        assert "Log out" in client.get("/").text

        client.post("/login", data=data, headers=ORIGIN)
        assert old_token not in app.state.auth_sessions.profiles
        new_token = client.cookies["onkobank_session"]
        assert client.post("/logout").status_code == 403
        assert client.post("/logout", headers=ORIGIN).headers["location"] == "/"
        assert "onkobank_session" not in client.cookies
        client.cookies.set("onkobank_session", new_token)
        assert client.get("/profile").headers["location"] == "/login"


@pytest.mark.integration
@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="Requires disposable PostgreSQL")
async def test_session_migration_expiry_and_persistence() -> None:
    engine = create_async_engine(os.environ["TEST_DATABASE_URL"])
    schema = f"auth_test_{uuid4().hex}"
    scoped_engine = create_async_engine(
        os.environ["TEST_DATABASE_URL"], connect_args={"server_settings": {"search_path": schema}}
    )
    try:
        async with engine.begin() as conn:
            await conn.exec_driver_sql(f"CREATE SCHEMA {schema}")
        async with scoped_engine.begin() as conn:
            migration = Path("migrations/results/002_create_auth_sessions.sql").read_text()
            raw = await conn.get_raw_connection()
            await raw.driver_connection.execute(migration)

        factory = async_sessionmaker(scoped_engine)
        sessions = Sessions(factory)
        profile = Profile(id=USER_ID, username="Example", permissions=["colon"])
        token = await sessions.replace(profile, None)
        assert await Sessions(factory).load(token) == profile

        next_token = await sessions.replace(profile, token)
        assert await sessions.load(token) is None
        async with factory.begin() as session:
            await session.execute(text("UPDATE auth_sessions SET expires_at = now()"))
        assert await sessions.load(next_token) is None

        token = await sessions.replace(profile, None)
        await sessions.revoke(token)
        assert await sessions.load(token) is None
    finally:
        await scoped_engine.dispose()
        async with engine.begin() as conn:
            await conn.exec_driver_sql(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        await engine.dispose()
