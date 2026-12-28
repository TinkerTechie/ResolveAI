import asyncio, uuid, json
from unittest.mock import patch
from httpx import AsyncClient, ASGITransport
from app import main
from app.graph import process
from app.db import engine, run
from app.seed import seed


def token():
    return uuid.uuid4().hex


async def suite():
    main.owner = "test-" + token()
    uid = main.owner
    order = token().upper()
    async with engine.begin() as c:
        await seed(c)
        await run(
            c,
            "INSERT INTO orders VALUES(:i,:u,1999.99,'UPI',5,current_date,'damaged',false)",
            i=order,
            u=uid,
        )
        await run(
            c,
            """INSERT INTO trusted_records VALUES('medical',:o,'MED','{"bill_inr":"1200"}')""",
            o=uid,
        )
    async with AsyncClient(
        transport=ASGITransport(app=main.api), base_url="http://test"
    ) as client:

        def headers(key="", admin=False):
            return {
                "Authorization": "Bearer " + (main.admin if admin else main.customer),
                "Idempotency-Key": key or token(),
            }

        async def send(p, key=""):
            return await client.post(
                "/api/tickets", data={"payload": json.dumps(p)}, headers=headers(key)
            )

        async def status(tid, admin=True):
            return (
                await client.get("/api/tickets/" + tid, headers=headers(admin=admin))
            ).json()

        p = dict(
            domain="commerce",
            order_id=order,
            method="UPI",
            issue="damaged",
            message="samaan toota hai",
            action="refund",
        )
        k = token()
        with patch.object(main.dispatch, "delay"):
            a, b = await asyncio.gather(send(p, k), send(p, k))
            assert a.status_code == 202 and a.json() == b.json(), a.text
            assert (await send(dict(p, message="changed"), k)).status_code == 409
            assert (await send(dict(p, amount=50000))).status_code == 422
            t = a.json()["id"]
            t2 = (await send(p)).json()["id"]
            t3 = (await send(dict(p, action="replacement"))).json()["id"]
            await asyncio.gather(process(t), process(t), process(t2), process(t3))
            states = [await status(i) for i in (t, t2, t3)]
            assert sorted(s["state"] for s in states) == [
                "closed",
                "review",
                "review",
            ], states
            assert "packet" not in await status(t, False)
            assert (
                await client.get("/api/review", headers=headers())
            ).status_code == 403
            pending = next(s for s in states if s["state"] == "review")
            res = await client.post(
                "/api/tickets/" + pending["id"] + "/decision",
                json={"approve": True, "note": "confirmed"},
                headers=headers(admin=True),
            )
            assert res.json()["state"] == "blocked"
            audit = dict(domain="medical", reference="MED", facts={"bill_inr": "1450"})
            m = (await send(audit)).json()["id"]
            await process(m)
            item = await status(m)
            assert item["packet"]["claims"][0]["verification_status"] == "contradicted"
            url = "/api/tickets/" + m + "/decision"
            data = {"approve": True, "note": "confirmed"}
            assert (
                await client.post(url, json=data, headers=headers())
            ).status_code == 403
            h = headers(admin=True)
            for _ in range(2):
                assert (await client.post(url, json=data, headers=h)).json()[
                    "state"
                ] == "closed"
            assert (
                await client.post(url, json=data, headers=headers(admin=True))
            ).status_code == 409
            # Separate customer ensures the refund path is exercised even if a replacement won.
            main.owner = "test-" + token()
            p["order_id"] = token().upper()
            async with engine.begin() as c:
                await run(
                    c,
                    "INSERT INTO orders VALUES(:i,:u,2000.00,'UPI',0,current_date,'damaged',false)",
                    i=p["order_id"],
                    u=main.owner,
                )
            r = (await send(p)).json()["id"]
            await process(r)
            assert (await status(r))["state"] == "closed"
    async with engine.begin() as c:
        assert (
            await run(
                c, "SELECT count(*) FROM ticket_actions WHERE order_id=:o", o=order
            )
        ).scalar() == 1
        assert (
            await run(c, "SELECT count(*) FROM ticket_actions WHERE id=:m", m=m)
        ).scalar() == 0
        journal = (
            await run(
                c,
                "SELECT count(*) n,sum(signed_amount) total,max(signed_amount) amt FROM transactions WHERE action_id=:r",
                r=r,
            )
        ).one()
        assert journal.n == 2 and journal.total == 0 and journal.amt == 2000
    from sqlalchemy.exc import DBAPIError

    for sql in [
        "UPDATE audit_logs SET actor='tamper' WHERE false",
        "DELETE FROM transactions WHERE false",
    ]:
        try:
            async with engine.begin() as c:
                await run(c, sql)
        except DBAPIError as e:
            assert "append only" in str(e)
        else:
            raise AssertionError("mutable records")
    print(
        "PASS API auth, key conflict/retry, parallel claims, audit interrupt, resume replay, cap boundary, balance and immutability"
    )


if __name__ == "__main__":
    asyncio.run(suite())
