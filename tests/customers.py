"""Disposable PostgreSQL only. No background worker required."""

import asyncio, hashlib, secrets, io, csv, json
from unittest.mock import patch
from httpx import AsyncClient, ASGITransport
from app import main
from app.db import engine, run
from app.customers import generate, seed
from app.graph import process


async def check():
    batch = secrets.token_hex(5).upper()
    buyers, orders, claims = generate()
    assert (len(buyers), len(orders), len(claims)) == (500, 2000, 1000)
    tokens = [secrets.token_hex(32) for _ in range(3)]
    async with engine.begin() as c:
        await seed(c, main.owner)
        await seed(c, main.owner)
        for i, key in enumerate(tokens):
            buyer = f"{batch}-{i}"
            await run(
                c,
                "INSERT INTO customers VALUES(:i,:d,'Pune',:risk,:h,false)",
                i=buyer,
                d=main.owner,
                risk=90 if i == 2 else 2,
                h=hashlib.sha256(key.encode()).hexdigest(),
            )
            for j in range(2):
                await run(
                    c,
                    "INSERT INTO orders VALUES(:i,:o,700,'UPI',2,current_date,'damaged',false)",
                    i=f"{buyer}-{j}",
                    o=buyer,
                )

    def auth(k):
        return {"Authorization": "Bearer " + k}

    staff = auth(main.admin)
    async with AsyncClient(
        transport=ASGITransport(app=main.api), base_url="http://test"
    ) as client:

        async def submit(i, j, token):
            payload = dict(
                domain="commerce",
                method="UPI",
                message="टूटा",
                issue="damaged",
                action="refund",
                order_id=f"{batch}-{i}-{j}",
            )
            return await client.post(
                "/api/tickets",
                headers=auth(token) | {"Idempotency-Key": batch + "-key-" + str(j)},
                data={"payload": json.dumps(payload)},
            )

        with patch.object(main.dispatch, "delay"):
            assert (await submit(0, 0, tokens[1])).status_code == 404
            ids = []
            for i in range(3):
                res = await submit(i, 0, tokens[i])
                assert res.status_code == 202, res.text
                ids.append(res.json()["id"])
            await asyncio.gather(*(process(t) for t in ids))
            repeat = (await submit(0, 1, tokens[0])).json()["id"]
            await process(repeat)
        states = [
            (await client.get("/api/tickets/" + tid, headers=staff)).json()["state"]
            for tid in ids + [repeat]
        ]
        assert states == ["closed", "closed", "review", "review"], states
        assert (
            await client.get("/api/tickets/" + ids[0], headers=auth(tokens[1]))
        ).status_code == 404
        assert (
            await client.get("/api/tickets/" + ids[0], headers=auth(tokens[0]))
        ).status_code == 200
        assert (
            await client.get("/api/operations", headers=auth(tokens[0]))
        ).status_code == 403
        dashboard = (
            await client.get("/api/operations?buyer=" + batch + "-0", headers=staff)
        ).json()
        assert (
            dashboard["counts"]["refunded"] == "700.00"
            and dashboard["counts"]["total"] == 2
        )
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["claim_id", "order_id", "complaint", "issue", "action"])
        w.writerows(claims)
        data = buf.getvalue().encode()
        key = hashlib.sha256(data).hexdigest()
        for preview in ["true", "false", "false"]:
            res = await client.post(
                "/api/operations/import?preview=" + preview,
                files={"file": ("cases.csv", data)},
                headers=staff | {"Idempotency-Key": key},
            )
            assert res.status_code == 200, res.text
        assert res.json()["existing"] == 1000
        async with engine.begin() as c:
            v = (
                await run(
                    c,
                    """SELECT count(*) n,count(distinct t.owner_id) buyers FROM tickets t JOIN orders o ON o.id=t.order_id
            WHERE t.payload->>'batch'=:b AND t.owner_id=o.owner_id AND t.payload->>'method'=o.method""",
                    b=key,
                )
            ).one()
            assert (v.n, v.buyers) == (1000, 500)
    print(
        "PASS isolated authentication, history, repeat and profile risk, 1000-row replay and buyer/payment mapping"
    )


if __name__ == "__main__":
    asyncio.run(check())
