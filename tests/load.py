"""Bounded read-only queue probe, restricted to the internal Compose API."""

import asyncio
import math
import os
import time
from collections import Counter

from httpx import AsyncClient, HTTPError


async def check():
    timings = []
    statuses = Counter()
    async with AsyncClient(
        base_url="http://api:8000",
        timeout=5,
        trust_env=False,
        headers={"Authorization": "Bearer " + os.environ["ADMIN_TOKEN"]},
    ) as c:

        async def reader():
            for _ in range(20):
                start = time.monotonic()
                try:
                    result = await c.get("/api/review")
                    statuses[str(result.status_code)] += 1
                except HTTPError:
                    statuses["transport_error"] += 1
                timings.append(1000 * (time.monotonic() - start))

        await asyncio.gather(*(reader() for _ in range(5)))
    print(
        dict(statuses),
        "p95_ms",
        round(sorted(timings)[math.ceil(0.95 * len(timings)) - 1], 2),
    )
    if statuses["200"] != 100:
        raise SystemExit(1)


asyncio.run(check())
