import json, asyncio, sys, os
from pathlib import Path
from .db import engine, run
from .rag import encode, encoder


async def seed(c, fixtures=False):
    for k, v in json.loads(Path("app/policies.json").read_text()).items():
        await run(
            c,
            "INSERT INTO policy_chunks(id,domain,body,embedding,encoder) VALUES(:i,:d,:b,cast(:v as vector),:enc) ON CONFLICT DO NOTHING",
            i=k,
            d=k.split("-")[0],
            b=v,
            v=json.dumps(await encode(v)),
            enc=encoder(),
        )
    if fixtures:
        owner = os.environ["CUSTOMER_ID"]
        for i, a, m, r, days, issue in json.loads(
            Path("app/fixtures.json").read_text()
        ):
            from decimal import Decimal

            await run(
                c,
                "INSERT INTO orders VALUES(:i,:o,:a,:m,:r,current_date-cast(:days as int),:s,false) ON CONFLICT DO NOTHING",
                i=i,
                o=owner,
                a=Decimal(a),
                m=m,
                r=r,
                days=days,
                s=issue,
            )
        for d, ref, facts in [
            ("medical", "MED-01", {"bill_inr": "1200"}),
            ("engineering", "ENG-01", {"depth_mm": "80"}),
            ("civic", "CIV-01", {"complete": "no"}),
        ]:
            await run(
                c,
                "INSERT INTO trusted_records VALUES(:d,:o,:r,cast(:f as jsonb)) ON CONFLICT DO NOTHING",
                d=d,
                o=owner,
                r=ref,
                f=json.dumps(facts),
            )


async def main():
    async with engine.begin() as c:
        await seed(c, "--fixtures" in sys.argv)


if __name__ == "__main__":
    asyncio.run(main())
