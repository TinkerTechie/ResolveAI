"""Disposable DB. Exercise the same named-login path as the public API."""

import asyncio
import os
import uuid

from httpx import ASGITransport, AsyncClient

from app import main
from app.accounts import encode
from app.db import engine, run


async def check():
    os.environ.pop("TEST_FIXTURE_AUTH", None)
    suffix = uuid.uuid4().hex[:12]
    password = uuid.uuid4().hex
    tid = uuid.uuid4()
    hashed = encode(password)
    async with engine.begin() as c:
        for role in ["customer", "agent", "manager", "admin"]:
            await run(
                c,
                "INSERT INTO accounts(username,desk,buyer,access_role,password_hash) VALUES(:u,:d,:b,:r,:h)",
                u=role + suffix,
                d=main.owner,
                b=main.owner if role == "customer" else None,
                r=role,
                h=hashed,
            )
        await run(
            c,
            """INSERT INTO tickets(id,owner_id,request_key,fingerprint,domain,payload,state)
        VALUES(:i,:o,:k,'test','civic','{}','review')""",
            i=tid,
            o=main.owner,
            k=suffix,
        )
    async with AsyncClient(
        transport=ASGITransport(app=main.api), base_url="http://test"
    ) as client:

        async def login(name, pw=password):
            return await client.post(
                "/api/auth/login", json={"username": name + suffix, "password": pw}
            )

        assert (
            await client.get(
                "/api/review", headers={"Authorization": "Bearer " + main.admin}
            )
        ).status_code == 401
        assert (await login("admin", "wrong")).status_code == 401
        for role in ["customer", "agent", "manager", "admin"]:
            r = await login(role)
            assert r.status_code == 200, r.text
            token = r.json()["token"]
            headers = {"Authorization": "Bearer " + token}
            assert (await client.get("/api/review", headers=headers)).status_code == (
                403 if role == "customer" else 200
            )
            assert (await client.get("/metrics", headers=headers)).status_code == (
                200 if role == "admin" else 403
            )
            if role != "admin":
                res = await client.post(
                    f"/api/tickets/{tid}/decision",
                    json={"approve": False, "note": "conflict"},
                    headers=headers | {"Idempotency-Key": suffix},
                )
                assert res.status_code == (200 if role == "manager" else 403), res.text
            if role == "agent":
                async with engine.begin() as c:
                    await run(
                        c,
                        "UPDATE accounts SET enabled=false WHERE username=:u",
                        u=role + suffix,
                    )
            else:
                assert (
                    await client.post("/api/auth/logout", headers=headers)
                ).status_code == 200
            assert (await client.get("/api/review", headers=headers)).status_code == 401
        async with engine.begin() as c:
            assert (
                await run(c, "SELECT reviewer FROM decisions WHERE ticket_id=:i", i=tid)
            ).scalar() == "manager" + suffix
        for _ in range(6):
            assert (await login("unknown")).status_code == 401
        assert (await login("unknown")).status_code == 429
    print(
        "PASS named login, roles, reviewer attribution, logout, disable and login throttling"
    )


asyncio.run(check())
