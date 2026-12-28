"""Run on a disposable migrated database."""

import asyncio
import uuid
from fastapi import FastAPI, Depends
from httpx import ASGITransport, AsyncClient
from typing import Annotated
from app import portal
from app.db import engine, run


async def check():
    api = FastAPI()
    u = "c" + uuid.uuid4().hex
    desk = "desk" + u
    actor = ("manager", desk, "staff")

    async def auth():
        return actor

    portal.register(api, Annotated[tuple, Depends(auth)])
    email = u + "@example.com"
    async with engine.begin() as c:
        await run(c, "SELECT register_customer(:u,:d,'')", u=u, d=desk)
        await run(
            c,
            "INSERT INTO customer_identity VALUES(:u,:e,'Test',NULL,true)",
            u=u,
            e=email,
        )
        b = (await run(c, "SELECT buyer FROM accounts WHERE username=:u", u=u)).scalar()
    async with AsyncClient(
        transport=ASGITransport(app=api), base_url="http://test"
    ) as client:
        raw = (
            ",".join(portal.columns)
            + "\n"
            + u.upper()
            + ","
            + email
            + ",Phone,499.50,UPI,2025-01-01\n"
        )

        async def upload(data=raw, preview=False):
            return await client.post(
                "/api/merchant/orders",
                params=dict(preview=preview),
                files={"file": ("orders.csv", data)},
            )

        assert (await upload(preview=True)).json()["new"] == 1
        assert (
            await upload(
                raw + "ZZ" + u.upper() + ",unknown@example.com,Test,9,COD,2025-01-01\n"
            )
        ).status_code == 422
        assert (await upload()).json()["new"] == 1
        assert (await upload()).json()["existing"] == 1
        assert (await upload(raw.replace("499", "399"))).status_code == 409
        actor = ("customer", b, u)
        assert (await upload()).status_code == 403
        home = (await client.get("/api/customer/home")).json()
        assert home["orders"][0]["product"] == "Phone"
        assert (
            await client.post("/api/customer/profile", json={"name": "Changed"})
        ).status_code == 200
        actor = ("customer", "other" + u, "other" + u)
        assert (await client.get("/api/customer/home")).json()["orders"] == []
    print(
        "PASS merchant preview, rollback, import, replay, conflicts, profile and isolation"
    )


asyncio.run(check())
