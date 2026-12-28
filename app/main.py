import hashlib, hmac, json, os, time, uuid, re, asyncio
from typing import Literal, Annotated
from fastapi import FastAPI, HTTPException, Header, Form, UploadFile, Depends
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field, ConfigDict, ValidationError, model_validator
from .db import engine, run, trace, audit
from .graph import execute
from .media import media_type, store
from .guard import redact
from .jobs import dispatch
from .sessions import principal, router

api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
api.include_router(router)
customer, admin, owner = [
    os.environ[k] for k in ("CUSTOMER_TOKEN", "ADMIN_TOKEN", "CUSTOMER_ID")
]
if min(len(customer), len(admin)) < 32 or customer == admin:
    raise RuntimeError("Separate strong tokens required")
Key = Annotated[
    str, Header(alias="Idempotency-Key", pattern=r"^[a-zA-Z0-9_-]{12,100}$")
]
Ref = Annotated[str, Field(pattern=r"^[A-Z0-9-]{1,40}$")]


async def auth(authorization: Annotated[str, Header()] = ""):
    if os.getenv("TEST_FIXTURE_AUTH") != "1" or authorization.count(".") == 2:
        return await principal(authorization)
    for name, tok in [("customer", customer), ("admin", admin)]:
        if hmac.compare_digest(authorization.encode(), ("Bearer " + tok).encode()):
            return (name, owner, "ops")
    if authorization.startswith("Bearer ") and 32 <= len(authorization[7:]) <= 128:
        digest = hashlib.sha256(authorization[7:].encode()).hexdigest()
        async with engine.begin() as c:
            buyer = (
                await run(
                    c,
                    "SELECT id FROM customers WHERE desk=:d AND token_digest=:h",
                    d=owner,
                    h=digest,
                )
            ).scalar()
        if buyer:
            return ("customer", buyer, buyer)
    raise HTTPException(401, "Unauthorized")


Role = Annotated[tuple[str, str, str], Depends(auth)]


@api.exception_handler(RequestValidationError)
async def invalid(req, exc):
    return JSONResponse({"detail": "Invalid fields or idempotency key"}, 422)


class Ticket(BaseModel):
    model_config = ConfigDict(extra="forbid")
    domain: Literal["commerce", "civic", "engineering", "medical"]
    message: str = Field(default="", max_length=2000)
    order_id: Ref | None = None
    issue: Literal["damaged", "missing", "wrong"] | None = None
    method: Literal["UPI", "COD"] | None = None
    action: Literal["refund", "replacement"] | None = None
    reference: Ref | None = None
    facts: dict[str, str] = Field(default_factory=dict, max_length=10)

    @model_validator(mode="after")
    def validate_fields(self):
        fields = [self.order_id, self.issue, self.method, self.action]
        if self.domain == "commerce":
            if not all(fields) or self.reference or self.facts:
                raise ValueError()
        elif (
            any(fields)
            or not self.reference
            or not self.facts
            or any(
                not re.fullmatch("[a-z_]{2,32}", k)
                or not re.fullmatch(r"[0-9]{1,6}(?:\.\d{1,2})?|yes|no", v)
                for k, v in self.facts.items()
            )
        ):
            raise ValueError()
        return self


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    approve: bool
    note: Literal["confirmed", "conflict", "insufficient", "exception"]


