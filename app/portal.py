import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, UploadFile
from pydantic import BaseModel, Field

from .db import engine, run

columns = "order_id,email,product,amount,method,delivered".split(",")


def parse(raw):
    if len(raw) > 500000:
        raise HTTPException(413, "Maximum file size is 500 KB")
    rows = []
    seen = set()
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    try:
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
        if next(reader, None) != columns:
            raise HTTPException(422, "Expected header " + ",".join(columns))
        for i, row in enumerate(reader, 2):
            oid, email, product, amount, method, day = [v.strip() for v in row]
            if (
                i > 501
                or oid in seen
                or not re.fullmatch("[A-Z0-9-]{1,40}", oid)
                or not 1 <= len(product) <= 160
                or not product.isprintable()
                or not email
                or len(email) > 254
                or not email.isprintable()
                or not re.fullmatch(r"[0-9]{1,10}(?:\.[0-9]{1,2})?", amount)
                or Decimal(amount) <= 0
                or method not in ("UPI", "COD")
                or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day)
                or date.fromisoformat(day) > today
            ):
                raise ValueError()
            seen.add(oid)
            rows.append(
                dict(
                    id=oid,
                    email=email.lower(),
                    product=product,
                    amount=Decimal(amount),
                    method=method,
                    day=date.fromisoformat(day),
                )
            )
    except (ValueError, csv.Error):
        raise HTTPException(
            422,
            f"Invalid or duplicate order at row {len(rows) + 2}. Maximum 500 orders.",
        ) from None
    if not rows:
        raise HTTPException(422, "No orders")
    return rows


class Profile(BaseModel):
    model_config = {"extra": "forbid"}
    name: str = Field(min_length=1, max_length=100)


def register(api, Role):
    @api.post("/api/merchant/orders")
    async def ingest(role: Role, file: UploadFile, preview: bool = True):
        if role[0] not in ("manager", "admin"):
            raise HTTPException(403)
        rows = parse(await file.read(500001))
        added = 0
        async with engine.begin() as c:
            for row in sorted(rows, key=lambda r: r["id"]):
                buyer = (
                    await run(
                        c,
                        """SELECT a.buyer FROM accounts a JOIN customer_identity i USING(username)
                  JOIN customers b ON b.id=a.buyer AND b.desk=a.desk
                  WHERE i.email=:email AND i.verified AND a.enabled AND a.access_role='customer' AND a.desk=:desk""",
                        email=row["email"],
                        desk=role[1],
                    )
                ).scalar()
                if not buyer:
                    raise HTTPException(
                        422,
                        f"{row['id']} requires an active, verified customer on this desk",
                    )
                existing = (
                    await run(
                        c,
                        """SELECT owner_id,amount,method,delivered,product FROM orders
                    LEFT JOIN merchant_imports ON order_id=id WHERE id=:id""",
                        id=row["id"],
                    )
                ).first()
                if existing:
                    if tuple(existing) != (
                        buyer,
                        row["amount"],
                        row["method"],
                        row["day"],
                        row["product"],
                    ):
                        raise HTTPException(409, "Order conflict: " + row["id"])
                    continue
                added += 1
                if preview:
                    continue
                inserted = await run(
                    c,
                    """INSERT INTO orders(id,owner_id,amount,method,risk_score,delivered)
                    VALUES(:id,:buyer,:amount,:method,30,:day) ON CONFLICT DO NOTHING RETURNING id""",
                    buyer=buyer,
                    **row,
                )
                if not inserted.scalar():
                    raise HTTPException(409, "Concurrent import. Preview again.")
                await run(
                    c,
                    "INSERT INTO merchant_imports(order_id,product,imported_by) VALUES(:id,:product,:actor)",
                    actor=role[2],
                    **row,
                )
        return {"new": added, "existing": len(rows) - added}

    @api.post("/api/customer/profile")
    async def edit(role: Role, body: Profile):
        if role[0] != "customer":
            raise HTTPException(403)
        name = body.name.strip()
        if not name or not name.isprintable():
            raise HTTPException(422, "Enter a name")
        async with engine.begin() as c:
            result = await run(
                c,
                "UPDATE customer_identity SET display_name=:n WHERE username=:u",
                n=name,
                u=role[2],
            )
            if not result.rowcount:
                raise HTTPException(404)
        return {"name": name}

    @api.get("/api/customer/home")
    async def home(role: Role):
        if role[0] != "customer":
            raise HTTPException(403)
        async with engine.begin() as c:
            profile = (
                (
                    await run(
                        c,
                        "SELECT email,verified,display_name FROM customer_identity WHERE username=:u",
                        u=role[2],
                    )
                )
                .mappings()
                .first()
            )
            orders = (
                (
                    await run(
                        c,
                        """SELECT o.id,o.method,o.amount::text AS amount,o.delivered,o.resolved,m.product
                FROM orders o LEFT JOIN merchant_imports m ON m.order_id=o.id
                WHERE owner_id=:b ORDER BY delivered DESC,id""",
                        b=role[1],
                    )
                )
                .mappings()
                .all()
            )
            tickets = (
                (
                    await run(
                        c,
                        """SELECT t.id,t.domain,t.order_id,t.state,t.created_at,t.payload->>'action' AS requested,
                t.payload->>'issue' AS issue,a.kind,a.amount::text AS amount
                FROM tickets t LEFT JOIN ticket_actions a ON a.id=t.id
                WHERE t.owner_id=:b ORDER BY t.created_at DESC LIMIT 100""",
                        b=role[1],
                    )
                )
                .mappings()
                .all()
            )
        return dict(profile=profile, orders=orders, tickets=tickets)
