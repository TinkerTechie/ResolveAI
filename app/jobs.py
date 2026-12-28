import asyncio, os
from celery import Celery
from .graph import process
from .db import engine, run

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


@celery.task(
    name="process", autoretry_for=(Exception,), retry_backoff=True, max_retries=3
)
def dispatch(tid):
    asyncio.run(process(tid))


@celery.task(name="reconcile")
def reconcile():
    async def pending():
        async with engine.begin() as c:
            return [
                str(r.id)
                for r in await run(
                    c,
                    "SELECT id FROM tickets WHERE state='queued' AND created_at<now()-interval '15 seconds' ORDER BY created_at LIMIT 200 FOR UPDATE SKIP LOCKED",
                )
            ]

    for tid in asyncio.run(pending()):
        dispatch.delay(tid)
