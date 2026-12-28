import os, re, json, hashlib
import numpy as np
from redis.asyncio import Redis
from redis.exceptions import RedisError
from .db import run


def tokens(s):
    s = re.sub("टूटा|खराब|toota|tuta|broken|फटा", "damaged", s.lower())
    return re.findall(r"[a-z0-9]+|[\u0900-\u097f]+", s)


import httpx


def encoder():
    return os.environ.get("EMBED_MODEL") or "concept-v1"


async def encode(s):
    if encoder() == "concept-v1":
        return embedding(s)
    async with httpx.AsyncClient(timeout=5) as client:
        response = await client.post(
            os.environ["EMBED_URL"], json={"model": encoder(), "input": s}
        )
        response.raise_for_status()
        v = np.asarray(response.json()["data"][0]["embedding"], dtype=float)
        if v.shape != (384,) or not np.isfinite(v).all() or np.linalg.norm(v) == 0:
            raise ValueError("Bad embedding")
        return (v / np.linalg.norm(v)).tolist()


def embedding(s):
    # Transparent concept hashing baseline. No external inference.
    v = np.zeros(384)
    for word in tokens(s):
        v[int(hashlib.sha256(word.encode()).hexdigest()[:8], 16) % 384] += 1
    return (v / max(np.linalg.norm(v), 1)).tolist()


async def retrieve(c, domain, q):
    rows = (
        await run(
            c,
            """SELECT id,body,encoder FROM policy_chunks WHERE domain=:d ORDER BY id""",
            d=domain,
        )
    ).all()
    if not rows:
        return [], "miss"
    key = (
        "resolve:v1:"
        + domain
        + ":"
        + hashlib.sha256(str([tuple(x) for x in rows]).encode()).hexdigest()
    )
    if any(row.encoder != encoder() for row in rows):
        return [], "encoder mismatch"
    try:
        vec = await encode(q)
    except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError):
        return [], "provider unavailable"
    client = Redis.from_url(
        os.environ["REDIS_URL"],
        socket_timeout=0.3,
        socket_connect_timeout=0.3,
        decode_responses=True,
    )
    try:
        ids = {r.id: r.body for r in rows}
        try:
            for raw in await client.lrange(key, 0, 31):
                hit = json.loads(raw)
                if np.dot(vec, hit["vec"]) >= 0.985 and all(
                    i in ids for i in hit["ids"]
                ):
                    return [{"id": i, "body": ids[i]} for i in hit["ids"]], "hit"
        except (RedisError, ValueError, KeyError, TypeError):
            pass
        rank = (
            await run(
                c,
                """SELECT id,body,
        0.55*(1-(embedding <=> cast(:v as vector)))+
        0.3*ts_rank_cd(terms,plainto_tsquery('simple',:q),32)+0.15*similarity(body,:q) AS score
        FROM policy_chunks WHERE domain=:d ORDER BY score DESC,id LIMIT 3""",
                v=json.dumps(vec),
                q=q,
                d=domain,
            )
        ).all()
        try:
            async with client.pipeline() as pipe:
                await (
                    pipe.lpush(key, json.dumps(dict(vec=vec, ids=[r.id for r in rank])))
                    .ltrim(key, 0, 31)
                    .expire(key, 300)
                    .execute()
                )
        except RedisError:
            pass
        return [dict(id=r.id, body=r.body) for r in rank], "miss"
    finally:
        await client.aclose()
