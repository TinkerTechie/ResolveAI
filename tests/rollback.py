import asyncio, uuid
from app.db import engine, run
from sqlalchemy.exc import DBAPIError


async def main():
    id = uuid.uuid4()
    async with engine.begin() as c:
        await run(
            c,
            "INSERT INTO orders VALUES(:i,'rollback',501,'UPI',80,current_date,'wrong',false)",
            i=id.hex,
        )
        await run(
            c,
            """INSERT INTO tickets(id,owner_id,request_key,fingerprint,domain,order_id,payload,state)
            VALUES(:i,'rollback',:o,'test','commerce',:o,'{"action":"refund"}','review')""",
            i=id,
            o=id.hex,
        )
        await run(
            c,
            "INSERT INTO decisions VALUES(:i,'ops',:k,true,'exception')",
            i=id,
            k=id.hex,
        )
    try:
        async with engine.begin() as c:
            await run(
                c,
                "INSERT INTO ticket_actions VALUES(:i,:o,'refund',501,'reviewer:ops',now())",
                i=id,
                o=id.hex,
            )
            await run(c, "INSERT INTO transactions VALUES(:i,'returns',501)", i=id)
    except DBAPIError as exc:
        assert "unbalanced journal" in str(exc), exc
    else:
        raise AssertionError("incomplete ledger committed")
    async with engine.begin() as c:
        assert (
            await run(c, "SELECT resolved FROM orders WHERE id=:o", o=id.hex)
        ).scalar() is False
        assert not (
            await run(c, "SELECT 1 FROM transactions WHERE action_id=:i", i=id)
        ).first()
    print("PASS deferred rollback of one-sided journal including order mutation")


if __name__ == "__main__":
    asyncio.run(main())
