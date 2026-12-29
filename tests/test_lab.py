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
        from lab.data import connect

        assert c.post("/api/assisted").status_code == 400
        with connect(tmp_path / "annotations.sqlite") as db:
            for r in [tr[0], tr[20], tr[21], te[0]]:
                draft = dict(
                    model="test",
                    prompt="fixture",
                    language="en",
                    agreement=True,
                    aspects={r["complaint"].split()[-1]: "negative"}
                    if r != tr[21]
                    else {"comfort": "positive"},
                )
                db.execute(
                    "INSERT INTO proposals VALUES (?,?)", (r["id"], json.dumps(draft))
                )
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
        assert c.get("/api/progress").json()["provisional"] == 1
        priority = c.get("/api/priority").json()
        assert [r["id"] for r in priority] == [tr[21]["id"]]
        assert priority[0]["ranked"] and not priority[0]["suggestions"]
        assisted = c.post("/api/assisted").json()
        assert (
            assisted["train"] == 21
            and assisted["test"] == 10
            and assisted["provisional"] == 1
        )
        for task in ("category", "aspect_sentiment"):
            chosen = assisted["selected"][task]
            assert chosen["human_rows"] == 20
            assert chosen["kind"] in ("word", "character")
            assert (tmp_path / "versions" / chosen["artifact"]).is_file()
            assert "damaged" in assisted["category"]["word"]["confusion"]
        assert c.get("/api/progress").json()["report"]["version"] == assisted["version"]
        file = tmp_path / "versions" / (assisted["version"] + ".jsonl")
        records = list(map(json.loads, file.read_text().splitlines()))
        assert [r["id"] for r in records if r["source"] == "provisional"] == [
            tr[20]["id"]
        ]
        assert all(r["source"] == "human" for r in records if r["split"] == "test")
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


def test_calibration_never_uses_provisional_as_human():
    human = [
        dict(source="human", complaint="arrived " + word, aspects={word: "negative"})
        for word in ["damaged", "missing"] * 30
    ]
    pending = [
        dict(id="wrong", complaint="arrived damaged", aspects={"missing": "negative"}),
        dict(id="right", complaint="arrived damaged", aspects={"damaged": "negative"}),
    ]
    assert (
        models.confidence_review(
            [r | {"source": "provisional"} for r in human], pending
        )
        == {}
    )
    scores = models.confidence_review(human, pending)
    assert scores["wrong"] < 0.75 < scores["right"]
