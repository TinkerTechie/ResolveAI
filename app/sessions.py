import asyncio
import os
import secrets
import time

import jwt
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, SecretStr
from redis.asyncio import Redis
from redis.exceptions import RedisError

from .accounts import CUSTOMER_MIN, matches
from .db import engine, run

router = APIRouter(prefix="/api/auth")
desk = os.environ["CUSTOMER_ID"]
key = os.environ["JWT_SECRET"]
if len(key) < 32 or key in (os.getenv("ADMIN_TOKEN"), os.getenv("CUSTOMER_TOKEN")):
    raise RuntimeError("Use a separate JWT_SECRET of at least 32 characters")
slot = asyncio.Semaphore(1)
ttl = 900


from typing import Literal


class Login(BaseModel):
    portal: Literal["staff", "customer"] | None = None
    username: str = Field(min_length=1, max_length=254)
    remember: bool = False
    password: SecretStr = Field(min_length=1, max_length=128)


async def cache(command, *args):
    try:
        async with asyncio.timeout(3):
            async with Redis.from_url(os.environ["REDIS_URL"]) as redis:
                return await getattr(redis, command)(*args)
    except (RedisError, TimeoutError):
        raise HTTPException(503, "Session store unavailable") from None


@router.post("/login")
async def login(body: Login):
    name = body.username.strip().lower()
    count = await cache(
        "eval",
        "local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],60) end; return n",
        1,
        "login:" + desk + ":" + name,
    )
    if count > 6:
        raise HTTPException(429, "Try again later", headers={"Retry-After": "60"})
    if slot.locked():
        raise HTTPException(
            429, "Login busy. Retry shortly", headers={"Retry-After": "1"}
        )
    async with slot:
        async with engine.connect() as c:
            user = (
                await run(
                    c,
                    "SELECT a.username,password_hash,version,access_role FROM accounts a LEFT JOIN customer_identity i USING(username) WHERE (a.username=:u OR i.email=:u) AND enabled AND desk=:d AND google_sub IS NULL",
                    u=name,
                    d=desk,
                )
            ).first()
        valid = await asyncio.to_thread(
            matches,
            body.password.get_secret_value(),
            user.password_hash if user else None,
        )
    if (
        not valid
        or not user
        or (
            body.portal
            and (body.portal == "customer") != (user.access_role == "customer")
        )
    ):
        raise HTTPException(401, "Invalid credentials")
    return await issue(user.username, user, body.remember)


origin = os.getenv("PUBLIC_ORIGIN", "http://localhost:8080").rstrip("/")
secure = origin.startswith("https://")


async def issue(name, user, remember=False, status=200):
    ttl = 86400 if remember and user.access_role == "customer" else 900
    now = int(time.time())
    sid = secrets.token_hex(24)
    token = jwt.encode(
        {
            "sub": name,
            "iss": "resolveai",
            "aud": "operations",
            "iat": now,
            "exp": now + ttl,
            "jti": sid,
            "ver": user.version,
            "desk": desk,
        },
        key,
        algorithm="HS256",
    )
    await cache("setex", "session:" + sid, ttl, name)
    response = await describe(token, status)
    response.set_cookie(
        "resolve_session",
        token,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/api/auth",
        max_age=ttl if remember else None,
    )
    return response


async def identity(auth):
    try:
        if not auth.startswith("Bearer ") or len(auth) > 2048:
            raise ValueError()
        data = jwt.decode(
            auth[7:],
            key,
            algorithms=["HS256"],
            issuer="resolveai",
            audience="operations",
            options={"require": ["sub", "exp", "iat", "jti", "ver", "desk"]},
        )
        if data["desk"] != desk:
            raise ValueError()
    except (ValueError, jwt.InvalidTokenError):
        raise HTTPException(401, "Sign in again") from None
    sid = "session:" + data["jti"]
    if await cache("get", sid) != data["sub"].encode():
        raise HTTPException(401, "Sign in again")
    return data, sid


async def principal(auth):
    data, _ = await identity(auth)
    async with engine.connect() as c:
        user = (
            await run(
                c,
                "SELECT access_role,buyer FROM accounts WHERE username=:u AND desk=:d AND version=:v AND enabled",
                u=data["sub"],
                d=desk,
                v=data["ver"],
            )
        ).first()
    if not user:
        raise HTTPException(401, "Sign in again")
    return user.access_role, user.buyer or desk, data["sub"]


