"""Run on a disposable database after migration 005j."""

import asyncio
import uuid

from httpx import ASGITransport, AsyncClient

from app.main import api


async def check():
    body = {"username": "buyer" + uuid.uuid4().hex, "password": uuid.uuid4().hex[:8]}
    async with AsyncClient(
        transport=ASGITransport(app=api), base_url="http://test"
    ) as c:
        url = "/api/auth/signup"
        for extra in [{"role": "admin"}, {"buyer": "buyer-01"}, {"password": "1234567"}]:
            assert (await c.post(url, json=body | extra)).status_code == 422
        assert (await c.post(url, json=body)).status_code == 201
        assert (await c.post(url, json=body)).status_code == 409
        user = (await c.post("/api/auth/login", json=body)).json()
        assert user["role"] == "customer"
        c.headers["Authorization"] = "Bearer " + user["token"]
        assert (await c.get("/api/my-orders")).json() == []
        assert (await c.get("/api/review")).status_code == 403
    print("PASS signup, input constraints, duplicate protection and customer isolation")


asyncio.run(check())
