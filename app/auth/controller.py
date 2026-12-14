from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from starlette.requests import ClientDisconnect

from app.auth.service import SESSION_SECONDS, AuthUnavailable, LoginRejected

COOKIE = "onkobank_session"
NO_STORE = {"Cache-Control": "no-store"}
UNAVAILABLE = "Login is temporarily unavailable."
router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=Path(__file__).parent.parent / "templates")


def same_origin(request: Request) -> bool:
    source = request.headers.get("origin", request.headers.get("referer", ""))
    try:
        submitted = urlsplit(source)
        expected = urlsplit(str(request.base_url))
        return (
            submitted.scheme == expected.scheme
            and submitted.hostname == expected.hostname
            and (submitted.port or default_port(submitted.scheme))
            == (expected.port or default_port(expected.scheme))
            and submitted.username is None
            and submitted.password is None
        )
    except ValueError:
        return False


def default_port(scheme: str) -> int:
    return 443 if scheme == "https" else 80


async def credentials(request: Request) -> tuple[str, str]:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip()
    if content_type != "application/x-www-form-urlencoded":
        raise LoginRejected
    body = bytearray()
    try:
        async for chunk in request.stream():
            if len(body) + len(chunk) > 16_384:
                raise LoginRejected
            body.extend(chunk)
        fields = parse_qs(body.decode(), max_num_fields=2, errors="strict")
    except (ValueError, ClientDisconnect):
        raise LoginRejected from None
    usernames = fields.get("username", [])
    passwords = fields.get("password", [])
    if len(usernames) != 1 or len(passwords) != 1:
        raise LoginRejected
    return usernames[0], passwords[0]


def login_page(request: Request, message: str | None = None, status: int = 200) -> Response:
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"message": message, "available": request.app.state.auth_verifier is not None},
        status_code=status,
        headers=NO_STORE,
    )


@router.get("/login", response_class=HTMLResponse)
async def show_login(request: Request) -> Response:
    if request.state.profile is not None:
        return RedirectResponse("/profile", 303, headers=NO_STORE)
    if request.app.state.auth_verifier is None:
        return login_page(request, UNAVAILABLE, 503)
    return login_page(request)


@router.post("/login", response_class=HTMLResponse)
async def submit_login(request: Request) -> Response:
    if not same_origin(request):
        return login_page(request, "The request was rejected.", 403)
    verifier = request.app.state.auth_verifier
    sessions = request.app.state.auth_sessions
    if verifier is None:
        return login_page(request, UNAVAILABLE, 503)
    try:
        username, password = await credentials(request)
        profile = await verifier.verify(username, password)
        token = await sessions.replace(profile, request.cookies.get(COOKIE))
    except LoginRejected:
        return login_page(request, "Invalid username or password.", 401)
    except AuthUnavailable:
        return login_page(request, UNAVAILABLE, 503)

    response = RedirectResponse("/profile", 303, headers=NO_STORE)
    response.set_cookie(
        COOKIE,
        token,
        max_age=SESSION_SECONDS,
        httponly=True,
        samesite="lax",
        secure=request.app.state.auth_secure_cookie,
    )
    return response


@router.get("/profile", response_class=HTMLResponse)
async def show_profile(request: Request) -> Response:
    if request.state.profile is None:
        if request.state.auth_unavailable:
            return Response("Profile is temporarily unavailable.", 503, headers=NO_STORE)
        return RedirectResponse("/login", 303, headers=NO_STORE)
    return templates.TemplateResponse(request=request, name="profile.html", headers=NO_STORE)


@router.post("/logout")
async def logout(request: Request) -> Response:
    if not same_origin(request):
        return Response("The request was rejected.", 403, headers=NO_STORE)
    token = request.cookies.get(COOKIE)
    sessions = request.app.state.auth_sessions
    if token and sessions is not None:
        try:
            await sessions.revoke(token)
        except AuthUnavailable:
            return Response("Logout is temporarily unavailable.", 503, headers=NO_STORE)

    response = RedirectResponse("/", 303, headers=NO_STORE)
    response.delete_cookie(
        COOKIE, httponly=True, samesite="lax", secure=request.app.state.auth_secure_cookie
    )
    return response
