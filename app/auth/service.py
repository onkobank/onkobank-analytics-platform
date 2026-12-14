from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

import httpx2
from pydantic import BaseModel, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.http_requests import RequestService

SESSION_SECONDS = 8 * 60 * 60


class LoginRejected(Exception):
    pass


class AuthUnavailable(Exception):
    pass


class Attribute(BaseModel):
    attribute_name: str
    value: str | None = None


class Permission(BaseModel):
    application_id: UUID
    code: str


class VerifiedUser(BaseModel):
    id: UUID
    username: str
    enabled: bool
    email: str | None = None
    attributes: list[Attribute] = []
    permissions: list[Permission] = []


class Verification(BaseModel):
    user: VerifiedUser


class Profile(BaseModel):
    id: UUID
    username: str
    email: str | None = None
    institute: str | None = None
    license: str | None = None
    permissions: list[str]


class AuthVerifier:
    def __init__(
        self, requests: RequestService, base_url: str, key: str, application_id: UUID
    ) -> None:
        self.requests = requests
        self.url = base_url.rstrip("/") + "/internal/api/v1/auth/verify"
        self.key = key
        self.application_id = application_id

    async def verify(self, username: str, password: str) -> Profile:
        try:
            response = await self.requests.post_form(
                self.url,
                operation="auth.verify",
                headers={"X-Internal-Auth-Key": self.key},
                fields={"username": username, "password": password},
                response_fields=("user",),
            )
            if response.status_code in (401, 403):
                raise LoginRejected
            response.raise_for_status()
            user = Verification.model_validate_json(response.content).user
        except (httpx2.HTTPError, TimeoutError, ValidationError):
            raise AuthUnavailable from None

        if not user.enabled:
            raise LoginRejected
        attributes = {attribute.attribute_name: attribute.value for attribute in user.attributes}
        return Profile(
            id=user.id,
            username=user.username,
            email=user.email,
            institute=attributes.get("institute"),
            license=attributes.get("license"),
            permissions=sorted(
                {p.code for p in user.permissions if p.application_id == self.application_id}
            ),
        )


class Sessions:
    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self.factory = factory

    @staticmethod
    def digest(token: str) -> str:
        return sha256(token.encode()).hexdigest()

    async def load(self, token: str) -> Profile | None:
        try:
            async with self.factory() as session:
                profile = await session.scalar(
                    text("""
                        SELECT profile FROM auth_sessions
                        WHERE token_hash = :hash AND expires_at > now()
                    """),
                    {"hash": self.digest(token)},
                )
            return Profile.model_validate(profile) if profile is not None else None
        except (SQLAlchemyError, OSError, ValidationError):
            raise AuthUnavailable from None

    async def replace(self, profile: Profile, previous_token: str | None) -> str:
        token = token_urlsafe(32)
        try:
            async with self.factory.begin() as session:
                await session.execute(text("DELETE FROM auth_sessions WHERE expires_at <= now()"))
                if previous_token:
                    await self._delete(session, previous_token)
                await session.execute(
                    text("""
                        INSERT INTO auth_sessions (token_hash, profile, expires_at)
                        VALUES (:hash, CAST(:profile AS jsonb), now() + :seconds * interval '1 second')
                    """),
                    {
                        "hash": self.digest(token),
                        "profile": profile.model_dump_json(),
                        "seconds": SESSION_SECONDS,
                    },
                )
        except (SQLAlchemyError, OSError) as esc:
            raise AuthUnavailable from None
        return token

    async def revoke(self, token: str) -> None:
        try:
            async with self.factory.begin() as session:
                await self._delete(session, token)
        except (SQLAlchemyError, OSError):
            raise AuthUnavailable from None

    async def _delete(self, session: AsyncSession, token: str) -> None:
        await session.execute(
            text("DELETE FROM auth_sessions WHERE token_hash = :hash"),
            {"hash": self.digest(token)},
        )
