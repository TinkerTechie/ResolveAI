"""Operator commands. Never enable the synthetic load on a live database."""

import argparse, asyncio, csv, hashlib, json, os, secrets, sys
from .db import engine, run


def generate():
    cities = [
        "Delhi",
        "Bengaluru",
        "Mumbai",
        "Pune",
        "Lucknow",
        "Hyderabad",
        "Patna",
        "Jaipur",
        "Kolkata",
        "Chennai",
    ]
    phrases = {
        "damaged": [
            "टूटा",
            "samaan toota hai",
            "packet tuta hai",
            "item broken",
            "box damaged",
            "packet phata hua tha",
            "box is leaking",
            "पैकेट फटा हुआ था",
        ],
        "missing": [
            "item missing",
            "सामान नहीं मिला",
            "item nahi mila",
            "missing",
            "ek packet kam hai",
            "box खाली था",
            "Only received half my order",
        ],
        "wrong": [
            "wrong item",
            "galat item mila",
            "गलत सामान मिला",
            "Wrong size delivered",
            "maine chai mangayi thi",
            "यह मेरा ऑर्डर नहीं है",
        ],
    }
    buyers = []
    orders = []
    claims = []
    for i in range(500):
        buyer = f"IN-{i + 1:04d}"
        buyers.append(
            dict(id=buyer, city=cities[i % 10], risk=80 if i % 11 == 0 else i % 25)
        )
        for j in range(4):
            k = 4 * i + j
            order = f"IN-ORD-{k + 1:05d}"
            issue = list(phrases)[k % 3]
            method = "COD" if k % 5 < 2 else "UPI"
            age = j * 12 + 20 if j >= 2 else (12 if k % 13 == 0 else 1 + k % 6)
            orders.append(
                dict(
                    id=order,
                    buyer=buyer,
                    method=method,
                    risk=k % 21,
                    age=age,
                    amount=100 + (k * 79) % 2400,
                    confirmed=None if k % 17 == 0 else issue,
                )
            )
            if j < 2:
                options = phrases[issue]
                claims.append(
                    [
                        f"IN-CASE-{k + 1:05d}",
                        order,
                        options[(k // 3) % len(options)],
                        issue,
                        "refund" if method == "UPI" else "replacement",
                    ]
                )
    return buyers, orders, claims


async def seed(c, desk):
    buyers, orders, _ = generate()
    await run(c, "SELECT pg_advisory_xact_lock(hashtextextended(:d,0))", d=desk)
    if desk in {b["id"] for b in buyers}:
        raise ValueError("Reserved buyer ID")
    if (
        await run(
            c,
            """SELECT 1 FROM orders o WHERE o.owner_id=ANY(cast(:ids AS text[]))
        AND NOT EXISTS(SELECT 1 FROM customers WHERE id=o.owner_id AND synthetic AND desk=:d) LIMIT 1""",
            ids=[b["id"] for b in buyers],
            d=desk,
        )
    ).first():
        raise ValueError("Existing buyer history overlaps fixture IDs")
    await run(
        c,
        """INSERT INTO customers(id,desk,city,risk_score,synthetic)
        SELECT id,:d,city,risk,true FROM jsonb_to_recordset(cast(:rows AS jsonb)) b(id text,city text,risk int)
        ON CONFLICT DO NOTHING""",
        d=desk,
        rows=json.dumps(buyers),
    )
    await run(
        c,
        """INSERT INTO orders(id,owner_id,amount,method,risk_score,delivered,confirmed_issue)
        SELECT id,buyer,amount,method,risk,current_date-age,confirmed FROM jsonb_to_recordset(cast(:rows AS jsonb))
        o(id text,buyer text,amount numeric,method text,risk int,age int,confirmed text) ON CONFLICT DO NOTHING""",
        rows=json.dumps(orders),
    )
    n = (
        await run(
            c,
            """SELECT count(*) FROM jsonb_to_recordset(cast(:rows as jsonb)) r(id text,buyer text,method text,amount numeric)
        JOIN orders o ON o.id=r.id AND o.owner_id=r.buyer AND o.method=r.method AND o.amount=r.amount
        JOIN customers b ON b.id=r.buyer WHERE b.synthetic AND b.desk=:d""",
            rows=json.dumps(orders),
            d=desk,
        )
    ).scalar()
    if n != 2000:
        raise ValueError("Synthetic fixture IDs collide with existing records")


async def main():
    parser = argparse.ArgumentParser()
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--seed-synthetic", action="store_true")
    g.add_argument("--csv", action="store_true")
    g.add_argument("--rotate-token", metavar="CUSTOMER")
    args = parser.parse_args()
    if args.csv:
        writer = csv.writer(sys.stdout)
        writer.writerow(["claim_id", "order_id", "complaint", "issue", "action"])
        writer.writerows(generate()[2])
        return
    desk = os.environ["CUSTOMER_ID"]
    async with engine.begin() as c:
        if args.seed_synthetic:
            await seed(c, desk)
        else:
            key = secrets.token_hex(32)
            row = await run(
                c,
                "UPDATE customers SET token_digest=:h WHERE id=:i AND desk=:d RETURNING id",
                i=args.rotate_token,
                d=desk,
                h=hashlib.sha256(key.encode()).hexdigest(),
            )
            if not row.first():
                raise ValueError("Unknown customer")
    print("500 profiles and 2000 orders ready" if args.seed_synthetic else key)


if __name__ == "__main__":
    asyncio.run(main())
