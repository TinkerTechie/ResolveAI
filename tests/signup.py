"""Run on a disposable database after migration 005j."""

import asyncio
import uuid

from httpx import ASGITransport, AsyncClient

from app.main import api


async def check():
    body = {
        "full_name": "Aparna Singh",
        "email": uuid.uuid4().hex + "@example.com",
        "password": uuid.uuid4().hex[:8],
    }
    async with AsyncClient(
        transport=ASGITransport(app=api), base_url="http://test"
    ) as c:
        url = "/api/auth/signup"
        for extra in [
            {"role": "admin"},
            {"buyer": "buyer-01"},
            {"password": "1234567"},
        ]:
            assert (await c.post(url, json=body | extra)).status_code == 422
        created = await c.post(url, json=body)
        assert created.status_code == 201 and created.json()["token"]
        assert (
            await c.post("/api/auth/restore", headers={"x-resolve": "1"})
        ).status_code == 200
        assert (await c.post(url, json=body)).status_code == 409
        user = (
            await c.post(
                "/api/auth/login",
                json={"username": body["email"], "password": body["password"]},
            )
        ).json()
        assert user["role"] == "customer"
        c.headers["Authorization"] = "Bearer " + user["token"]
        assert (await c.get("/api/my-orders")).json() == []
        assert (await c.get("/api/review")).status_code == 403
    print("PASS signup, input constraints, duplicate protection and customer isolation")


asyncio.run(check())


async def providers():
    from unittest.mock import patch
    from app import sessions
    import httpx
    import secrets

    email = uuid.uuid4().hex + "@example.com"
    payload = dict(
        full_name="Example Customer", email=email, password=secrets.token_hex(10)
    )
    async with AsyncClient(
        transport=ASGITransport(app=api), base_url="http://test"
    ) as c:
        with (
            patch.object(sessions, "mail", True),
            patch.object(sessions, "send") as send,
        ):
            user = (await c.post("/api/auth/signup", json=payload)).json()
            headers = {"Authorization": "Bearer " + user["token"]}
            for action in ["verify", "reset"]:
                assert (
                    await c.post(
                        "/api/auth/mail/" + action,
                        headers=headers,
                        json={"email": email},
                    )
                ).is_success
                code = send.call_args.args[2]
                data = dict(code=code, password=secrets.token_hex(10))
                path = "/api/auth/finish/" + action
                assert (await c.post(path, json=data)).is_success
                assert (await c.post(path, json=data)).status_code == 400
            assert (await c.get("/api/my-orders", headers=headers)).status_code == 401
        with (
            patch.object(sessions, "google_id", "test"),
            patch.object(sessions, "secret", "test"),
        ):
            await c.get("/api/auth/google")
            state = c.cookies["resolve_state"]

            async def provider(request):
                if request.method == "POST":
                    return httpx.Response(200, json={"access_token": "fake"})
                return httpx.Response(
                    200,
                    json=dict(
                        email_verified=True,
                        sub=uuid.uuid4().hex,
                        email="google" + email,
                    ),
                )

            with patch.object(
                sessions.httpx,
                "AsyncClient",
                lambda **kw: AsyncClient(transport=httpx.MockTransport(provider)),
            ):
                path = "/api/auth/google/callback?state=" + state + "&code=test"
                assert (await c.get(path)).headers["location"] == "/"
                assert (await c.get(path)).headers["location"] == "/#google-error"
    print("PASS mocked Google, replay, email verification and password reset")


asyncio.run(providers())
