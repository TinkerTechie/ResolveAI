"""Local single-reviewer lab. No connection to customer or financial tables."""

import secrets
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from .data import (
    ROOT,
    RULES,
    SENTIMENTS,
    LANGUAGES,
    Decision,
    connect,
    dataset,
    latest,
    save,
    snapshot,
    suggest,
)

assets = Path(__file__).parent


def create(root=ROOT):
    rows = dataset(root)
    path = root / "annotations.sqlite"

    @asynccontextmanager
    async def lifespan(app):
        with connect(path) as db:
            known = latest(db)
            if not known.keys() <= rows.keys():
                raise ValueError("Pool changed. Preserve and move old database first.")
            for k, s in db.execute("SELECT DISTINCT id,split FROM decisions"):
                if rows[k]["split"] != s:
                    raise ValueError("Split assignment changed")
        yield

    api = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    nonce = secrets.token_hex(32)

    @api.middleware("http")
    async def protect(request: Request, call_next):
        if request.headers.get("host") not in ("127.0.0.1:8765", "localhost:8765"):
            return JSONResponse({}, 403)
        if request.url.path.startswith("/api/") and (
            request.headers.get("x-lab") != nonce or request.cookies.get("lab") != nonce
        ):
            return JSONResponse({}, 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
        )
        if request.url.path == "/":
            response.set_cookie("lab", nonce, samesite="strict", httponly=True)
        return response

    @api.get("/")
    def index():
        return FileResponse(assets / "index.html")

    @api.get("/style.css")
    def css():
        return FileResponse(assets / "style.css")

    @api.get("/app.js")
    def js():
        return FileResponse(assets / "app.js")

    @api.get("/config")
    def config():
        return dict(
            nonce=nonce, labels=list(RULES), sentiments=SENTIMENTS, languages=LANGUAGES
        )

    @api.get("/api/reviews")
    def reviews(blind: bool = False):
        with connect(path) as db:
            labels = latest(db)
        data = []
        for k, r in rows.items():
            if (r["split"] == "test") != blind:
                continue
            saved = labels.get(k)
            if blind and saved:
                continue
            data.append(
                r
                | dict(
                    saved=saved, suggestions={} if blind else suggest(r["complaint"])
                )
            )
        return data

    @api.post("/api/save")
    def record(d: Decision):
        if d.id not in rows:
            raise HTTPException(404)
        with connect(path) as db:
            try:
                return save(db, d, rows[d.id]["split"])
            except ValueError as e:
                raise HTTPException(409, str(e))

    @api.post("/api/rank")
    def prioritize():
        from .models import rank

        with connect(path) as db:
            labels = latest(db)
        train = [
            r | labels[k]
            for k, r in rows.items()
            if r["split"] == "train" and k in labels and not labels[k]["exclude"]
        ]
        pending = [
            r for k, r in rows.items() if r["split"] == "train" and k not in labels
        ]
        scores = rank(train, pending)
        return sorted(scores, key=scores.get)

    @api.post("/api/version")
    def freeze():
        with connect(path) as db:
            labels = latest(db)
        if not labels:
            raise HTTPException(400, "Save a review first")
        return {"version": snapshot(rows, labels, root)}

    return api


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(create(), host="127.0.0.1", port=8765, access_log=False)