@api.post("/api/tickets", status_code=202)
async def submit(
    role: Role,
    key: Key,
    payload: Annotated[str, Form()],
    file: UploadFile | None = None,
):
    if role[0] != "customer":
        raise HTTPException(403)
    try:
        p = Ticket.model_validate_json(payload).model_dump()
    except ValidationError:
        raise HTTPException(422, "Invalid claim schema")
    data = await file.read(8388609) if file else b""
    if len(data) > 8388608:
        raise HTTPException(413)
    if file:
        try:
            media_type(data)
        except ValueError:
            raise HTTPException(415, "Use JPEG, PNG, PDF or audio")
    fp = hashlib.sha256(
        json.dumps(p, sort_keys=True).encode() + b"\0" + data
    ).hexdigest()
    p["message"] = redact(p["message"])
    trace.set([])
    start = time.monotonic()
    tid = uuid.uuid4()
    if data:
        p["media_hash"] = hashlib.sha256(data).hexdigest()
        p["object"] = "evidence/" + str(tid)
    async with engine.begin() as c:
        if (
            p["order_id"]
            and not (
                await run(
                    c,
                    "SELECT id FROM orders WHERE id=:i AND owner_id=:o",
                    i=p["order_id"],
                    o=role[1],
                )
            ).first()
        ):
            raise HTTPException(404, "Unknown order")
        inserted = (
            await run(
                c,
                """INSERT INTO tickets(id,owner_id,request_key,fingerprint,domain,order_id,payload)
        VALUES(:i,:o,:k,:f,:d,:r,cast(:p as jsonb)) ON CONFLICT(owner_id,request_key) DO NOTHING RETURNING id""",
                i=tid,
                o=role[1],
                k=key,
                f=fp,
                d=p["domain"],
                r=p["order_id"],
                p=json.dumps(p),
            )
        ).first()
        if not inserted:
            old = (
                await run(
                    c,
                    "SELECT id,fingerprint FROM tickets WHERE owner_id=:o AND request_key=:k",
                    o=role[1],
                    k=key,
                )
            ).one()
            if old.fingerprint != fp:
                raise HTTPException(409, "Key reused for different request")
            return {"id": old.id}
        if data:
            await asyncio.to_thread(store, p["object"], data)
        await audit(c, tid, "received", "customer:" + role[2], start, {})
    try:
        await asyncio.wait_for(asyncio.to_thread(dispatch.delay, str(tid)), 3)
    except Exception:
        pass  # beat reconciles committed queued tickets
    return {"id": tid}


@api.get("/api/tickets/{tid}")
async def get(tid: uuid.UUID, role: Role):
    async with engine.begin() as c:
        t = (
            await run(
                c,
                "SELECT id,state,domain,packet FROM tickets WHERE id=:i AND (owner_id=:o OR (:staff AND owner_id IN (SELECT id FROM customers WHERE desk=:o)))",
                staff=role[0] != "customer",
                i=tid,
                o=role[1],
            )
        ).first()
        if not t:
            raise HTTPException(404)
        result = dict(id=t.id, state=t.state, domain=t.domain)
        if role[0] != "customer":
            result.update(
                packet=t.packet,
                logs=[
                    dict(x._mapping)
                    for x in await run(
                        c,
                        "SELECT event,sql_digests,cache,actor,latency_ms,created_at FROM audit_logs WHERE ticket_id=:i ORDER BY id",
                        i=tid,
                    )
                ],
            )
        return result


@api.get("/api/review")
async def queue(role: Role):
    if role[0] == "customer":
        raise HTTPException(403)
    async with engine.begin() as c:
        return [
            dict(r._mapping)
            for r in await run(
                c,
                "SELECT id,domain,created_at FROM tickets WHERE (owner_id=:o OR owner_id IN (SELECT id FROM customers WHERE desk=:o)) AND state='review' ORDER BY created_at LIMIT 100",
                o=role[1],
            )
        ]


@api.post("/api/tickets/{tid}/decision")
async def decide(tid: uuid.UUID, role: Role, key: Key, body: Decision):
    if role[0] not in ("admin", "manager"):
        raise HTTPException(403)
    trace.set([])
    start = time.monotonic()
    async with engine.begin() as c:
        t = (
            await run(
                c,
                "SELECT * FROM tickets WHERE id=:i AND (owner_id=:o OR owner_id IN (SELECT id FROM customers WHERE desk=:o)) FOR UPDATE",
                i=tid,
                o=role[1],
            )
        ).first()
        if not t:
            raise HTTPException(404)
        if t.state != "review":
            old = (
                await run(c, "SELECT * FROM decisions WHERE ticket_id=:i", i=tid)
            ).first()
            if (
                old
                and old.reviewer == role[2]
                and (old.decision_key, old.approve, old.note)
                == (
                    key,
                    body.approve,
                    body.note,
                )
            ):
                return {"state": t.state}
            raise HTTPException(409, "No pending review")
        if body.approve and t.payload.get("action") == "manual":
            raise HTTPException(
                422,
                "No remedy inferred. Verify the claim and create a labelled request.",
            )
        if body.approve and body.note not in ("confirmed", "exception"):
            raise HTTPException(422, "Review rationale required")
        if not (
            await run(
                c,
                "INSERT INTO decisions VALUES(:i,:reviewer,:k,:a,:n) ON CONFLICT DO NOTHING RETURNING ticket_id",
                i=tid,
                reviewer=role[2],
                k=key,
                a=body.approve,
                n=body.note,
            )
        ).first():
            raise HTTPException(409)
        state, packet = await execute(c, t._mapping, body.approve, role[2])
        await audit(c, tid, state, "reviewer:" + role[2], start, packet)
        return {"state": state}


