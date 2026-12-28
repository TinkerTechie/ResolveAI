"""Disposable database only. Hold the initial lease to exclude live workers."""

import asyncio
import os
import uuid
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from app import jobs, main
from app.db import engine, run


async def check():
    tid = str(uuid.uuid4())
    async with engine.begin() as c:
        await run(
            c,
            """INSERT INTO tickets(id,owner_id,request_key,fingerprint,domain,payload,created_at)
        VALUES(:i,'test',:k,'test','civic','{}',now()+interval '1 hour')""",
            i=tid,
            k=tid,
        )
    with patch.object(
        jobs, "process", side_effect=RuntimeError("simulated failure")
    ) as work:
        for n in range(4):
            results = await asyncio.gather(
                *(jobs.deliver(tid) for _ in range(5)), return_exceptions=True
            )
            assert sum(isinstance(x, RuntimeError) for x in results) == 1
            assert work.await_count == n + 1
            assert not await jobs.reserve(tid)
            async with engine.begin() as c:
                await run(c, "UPDATE tickets SET retry_at=now() WHERE id=:i", i=tid)
        await asyncio.gather(jobs.deliver(tid), jobs.deliver(tid))
        assert work.await_count == 4
    async with engine.connect() as c:
        assert (
            await run(c, "SELECT state,attempts FROM tickets WHERE id=:i", i=tid)
        ).one() == ("blocked", 4)
        assert (
            await run(
                c,
                "SELECT count(*) FROM audit_logs WHERE ticket_id=:i AND event='retry_exhausted'",
                i=tid,
            )
        ).scalar() == 1
        assert not (
            await run(c, "SELECT 1 FROM ticket_actions WHERE id=:i", i=tid)
        ).first()
    async with AsyncClient(
        transport=ASGITransport(app=main.api), base_url="http://test"
    ) as client:
        assert (await client.get("/ready")).status_code == 200
        with patch.dict(os.environ, REDIS_URL="redis://127.0.0.1:1"):
            assert (await client.get("/ready")).status_code == 503
            assert (await client.get("/live")).status_code == 200
        assert (await client.get("/metrics")).status_code == 401
        assert (
            await client.get(
                "/metrics", headers={"Authorization": "Bearer " + main.customer}
            )
        ).status_code == 403
        r = await client.get(
            "/metrics", headers={"Authorization": "Bearer " + main.admin}
        )
        assert (
            r.status_code == 200
            and "resolveai_exhausted " in r.text
            and tid not in r.text
        )
    print("PASS worker leases, exhaustion, dependency outage, metrics access")


asyncio.run(check())
