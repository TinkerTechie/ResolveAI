"""Use only against an isolated stack with running worker."""

import asyncio, uuid, os, json, io
from PIL import Image
from httpx import AsyncClient, ASGITransport
from app import main
from app.db import run, engine


async def main_test():
    order = uuid.uuid4().hex.upper()
    async with engine.begin() as c:
        await run(
            c,
            "INSERT INTO orders VALUES(:i,:u,400,'COD',5,current_date,'damaged',false)",
            i=order,
            u=main.owner,
        )
    async with AsyncClient(
        transport=ASGITransport(app=main.api), base_url="http://local"
    ) as client:
        p = dict(
            domain="commerce",
            order_id=order,
            method="COD",
            issue="damaged",
            message="टूटा",
            action="replacement",
        )

        def headers(token):
            return {
                "Authorization": "Bearer " + token,
                "Idempotency-Key": uuid.uuid4().hex,
            }

        b = io.BytesIO()
        Image.new("RGB", (300, 300), "gray").save(b, "PNG")
        for media in [False, True] if os.getenv("S3_ENDPOINT") else [False]:
            res = await client.post(
                "/api/tickets",
                headers=headers(main.customer),
                data={"payload": json.dumps(p)},
                files={"file": ("image.png", b.getvalue(), "image/png")}
                if media
                else None,
            )
            assert res.status_code == 202, res.text
            url = "/api/tickets/" + res.json()["id"]
            for _ in range(90):
                r = (await client.get(url, headers=headers(main.admin))).json()
                if r["state"] != "queued":
                    break
                await asyncio.sleep(1)
            print("Live worker", r["state"], flush=True)
            if media:
                assert r["state"] == "review" and r["packet"]["media"]["blurry"], r
                assert (
                    await client.get(url + "/attachment", headers=headers(main.admin))
                ).content == b.getvalue()
            else:
                assert r["state"] == "closed", r


if __name__ == "__main__":
    asyncio.run(main_test())
