"""Disposable Compose only. Measure real HTTP intake and verify the final ledger."""

import asyncio, argparse, json, secrets, time, math
from collections import Counter
import httpx
from app.db import engine, run
from app.accounts import encode


async def main(n, clients, timeout):
    prefix = "RUN" + secrets.token_hex(6).upper()
    password = secrets.token_hex(24)
    name = prefix.lower()
    hashed = encode(password)
    async with engine.begin() as c:
        import os

        await run(
            c,
            "INSERT INTO customers(id,desk,city,risk_score,synthetic) VALUES(:p,:d,'Test',1,true)",
            p=prefix,
            d=os.environ["CUSTOMER_ID"],
        )
        await run(
            c,
            "INSERT INTO accounts(username,desk,buyer,access_role,password_hash) VALUES(:u,:d,:p,'customer',:h)",
            u=name,
            d=os.environ["CUSTOMER_ID"],
            p=prefix,
            h=hashed,
        )
        await run(
            c,
            """INSERT INTO orders(id,owner_id,amount,method,risk_score,delivered,confirmed_issue)
            SELECT :p || '-' || i,:p,499.50,'UPI',1,current_date,'damaged' FROM generate_series(1,cast(:n as integer)) i""",
            p=prefix,
            n=n,
        )
    print("Run", prefix, flush=True)
    try:
        stats = Counter()
        times = []
        async with httpx.AsyncClient(
            base_url="http://api:8000", timeout=60, trust_env=False
        ) as client:
            login = await client.post(
                "/api/auth/login", json={"username": name, "password": password}
            )
            client.headers["Authorization"] = (
                "Bearer " + login.raise_for_status().json()["token"]
            )

            async def submit(i, key):
                body = dict(
                    order_id=f"{prefix}-{i}",
                    domain="commerce",
                    issue="damaged",
                    method="UPI",
                    action="refund",
                    message="damaged",
                )
                start = time.monotonic()
                try:
                    r = await client.post(
                        "/api/tickets",
                        files={"payload": (None, json.dumps(body))},
                        headers={"Idempotency-Key": prefix + str(key)},
                    )
                    stats[str(r.status_code)] += 1
                    if r.status_code == 202:
                        return r.json()["id"]
                except httpx.HTTPError:
                    stats["transport"] += 1
                finally:
                    times.append(1000 * (time.monotonic() - start))

            start = time.monotonic()
            # Duplicate submissions race on a single key and a single order.
            ids = await asyncio.gather(*(submit(1, 1) for _ in range(clients)))
            if len(set(ids)) != 1 or not ids[0]:
                raise RuntimeError(dict(stats))
            # A second claim with a different key must never settle again.
            await submit(1, "race")
            for _ in range(120):
                async with engine.connect() as c:
                    if (
                        await run(
                            c,
                            "SELECT resolved FROM orders WHERE id=:i",
                            i=prefix + "-1",
                        )
                    ).scalar():
                        break
                await asyncio.sleep(1)
            else:
                raise RuntimeError("Worker did not settle first order")
            work = iter(range(2, n + 1))

            async def loop():
                for i in work:
                    await submit(i, i)

            await asyncio.gather(*(loop() for _ in range(clients)))
        times.sort()
        print(
            json.dumps(
                dict(
                    responses=stats,
                    requests_per_second=len(times) / (time.monotonic() - start),
                    error_rate=1 - stats["202"] / len(times),
                    **{
                        f"p{p}_ms": times[math.ceil(len(times) * p / 100) - 1]
                        for p in (50, 95, 99)
                    },
                )
            ),
            flush=True,
        )
        deadline = time.monotonic() + timeout
        while True:
            async with engine.connect() as c:
                states = dict(
                    (
                        await run(
                            c,
                            "SELECT state,count(*) FROM tickets WHERE owner_id=:p GROUP BY state",
                            p=prefix,
                        )
                    ).all()
                )
            if not states.get("queued") or time.monotonic() > deadline:
                break
            await asyncio.sleep(5)
        async with engine.connect() as c:
            actions = (
                await run(
                    c,
                    """SELECT a.order_id,a.kind,a.amount,count(t.account),sum(t.signed_amount),max(t.signed_amount)
                FROM ticket_actions a JOIN orders o ON o.id=a.order_id LEFT JOIN transactions t ON t.action_id=a.id
                WHERE o.owner_id=:p GROUP BY a.id""",
                    p=prefix,
                )
            ).all()
        print(states, "actions", len(actions), "elapsed_s", time.monotonic() - start)
        assert (
            stats["202"] == len(times)
            and sum(states.values()) == n + 1
            and states == {"closed": 1, "review": n}
        )
        assert len(actions) == 1 and tuple(actions[0]) == (
            prefix + "-1",
            "refund",
            499.5,
            2,
            0,
            499.5,
        )
    finally:
        async with engine.begin() as c:
            await run(c, "UPDATE accounts SET enabled=false WHERE username=:u", u=name)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--disposable", action="store_true", required=True)
    p.add_argument("--count", type=int, default=10000)
    p.add_argument("--clients", type=int, default=100)
    p.add_argument("--timeout", type=int, default=7200)
    a = p.parse_args()
    if not (2 <= a.count <= 10000 and 1 <= a.clients <= 100):
        p.error("Allowed counts 2–10000 and clients 1–100")
    asyncio.run(main(a.count, a.clients, a.timeout))
