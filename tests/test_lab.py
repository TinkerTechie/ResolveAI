import csv, json
from fastapi.testclient import TestClient
from lab.data import digest
from lab.server import create
from lab import models


def test_workflow(tmp_path, monkeypatch):
    monkeypatch.setattr(models, "ROOT", tmp_path)
    records = [
        dict(
            id=digest(str(i)),
            rating=1,
            complaint=f"item {i} was " + ("damaged" if i % 2 else "missing"),
        )
        for i in range(450)
    ]
    (tmp_path / "pool.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    with (tmp_path / "queue.csv").open("w") as f:
        w = csv.DictWriter(f, fieldnames=list(records[0]))
        w.writeheader()
        w.writerows(records[:300])
    with TestClient(create(tmp_path), base_url="http://127.0.0.1:8765") as c:
        assert c.get("/api/reviews").status_code == 403
        assert c.get("/").status_code == 200
        c.headers["x-lab"] = c.get("/config").json()["nonce"]
        tr = c.get("/api/reviews").json()
        te = c.get("/api/reviews?blind=true").json()
        monkeypatch.setattr("lab.server.render_review", lambda text, target: "नमस्ते")
        assert c.post(
            "/api/translate", json={"id": tr[0]["id"], "target": "hi"}
        ).json() == {"text": "नमस्ते"}
        assert (
            c.post(
                "/api/translate", json={"id": te[0]["id"], "target": "hi"}
            ).status_code
            == 404
        )
        assert c.get("/api/reviews").json() == tr
        assert (
            len(tr) == 300 and len(te) == 150 and not any(r["suggestions"] for r in te)
        )
        assert not {r["id"] for r in tr} & {r["id"] for r in te}
        for r in tr[:20] + te[:10]:
            body = dict(
                id=r["id"],
                language="en",
                revision=0,
                aspects={r["complaint"].split()[-1]: "negative"},
            )
            assert c.post("/api/save", json=body).status_code == 200
        assert c.post("/api/save", json=body | {"revision": 1}).status_code == 409
        assert (
            c.post("/api/save", json=body | {"aspects": {"fake": "mixed"}}).status_code
            == 422
        )
        assert len(c.post("/api/rank").json()) == 280
        version = c.post("/api/version").json()["version"]
        assert version == c.post("/api/version").json()["version"]
        result = models.benchmark(version)
        assert result["test"] == 10 and "aspect_sentiment" in result
        assert c.post("/api/save", json=body | {"id": tr[0]["id"]}).status_code == 409
        assert (
            c.post(
                "/api/save",
                json=body
                | {
                    "id": tr[0]["id"],
                    "revision": 1,
                    "aspects": {
                        "quality_issue": "positive",
                        "return_issue": "negative",
                    },
                },
            ).status_code
            == 200
        )
        assert version != c.post("/api/version").json()["version"]


def test_hindi_retry(monkeypatch):
    import pytest
    from fastapi import HTTPException
    from lab import server

    answers = iter(
        [
            "हिंदी The sound is good",
            "The sound is good",
            "The sound is good",
            "आवाज़ अच्छी है",
        ]
    )
    monkeypatch.setattr(server, "_request_translation", lambda *a, **kw: next(answers))
    server.render_review.cache_clear()
    with pytest.raises(HTTPException, match="too little Hindi"):
        server.render_review("The sound is good", "hi")
    assert server.render_review("The sound is good", "hi") == "आवाज़ अच्छी है"
    server.render_review.cache_clear()


def test_draft_comparison(monkeypatch):
    from lab import server

    draft = dict(language="en", aspects={"damaged": "negative", "missing": "negative"})
    monkeypatch.setattr(server, "suggest", lambda t: {})
    assert server.compare_draft("", draft)["overlap"] is None
    monkeypatch.setattr(
        server, "suggest", lambda t: {"damaged": "negative", "missing": "positive"}
    )
    result = server.compare_draft("", draft)
    assert result["overlap"] == 1 / 3
    assert result["reasons"] == ["Different sentiment"]
