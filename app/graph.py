import asyncio, json, time
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.types import interrupt, Command
from langgraph.checkpoint.memory import InMemorySaver
from .media import store, inspect
from .db import engine, run, audit, trace
from .adapters import registry
from .ledger import lock_order, settle
from .rag import retrieve
from .guard import unsafe


class State(TypedDict, total=False):
    media: dict
    packet: dict
    state: str
    approved: bool


async def analyze(key):
    if not key:
        return {}
    try:
        return await asyncio.to_thread(lambda: inspect(store(key)))
    except Exception:
        return {
            "trust": "unverified",
            "error": "media unreadable or provider unavailable",
        }


async def execute(c, t, decision=None, reviewer="ops"):
    p = t["payload"]
    domain = t["domain"]
    adapter = registry[domain]
    order = None

    async def triage(state):
        return {"media": await analyze(p.get("object"))}

    async def verify(state):
        nonlocal order
        order = await lock_order(c, t)
        record = order
        if domain != "commerce":
            record = (
                await run(
                    c,
                    "SELECT facts FROM trusted_records WHERE domain=:d AND owner_id=:u AND ref=:r",
                    d=domain,
                    u=t["owner_id"],
                    r=p["reference"],
                )
            ).scalar()
        query = (
            (p.get("issue") or " ".join(p["facts"])) + " " + (p.get("method") or domain)
        )
        chunks, cache = await retrieve(c, domain, query)
        reasons, claims = adapter.check(p, record, chunks, state["media"])
        enabled = (
            await run(
                c,
                "SELECT allow_auto_action FROM domain_profiles WHERE domain=:d",
                d=domain,
            )
        ).scalar()
        if not enabled or not adapter.allow_auto_action:
            reasons.append("automation disabled")
        if unsafe(p["message"]):
            reasons.append("input quarantined")
        packet = dict(
            prediction=p.get("prediction"),
            reasons=reasons,
            claims=claims,
            media=state["media"],
            chunks=chunks,
            cache=cache,
            eligible=not reasons
            and all(x["verification_status"] == "verified" for x in claims),
            amount=str(order["amount"]) if order else None,
            action=p.get("action"),
            reference=p.get("reference") or t["order_id"],
        )
        for item in claims:
            cid = (
                await run(
                    c,
                    "INSERT INTO review_claims(ticket_id,claim,verification_status) VALUES(:t,:v,:s) RETURNING id",
                    t=t["id"],
                    v=item["claim"],
                    s=item["verification_status"],
                )
            ).scalar()
            for ref in item["citations"]:
                await run(
                    c,
                    "INSERT INTO evidence_citations VALUES(:i,:s,:e)",
                    i=cid,
                    s=ref["id"],
                    e=ref["body"],
                )
        await run(
            c,
            "UPDATE tickets SET packet=cast(:p as jsonb) WHERE id=:i",
            p=json.dumps(packet),
            i=t["id"],
        )
        return {"packet": packet}

    def gate(state):
        return {"approved": interrupt(state["packet"])}

    async def act(state):
        if not state.get("approved", True):
            return {"state": "rejected"}
        if domain != "commerce":
            return {"state": "closed" if decision is not None else "blocked"}
        current = order if decision is None else await lock_order(c, t)
        if not current or str(current["amount"]) != state["packet"]["amount"]:
            return {"state": "blocked"}
        return {
            "state": await settle(
                c, t, current, "auto" if decision is None else "reviewer:" + reviewer
            )
        }

    g = StateGraph(State)
    for name, node in [
        ("triage", triage),
        ("verify", verify),
        ("review", gate),
        ("act", act),
    ]:
        g.add_node(name, node)
    g.add_edge(START, "triage" if decision is None else "review")
    g.add_edge("triage", "verify")
    g.add_conditional_edges(
        "verify", lambda s: "act" if s["packet"]["eligible"] else "review"
    )
    g.add_edge("review", "act")
    g.add_edge("act", END)
    # Only the immutable input to the interrupt is replayed. Never replay side effects.
    graph = g.compile(checkpointer=InMemorySaver())
    cfg = {"configurable": {"thread_id": str(t["id"])}}
    result = await graph.ainvoke({"packet": t["packet"] or {}}, cfg)
    if decision is not None:
        if not result.get("__interrupt__"):
            raise RuntimeError("missing interrupt")
        result = await graph.ainvoke(Command(resume=decision), cfg)
    state = result.get("state", "review")
    await run(c, "UPDATE tickets SET state=:s WHERE id=:i", s=state, i=t["id"])
    return state, result["packet"]


async def process(tid):
    trace.set([])
    start = time.monotonic()
    async with engine.begin() as c:
        t = (
            (
                await run(
                    c,
                    "SELECT * FROM tickets WHERE id=:i AND state='queued' FOR UPDATE SKIP LOCKED",
                    i=tid,
                )
            )
            .mappings()
            .first()
        )
        if not t:
            return
        state, packet = await execute(c, t)
        await audit(c, tid, state, "worker", start, packet)
