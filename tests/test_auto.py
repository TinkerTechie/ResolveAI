import json
from unittest.mock import patch
import httpx, pytest
from lab.auto import Worker, predict, eligible
from lab.data import Decision, connect, save


def test_schema():
    def respond(request):
        body = json.loads(request.content)
        assert body["model"] == "gemma3:1b" and not body["stream"]
        return httpx.Response(200, json={"message": {"content": json.dumps(answer)}})

    with httpx.Client(
        base_url="http://localhost", transport=httpx.MockTransport(respond)
    ) as c:
        answer = {
            "language": "en",
            "labels": [{"aspect": "defective", "sentiment": "negative"}],
        }
        assert predict(c, "defective")["agreement"]
        assert not predict(c, "good quality")["agreement"]
        answer["labels"][0]["aspect"] = "refund_approved"
        with pytest.raises(ValueError):
            predict(c, "test")


def test_worker(tmp_path):
    data = [
        dict(id=str(i) * 64, complaint=t, split="test" if i == 0 else "train")
        for i, t in enumerate(["reserved", "Reserved!", "human", "one", "two"])
    ]
    (tmp_path / "pool.jsonl").write_text("".join(json.dumps(r) + "\n" for r in data))
    pool = eligible(tmp_path, {r["id"]: r for r in data})
    assert len(pool) == 3
    worker = Worker(tmp_path / "db", pool)
    with connect(worker.path) as db:
        save(
            db,
            Decision(
                id="2" * 64,
                revision=0,
                language="en",
                aspects={"defective": "negative"},
            ),
            "train",
        )
    with patch("lab.auto.predict", return_value={"agreement": False}) as model:
        for n in [1, 10, 10]:
            worker.lock.acquire()
            worker.run(n)
        assert sorted(call.args[1] for call in model.call_args_list) == ["one", "two"]
    assert worker.status()["done"] == 2 and worker.status()["pending"] == 0


def test_invalid_draft_does_not_stall(tmp_path):
    pool = {str(i) * 64: {"complaint": "test"} for i in (1, 2)}
    w = Worker(tmp_path / "db", pool)
    with (
        patch.object(w.stop, "wait", return_value=False),
        patch(
            "lab.auto.predict", side_effect=[ValueError()] * 3 + [{"agreement": False}]
        ) as model,
    ):
        for _ in range(2):
            w.lock.acquire()
            w.run(25)
        assert model.call_count == 4
        assert [c.args[-1] for c in model.call_args_list] == [0, 1, 2, 0]
    assert w.status()["done"] == 1 and w.status()["pending"] == 0
    assert sum(w.status()["failures"].values()) == 1


def test_identical_repeat_collapses():
    item = {"aspect": "defective", "sentiment": "negative"}

    def reply(request):
        return httpx.Response(
            200,
            json={
                "message": {
                    "content": json.dumps({"language": "en", "labels": [item, item]})
                }
            },
        )

    with httpx.Client(
        base_url="http://localhost", transport=httpx.MockTransport(reply)
    ) as client:
        result = predict(client, "defective")
        assert result["repeated"] and result["agreement"]


def test_aspects_and_routes(tmp_path):
    from lab.data import suggest

    text = "value of money but my ears getting pain. Best for use as durable goods"
    labels = {
        "comfort": "negative",
        "value_for_money": "positive",
        "durability": "positive",
    }
    assert suggest(text) == labels
    assert suggest("Paisa vasool but kaan me dard") == {
        "comfort": "negative",
        "value_for_money": "positive",
    }
    assert suggest("टिकाऊ नहीं") == {"durability": "negative"}
    pool = {str(i): {"complaint": t} for i, t in enumerate(["hello", text, text, text])}
    worker = Worker(tmp_path / "db", pool)
    with connect(worker.path) as db:
        for k in pool:
            body = dict(
                agreement=k == "3",
                language="en",
                aspects=labels if k != "1" else {"comfort": "positive"},
            )
            db.execute("INSERT INTO proposals VALUES (?,?)", (k, json.dumps(body)))
        assert [worker.proposals(db)[k]["route"] for k in pool] == [
            "coverage",
            "conflicts",
            "legacy",
            "matched",
        ]
    status = worker.status()
    assert status["coverage"] == status["legacy"] == status["uncertain"] == 1


def test_batch_callback(tmp_path):
    w = Worker(tmp_path / "db", {})
    w.lock.acquire()
    w.run(25, lambda: "training requested")
    assert w.message == "training requested"
    w.stop.set()
    w.lock.acquire()
    w.run(25, lambda: "unexpected")
    assert w.message == "Paused"
