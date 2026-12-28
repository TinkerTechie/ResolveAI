from .db import run


async def lock_order(c, t):
    if t["domain"] != "commerce":
        return None
    await run(
        c,
        "SELECT pg_advisory_xact_lock(hashtextextended(:owner,0))",
        owner=t["owner_id"],
    )
    return (
        (
            await run(
                c,
                """SELECT o.id,o.owner_id,o.amount,o.method,o.resolved,o.confirmed_issue,
    greatest(o.risk_score,coalesce(buyer.risk_score,0)) AS risk_score,current_date-delivered AS age,
    (SELECT count(DISTINCT order_id) FROM tickets WHERE owner_id=o.owner_id AND created_at>=now()-interval '30 days')>2 OR EXISTS(SELECT 1 FROM ticket_actions a JOIN orders b ON b.id=a.order_id
    WHERE b.owner_id=o.owner_id AND a.created_at>now()-interval '30 days') AS repeat
    FROM orders o LEFT JOIN customers buyer ON buyer.id=o.owner_id WHERE o.id=:id AND o.owner_id=:owner FOR UPDATE OF o""",
                id=t["order_id"],
                owner=t["owner_id"],
            )
        )
        .mappings()
        .first()
    )


async def settle(c, t, o, actor):
    if not o or o["resolved"] or t["domain"] != "commerce":
        return "blocked"
    kind = t["payload"]["action"]
    if kind not in ("refund", "replacement") or (
        actor == "auto" and "prediction" in t["payload"]
    ):
        return "blocked"
    if kind == "refund" and o["method"] != "UPI":
        return "blocked"
    if actor == "auto" and (o["amount"] > 2000 or o["risk_score"] >= 30 or o["repeat"]):
        return "blocked"
    await run(
        c,
        "INSERT INTO ticket_actions(id,order_id,kind,amount,actor) VALUES(:id,:o,:k,:a,:who)",
        id=t["id"],
        o=o["id"],
        k=kind,
        a=o["amount"],
        who=actor,
    )
    if kind == "refund":
        await run(
            c,
            """INSERT INTO transactions VALUES(:i,'returns',:debit),(:i,'customer_payable',:credit)""",
            i=t["id"],
            debit=o["amount"],
            credit=-o["amount"],
        )
    return "closed"
