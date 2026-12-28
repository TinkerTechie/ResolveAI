import os, hashlib, json, time
from contextvars import ContextVar
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text, event
from sqlalchemy.pool import NullPool

# ASGI serves one long-lived event loop per process. Celery creates a loop per task.
pool_options = (
    dict(pool_size=5, max_overflow=3, pool_timeout=5, pool_pre_ping=True)
    if os.getenv("API_POOL") == "1"
    else dict(poolclass=NullPool)
)
engine = create_async_engine(
    os.environ["DATABASE_URL"], connect_args={"command_timeout": 15}, **pool_options
)
trace = ContextVar("trace", default=None)


@event.listens_for(engine.sync_engine, "before_cursor_execute")
def record(conn, cursor, statement, params, context, many):
    if trace.get() is not None:
        trace.get().append(
            {
                "sql": statement[:650],
                "digest": hashlib.sha256(statement.encode()).hexdigest(),
            }
        )


async def run(c, sql, **args):
    return await c.execute(text(sql), args)


async def audit(c, tid, event, actor, start, packet):
    await run(
        c,
        """INSERT INTO audit_logs(ticket_id,event,actor,sql_digests,retrieved_chunks,cache,latency_ms)
    VALUES(:t,:e,:a,cast(:s as jsonb),cast(:r as jsonb),:h,:ms)""",
        t=tid,
        e=event,
        a=actor,
        s=json.dumps(trace.get() or []),
        r=json.dumps(packet.get("chunks", [])),
        h=packet.get("cache", "off"),
        ms=int(1000 * (time.monotonic() - start)),
    )
