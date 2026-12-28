import asyncio
import os
import time

from celery import Celery

from .db import audit, engine, run, trace
from .graph import process

celery = Celery("resolve", broker=os.environ["REDIS_URL"])
celery.conf.update(
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
    task_time_limit=85,
    task_publish_retry=False,
    broker_transport_options={"socket_connect_timeout": 2},
    beat_schedule={"recover-queued": {"task": "reconcile", "schedule": 30.0}},
)


async def reserve(tid):
    # Commit the attempt before the work transaction, including on hard kills.
    start = time.monotonic()
    trace.set([])
    async with engine.begin() as c:
        row = (
            await run(
                c,
                """SELECT attempts FROM tickets WHERE id=:i AND state='queued'
            AND (retry_at IS NULL OR retry_at<=now()) FOR UPDATE SKIP LOCKED""",
                i=tid,
            )
        ).first()
        if not row:
            return False
        if row.attempts >= 4:
            await run(
                c, "UPDATE tickets SET state='blocked',retry_at=NULL WHERE id=:i", i=tid
            )
            await audit(c, tid, "retry_exhausted", "worker", start, {})
            return False
        await run(
            c,
            """UPDATE tickets SET attempts=attempts+1,
            retry_at=now()+interval '100 seconds' WHERE id=:i""",
            i=tid,
        )
        return True


async def deliver(tid):
    if await reserve(tid):
        await process(tid)


@celery.task(name="process")
def dispatch(tid):
    asyncio.run(deliver(tid))


@celery.task(name="reconcile")
def reconcile():
    async def pending():
        async with engine.begin() as c:
            return [
                str(r.id)
                for r in await run(
                    c,
                    "SELECT id FROM tickets WHERE state='queued' AND (retry_at IS NULL OR retry_at<=now()) AND created_at<now()-interval '15 seconds' ORDER BY created_at LIMIT 200 FOR UPDATE SKIP LOCKED",
                )
            ]

    for tid in asyncio.run(pending()):
        dispatch.delay(tid)