@router.post("/logout")
async def logout(authorization: str = Header("")):
    _, sid = await identity(authorization)
    await cache("delete", sid)
    response = JSONResponse({"signed_out": True})
    response.delete_cookie("resolve_session", path="/api/auth")
    return response


import httpx, smtplib, ssl
from urllib.parse import urlencode
from email.message import EmailMessage
from fastapi import Request, BackgroundTasks
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import IntegrityError
from .accounts import encode

google_id = os.getenv("GOOGLE_CLIENT_ID")
secret = os.getenv("GOOGLE_CLIENT_SECRET")
callback = origin + "/api/auth/google/callback"
smtp = os.getenv("SMTP_HOST")
mail = bool(smtp and os.getenv("SMTP_FROM"))


@router.get("/options")
async def options():
    return {"google": bool(google_id and secret), "mail": mail}


async def describe(token, status=200):
    auth = "Bearer " + token
    role, _, name = await principal(auth)
    data, _ = await identity(auth)
    async with engine.connect() as c:
        info = (
            await run(
                c,
                "SELECT display_name,verified FROM customer_identity WHERE username=:u",
                u=name,
            )
        ).first()
    return JSONResponse(
        dict(
            token=token,
            role=role,
            name=info.display_name if info else name,
            unverified=bool(info and not info.verified),
            expires_in=data["exp"] - int(time.time()),
        ),
        status_code=status,
        headers={"Cache-Control": "no-store"},
    )


@router.post("/restore")
async def restore(request: Request):
    if request.headers.get("x-resolve") != "1":
        raise HTTPException(403)
    return await describe(request.cookies.get("resolve_session", ""))


