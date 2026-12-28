"""Bounded read-only queue probe, restricted to the internal Compose API."""

import asyncio
import math
import os
import secrets
import time
from collections import Counter

import psycopg
from httpx import AsyncClient, HTTPError

from app.accounts import encode


async def check(name, password):
    timings = []
    statuses = Counter()
    async with AsyncClient(
        base_url="http://api:8000",
        timeout=5,
        trust_env=False,
    ) as c:
        r = await c.post(
            "/api/auth/login", json={"username": name, "password": password}
        )
        r.raise_for_status()
        c.headers["Authorization"] = "Bearer " + r.json()["token"]

        async def reader():
            for _ in range(20):
                start = time.monotonic()
                try:
                    result = await c.get("/api/review")
                    statuses[str(result.status_code)] += 1
                except HTTPError:
                    statuses["transport_error"] += 1
                timings.append(1000 * (time.monotonic() - start))

        await asyncio.gather(*(reader() for _ in range(5)))
    print(
        dict(statuses),
        "p95_ms",
        round(sorted(timings)[math.ceil(0.95 * len(timings)) - 1], 2),
    )
    if statuses["200"] != 100:
        raise SystemExit(1)


name = "probe" + secrets.token_hex(12)
password = secrets.token_hex(32)
with psycopg.connect(
    os.environ["DATABASE_URL"].replace("+asyncpg", ""), autocommit=True
) as db:
    db.execute(
        "INSERT INTO accounts(username,desk,access_role,password_hash) VALUES(%s,%s,'agent',%s)",
        (name, os.environ["CUSTOMER_ID"], encode(password)),
    )
    try:
        asyncio.run(check(name, password))
    finally:
        db.execute("DELETE FROM accounts WHERE username=%s", (name,))
