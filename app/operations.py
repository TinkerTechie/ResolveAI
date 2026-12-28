"""Admin-only bulk intake. Uses existing tickets as the durable worker queue."""

import csv, io, json, hashlib, re, uuid, time
from fastapi import HTTPException, UploadFile, Query
from pydantic import ValidationError
from .guard import redact
from .db import engine, run, trace

FIELDS = ["claim_id", "order_id", "complaint", "issue", "action", "method"]


def prepare(raw, Ticket):
    if len(raw) > 4_000_000:
        raise HTTPException(413, "Limit is 4 MB")
    try:
        reader = csv.DictReader(
            io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
        )
        if reader.fieldnames != FIELDS:
            raise HTTPException(422, "Headers must be " + ",".join(FIELDS))
        rows = []
        seen = set()
        for n, row in enumerate(reader, 2):
            if n > 5001:
                raise HTTPException(413, "Limit is 5,000 complaints")
            if None in row or any(
                not v or not v.strip() or "\x00" in v for v in row.values()
            ):
                raise HTTPException(422, f"Record {n}: empty or extra fields")
            claim, order, msg, issue, action, method = [row[k].strip() for k in FIELDS]
            if not re.fullmatch("[A-Za-z0-9_-]{1,64}", claim) or claim in seen:
                raise HTTPException(422, f"Record {n}: invalid or repeated claim_id")
            seen.add(claim)
            try:
                payload = Ticket(
                    domain="commerce",
                    order_id=order,
                    message=msg,
                    issue=issue,
                    action=action,
                    method=method,
                ).model_dump()
            except ValidationError:
                raise HTTPException(
                    422, f"Record {n}: check order, message, issue, action and method"
                )
            fp = hashlib.sha256(
                json.dumps(payload, sort_keys=True).encode()
            ).hexdigest()
            payload["message"] = redact(msg)
            rows.append(
                dict(
                    id=str(uuid.uuid4()),
                    key="bulk:" + claim,
                    fp=fp,
                    order_id=order,
                    payload=payload,
                )
            )
    except (UnicodeError, csv.Error):
        raise HTTPException(422, "Expected UTF-8 CSV with standard quoting")
    if not rows:
        raise HTTPException(422, "No records")
    return rows


