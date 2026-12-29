import asyncio, uuid, hashlib
from httpx import AsyncClient, ASGITransport
from app import main
from app.graph import process
from app.db import engine, run


async def check():
    main.owner  # use a disposable database
    suffix = uuid.uuid4().hex[:10].upper()
    order = "OPS-" + suffix
    async with engine.begin() as c:
        await run(
            c,
            "INSERT INTO orders VALUES(:i,:o,100,'UPI',2,current_date,'damaged',false)",
            i=order,
            o=main.owner,
        )
    raw = (
        "claim_id,order_id,complaint,issue,action,method\n"
        + suffix
        + ","
        + order
        + ",टूटा,damaged,refund,UPI\n"
    ).encode()
    async with AsyncClient(
        transport=ASGITransport(app=main.api), base_url="http://test"
    ) as c:
        headers = {"Authorization": "Bearer " + main.admin}

        async def send(data, preview=False, customer=False):
            return await c.post(
                "/api/operations/import",
                params={"preview": preview},
                headers={
                    "Authorization": "Bearer "
                    + (main.customer if customer else main.admin),
                    "Idempotency-Key": hashlib.sha256(data).hexdigest(),
                },
                files={"file": ("test.csv", data)},
            )

        assert (await send(raw, customer=True)).status_code == 403
        assert (await send(raw + raw.splitlines(True)[1])).status_code == 422
        assert (await send(raw.replace(order.encode(), b"INVALID"))).status_code == 422
        assert (await send(raw, True)).json()["new"] == 1
        a, b = await asyncio.gather(send(raw), send(raw))
        assert a.json()["new"] + b.json()["new"] == 1
        assert (await send(raw.replace(b"refund", b"replacement"))).status_code == 409

        async def summary():
            return (
                await c.get(
                    "/api/operations",
                    params={"batch": a.json()["batch"]},
                    headers=headers,
                )
            ).json()

        result = await summary()
        assert result["counts"]["queued"] == 1
        assert (
            result["issues"][0]["recent"] == 1 and result["issues"][0]["previous"] == 0
        )
        await process(result["tickets"][0]["id"])
        result = await summary()
        assert result["counts"]["queued"] == 0
        print("PASS bulk API", result["counts"])


if __name__ == "__main__":
    asyncio.run(check())
