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