class Signup(BaseModel):
    model_config = {"extra": "forbid"}
    email: str = Field(
        max_length=254, pattern=r"^[a-zA-Z0-9_+.%'-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    )
    full_name: str = Field(min_length=1, max_length=100)
    password: SecretStr = Field(min_length=CUSTOMER_MIN, max_length=128)


async def create(email, label, hashed, sub=None):
    name = "c" + secrets.token_hex(16)
    try:
        async with engine.begin() as c:
            if not (
                await run(
                    c, "SELECT register_customer(:u,:d,:h)", u=name, d=desk, h=hashed
                )
            ).scalar():
                raise HTTPException(409)
            await run(
                c,
                "INSERT INTO customer_identity VALUES(:u,:e,:n,:s,:v)",
                u=name,
                e=email,
                n=label,
                s=sub,
                v=sub is not None,
            )
            return (
                await run(
                    c,
                    "SELECT username,access_role,version FROM accounts WHERE username=:u",
                    u=name,
                )
            ).first()
    except IntegrityError:
        raise HTTPException(409, "Email already registered. Sign in instead.") from None


async def budget(group):
    count = await cache(
        "eval",
        "local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],60) end; return n",
        1,
        group + desk,
    )
    if count > 20 or slot.locked():
        raise HTTPException(429, "Please retry shortly")


@router.post("/signup")
async def signup(body: Signup):
    await budget("signup:")
    if not body.full_name.strip():
        raise HTTPException(422, "Enter your name.")
    async with slot:
        hashed = await asyncio.to_thread(
            encode, body.password.get_secret_value(), "customer"
        )
    user = await create(body.email.lower(), body.full_name.strip(), hashed)
    return await issue(user.username, user, status=201)


def send(email, action, code):
    msg = EmailMessage()
    msg["From"] = os.environ["SMTP_FROM"]
    msg["To"] = email
    msg["Subject"] = "ResolveAI · " + action
    msg.set_content(
        f"Open this link within 15 minutes to {action} your account credentials.\n{origin}/#{action}={code}"
    )
    with smtplib.SMTP_SSL(
        smtp,
        int(os.getenv("SMTP_PORT", "465")),
        context=ssl.create_default_context(),
        timeout=10,
    ) as server:
        if os.getenv("SMTP_USER"):
            server.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        server.send_message(msg)


class Message(BaseModel):
    email: str = Field(default="", max_length=254)
    code: str = Field(default="", max_length=100)
    password: SecretStr | None = None


@router.post("/mail/{action}")
async def deliver(
    action: str, body: Message, tasks: BackgroundTasks, authorization: str = Header("")
):
    if not mail or action not in ("verify", "reset"):
        raise HTTPException(503, "Email delivery unavailable")
    await budget("mail:")
    name = (await principal(authorization))[2] if action == "verify" else ""
    async with engine.connect() as c:
        row = (
            await run(
                c,
                "SELECT username,email,version FROM accounts JOIN customer_identity USING(username) WHERE enabled AND desk=:d AND google_sub IS NULL AND (username=:n OR email=:e)",
                d=desk,
                n=name,
                e=body.email.lower() if not name else "",
            )
        ).first()
    if row:
        code = secrets.token_urlsafe(32)
        await cache(
            "setex", action + ":" + code, 900, row.username + ":" + str(row.version)
        )
        tasks.add_task(send, row.email, action, code)
    return {"ok": True}


@router.post("/finish/{action}")
async def finish(action: str, body: Message):
    if action not in ("verify", "reset"):
        raise HTTPException(404)
    pw = body.password.get_secret_value() if body.password else ""
    if action == "reset" and not 8 <= len(pw) <= 128:
        raise HTTPException(422, "Use 8–128 characters")
    value = await cache("getdel", action + ":" + body.code)
    if not value:
        raise HTTPException(400, "Invalid or expired link")
    name, v = value.decode().split(":")
    async with engine.begin() as c:
        if action == "verify":
            await run(
                c,
                "UPDATE customer_identity SET verified=true WHERE username=:u",
                u=name,
            )
        else:
            async with slot:
                hashed = await asyncio.to_thread(encode, pw, "customer")
            await run(
                c, "SELECT customer_password(:u,:h,:v)", u=name, h=hashed, v=int(v)
            )
    return {"ok": True}


@router.get("/google")
async def google():
    if not google_id or not secret:
        raise HTTPException(503)
    state = secrets.token_urlsafe(32)
    await cache("setex", "oauth:" + state, 300, "1")
    r = RedirectResponse(
        "https://accounts.google.com/o/oauth2/v2/auth?"
        + urlencode(
            dict(
                client_id=google_id,
                redirect_uri=callback,
                scope="openid email profile",
                response_type="code",
                state=state,
            )
        )
    )
    r.set_cookie(
        "resolve_state",
        state,
        max_age=300,
        secure=secure,
        httponly=True,
        samesite="lax",
        path="/api/auth/google",
    )
    return r


@router.get("/google/callback")
async def complete(request: Request, state: str = "", code: str = ""):
    failed = RedirectResponse("/#google-error")
    if (
        not secret
        or not code
        or not state
        or state != request.cookies.get("resolve_state")
        or not await cache("getdel", "oauth:" + state)
    ):
        return failed
    try:
        async with httpx.AsyncClient(timeout=8) as c:
            response = await c.post(
                "https://oauth2.googleapis.com/token",
                data=dict(
                    client_id=google_id,
                    client_secret=secret,
                    redirect_uri=callback,
                    grant_type="authorization_code",
                    code=code,
                ),
            )
            access = response.raise_for_status().json()["access_token"]
            profile = await c.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": "Bearer " + access},
            )
            info = profile.raise_for_status().json()
        if info.get("email_verified") is not True or not info.get("sub"):
            return failed
        async with engine.connect() as c:
            user = (
                await run(
                    c,
                    "SELECT username,version,access_role FROM accounts JOIN customer_identity USING(username) WHERE enabled AND desk=:d AND google_sub=:s AND access_role='customer'",
                    d=desk,
                    s=info["sub"],
                )
            ).first()
        if not user:
            user = await create(
                info["email"].lower(),
                info.get("name") or info["email"],
                "",
                info["sub"],
            )
        session = await issue(user.username, user)
        result = RedirectResponse("/")
        result.headers["set-cookie"] = session.headers["set-cookie"]
        return result
    except (KeyError, httpx.HTTPError, ValueError, HTTPException):
        return failed
