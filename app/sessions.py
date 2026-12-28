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


class Login(BaseModel):
    username: str = Field(pattern=r"^[a-z][a-z0-9_.-]{2,47}$")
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
    name = body.username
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
                    "SELECT password_hash,version,access_role FROM accounts WHERE username=:u AND enabled AND desk=:d",
                    u=name,
                    d=desk,
                )
            ).first()
        valid = await asyncio.to_thread(
            matches,
            body.password.get_secret_value(),
            user.password_hash if user else None,
        )
    if not valid or not user:
        raise HTTPException(401, "Invalid credentials")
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
    return JSONResponse(
        {"token": token, "role": user.access_role, "expires_in": ttl},
        headers={"Cache-Control": "no-store"},
    )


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
    return {"signed_out": True}


class Signup(Login):
    model_config = {"extra": "forbid"}
    password: SecretStr = Field(min_length=CUSTOMER_MIN, max_length=128)


@router.post("/signup", status_code=201)
async def signup(body: Signup):
    from .accounts import encode

    if body.username == "ops":
        raise HTTPException(409, "Username unavailable")
    count = await cache(
        "eval",
        "local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],60) end; return n",
        1,
        "signup:" + desk,
    )
    if count > 20 or slot.locked():
        raise HTTPException(429, "Please retry shortly")
    async with slot:
        hashed = await asyncio.to_thread(encode, body.password.get_secret_value(), "customer")
    async with engine.begin() as c:
        created = await run(
            c, "SELECT register_customer(:u,:d,:h)", u=body.username, d=desk, h=hashed
        )
        if not created.scalar():
            raise HTTPException(409, "Username unavailable")
    return {"created": True}