@api.get("/api/tickets/{tid}/attachment")
async def attachment(tid: uuid.UUID, role: Role):
    from fastapi import Response

    if role[0] not in ("admin", "manager"):
        raise HTTPException(403)
    trace.set([])
    start = time.monotonic()
    async with engine.begin() as c:
        row = (
            await run(
                c,
                "SELECT payload,packet FROM tickets WHERE id=:i AND (owner_id=:o OR owner_id IN (SELECT id FROM customers WHERE desk=:o))",
                i=tid,
                o=role[1],
            )
        ).first()
        if not row or not row.packet or not row.payload.get("object"):
            raise HTTPException(404)
        data = await asyncio.to_thread(store, row.payload["object"])
        if hashlib.sha256(data).hexdigest() != row.payload.get("media_hash"):
            raise HTTPException(409, "Evidence changed")
        await audit(
            c, tid, "restricted attachment access", "reviewer:" + role[2], start, {}
        )
    return Response(
        data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": 'attachment; filename="evidence.bin"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


from .operations import register

register(api, Role, Key, Ticket, owner)


@api.get("/live")
async def live():
    return {"alive": True}


@api.get("/ready")
async def ready():
    from redis.asyncio import Redis

    try:
        async with asyncio.timeout(3):
            async with engine.connect() as c:
                await run(c, "SELECT attempts, retry_at FROM tickets LIMIT 0")
            async with Redis.from_url(os.environ["REDIS_URL"]) as redis:
                if not await redis.ping():
                    raise RuntimeError()
    except Exception:
        raise HTTPException(503, "Dependencies unavailable") from None
    return {"ready": True}


async def scrape_identity(authorization: Annotated[str, Header()] = ""):
    token = os.getenv("SCRAPE_TOKEN", "")
    if len(token) >= 32 and hmac.compare_digest(
        authorization.encode(), ("Bearer " + token).encode()
    ):
        return ("scrape", "", "")
    return await auth(authorization)


@api.get("/metrics")
async def metrics(role=Depends(scrape_identity)):
    from fastapi.responses import PlainTextResponse

    if role[0] not in ("admin", "scrape"):
        raise HTTPException(403, "Reviewer required")
    async with engine.connect() as c:
        row = (
            (
                await run(
                    c,
                    """SELECT
            count(*) FILTER (WHERE state='queued') AS queued,
            count(*) FILTER (WHERE state='review') AS review,
            count(*) FILTER (WHERE state='blocked') AS blocked,
            count(*) FILTER (WHERE state='blocked' AND attempts>=4 AND retry_at IS NULL) AS exhausted,
            coalesce(greatest(0,extract(epoch FROM now()-min(created_at)
                FILTER (WHERE state='queued'))),0)::bigint AS oldest_queued_seconds
            FROM tickets""",
                )
            )
            .mappings()
            .one()
        )
    return PlainTextResponse(
        "".join(
            f"# TYPE resolveai_{k} gauge\nresolveai_{k} {v}\n" for k, v in row.items()
        )
    )


@api.get("/api/my-orders")
async def my_orders(role: Role):
    if role[0] != "customer":
        raise HTTPException(403)
    async with engine.connect() as c:
        rows = await run(
            c,
            """SELECT id, method FROM orders
            WHERE owner_id=:buyer AND NOT resolved ORDER BY delivered DESC,id""",
            buyer=role[1],
        )
        return [dict(row._mapping) for row in rows]


from . import portal

portal.register(api, Role)
