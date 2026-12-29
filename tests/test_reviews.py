import csv
import json
import pytest
from evals import reviews


def test_private_filter():
    assert reviews.clean("call +91 9876543210")[1] == "restricted"
    assert reviews.clean("=HYPERLINK(123)")[1] == "restricted"
    assert reviews.clean("The item was missingREAD MORE")[0] == "The item was missing"
    assert reviews.hint("mera phone kharab hai") == "possible_hinglish"
    assert reviews.hint("सामान नहीं मिला") == "devanagari"


def test_review_queue(tmp_path, monkeypatch):
    rows = [
        {"review": f"Item was missing on day {i}", "rating": "1"} for i in range(310)
    ]
    monkeypatch.setattr(reviews, "read", lambda *_: rows)
    reviews.build(tmp_path)
    assert json.loads((tmp_path / "summary.json").read_text())["unique"] == 310
    with (tmp_path / "queue.csv").open(encoding="utf-8-sig") as f:
        queue = list(csv.DictReader(f))
    assert len(queue) == 300 and all(not r["label"] for r in queue)
    with pytest.raises(FileExistsError):
        reviews.build(tmp_path)
    with pytest.raises(ValueError):
        reviews.check(tmp_path)