def register(api, Role, Key, Ticket, owner):
    @api.post("/api/operations/import")
    async def ingest(role: Role, key: Key, file: UploadFile, preview: bool = True):
        if role != "admin":
            raise HTTPException(403)
        trace.set([])
        start = time.monotonic()
        raw = await file.read(4_000_001)
        batch = hashlib.sha256(raw).hexdigest()
        if key != batch:
            raise HTTPException(409, "Use the file SHA-256 as Idempotency-Key")
        rows = prepare(raw, Ticket)
        for row in rows:
            row["payload"]["batch"] = batch
        source = json.dumps(rows)
        async with engine.begin() as c:
            await run(
                c,
                "SELECT pg_advisory_xact_lock(hashtextextended(:owner,0))",
                owner=owner,
            )
            check = (
                await run(
                    c,
                    """SELECT r.key,o.id AS known,t.fingerprint AS existing,r.fp,t.payload->>'batch' AS prior
            FROM jsonb_to_recordset(cast(:rows as jsonb)) r(key text,order_id text,fp text)
            LEFT JOIN orders o ON o.id=r.order_id AND o.owner_id=:owner
            LEFT JOIN tickets t ON t.owner_id=:owner AND t.request_key=r.key""",
                    rows=source,
                    owner=owner,
                )
            ).all()
            bad = [r.key[5:] for r in check if not r.known]
            if bad:
                raise HTTPException(
                    422,
                    "Unknown or out-of-scope order for claims " + ", ".join(bad[:8]),
                )
            conflict = [
                r.key[5:]
                for r in check
                if r.existing and (r.existing != r.fp or r.prior != batch)
            ]
            if conflict:
                raise HTTPException(
                    409,
                    "Claim IDs already used in another file: "
                    + ", ".join(conflict[:8]),
                )
            new = sum(r.existing is None for r in check)
            if not preview and new:
                await run(
                    c,
                    """INSERT INTO tickets(id,owner_id,request_key,fingerprint,domain,order_id,payload)
                SELECT r.id,:owner,r.key,r.fp,'commerce',r.order_id,r.payload
                FROM jsonb_to_recordset(cast(:rows as jsonb)) r(id uuid,key text,fp text,order_id text,payload jsonb)
                ON CONFLICT(owner_id,request_key) DO NOTHING""",
                    owner=owner,
                    rows=source,
                )
                await run(
                    c,
                    """INSERT INTO audit_logs(ticket_id,event,actor,sql_digests,retrieved_chunks,cache,latency_ms)
                SELECT id,'bulk received','reviewer:ops',cast(:trace as jsonb),'[]','off',:ms FROM tickets
                WHERE owner_id=:owner AND id=ANY(cast(:ids as uuid[]))""",
                    owner=owner,
                    ids=[uuid.UUID(r["id"]) for r in rows],
                    trace=json.dumps(trace.get()),
                    ms=int((time.monotonic() - start) * 1000),
                )
        return dict(
            batch=batch,
            total=len(rows),
            new=new,
            existing=len(rows) - new,
            preview=preview,
        )

    @api.get("/api/operations")
    async def summary(
        role: Role,
        batch: str = Query("", pattern="^([a-f0-9]{64})?$"),
        state: str = Query("", pattern="^(queued|review|closed|rejected|blocked)?$"),
        offset: int = Query(0, ge=0),
    ):
        if role != "admin":
            raise HTTPException(403)
        where = """ FROM tickets t LEFT JOIN ticket_actions a ON t.id=a.id
        WHERE t.owner_id=:owner AND t.domain='commerce' AND (:batch='' OR t.payload->>'batch'=:batch)"""
        args = dict(owner=owner, batch=batch)
        async with engine.begin() as c:
            await run(c, "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            counts = (
                (
                    await run(
                        c,
                        """SELECT count(*) total,count(*) FILTER(WHERE state='queued') queued,
            count(*) FILTER(WHERE state='review') review,count(*) FILTER(WHERE state='closed') closed,
            count(*) FILTER(WHERE state='blocked') blocked,count(*) FILTER(WHERE state='rejected') rejected,
            count(*) FILTER(WHERE a.actor='auto') automatic,count(*) FILTER(WHERE a.kind='replacement') replacements,
            coalesce(sum(a.amount) FILTER(WHERE a.kind='refund'),0)::text refunded"""
                        + where,
                        **args,
                    )
                )
                .mappings()
                .one()
            )
            issues = (
                (
                    await run(
                        c,
                        "SELECT t.payload->>'issue' issue,count(*) n"
                        + where
                        + " GROUP BY 1 ORDER BY 2 DESC",
                        **args,
                    )
                )
                .mappings()
                .all()
            )
            tickets = (
                (
                    await run(
                        c,
                        """SELECT t.id,t.order_id,t.state,t.payload->>'issue' issue,t.payload->>'action' requested,
            a.kind remedy,t.packet->'reasons' reasons,t.created_at"""
                        + where
                        + """
            AND (:s='' OR t.state=:s) ORDER BY t.created_at DESC,t.id LIMIT 50 OFFSET :start""",
                        s=state,
                        start=offset,
                        **args,
                    )
                )
                .mappings()
                .all()
            )
            batches = (
                (
                    await run(
                        c,
                        """SELECT payload->>'batch' id,count(*) n,max(created_at) created FROM tickets
            WHERE owner_id=:owner AND domain='commerce' AND payload->>'batch' IS NOT NULL GROUP BY 1 ORDER BY 3 DESC LIMIT 50""",
                        owner=owner,
                    )
                )
                .mappings()
                .all()
            )
        return dict(
            counts=dict(counts),
            issues=list(map(dict, issues)),
            tickets=list(map(dict, tickets)),
            batches=list(map(dict, batches)),
        )
