"""Private, append-only reviewer decisions and deterministic review splits."""

import csv, json, re, sqlite3, hashlib, unicodedata
from pathlib import Path
from contextlib import contextmanager
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

ROOT = Path("private/reviews-v1")
RULES = {
    "damaged": r"damaged?|broken|cracked?|crushed|leaking|tuta|toota|टूटा|फटा",
    "defective": r"defect\w*|faulty|stopped working|not working|doesn.t work|kaam nahi|खराब",
    "missing": r"missing|empty box|not received|never arrived|nahi mila|नहीं मिला",
    "wrong_product": r"wrong (item|product|size|colou?r)|received (a )?different|galat|गलत",
    "delivery_delay": r"delay\w* delivery|late delivery|delivered late|delivery was late|देर",
    "quality_issue": r"poor|cheap|quality|worst|bad sound|bekar|घटिया",
    "performance_issue": r"lag\w*|slow|latency|delay sound|overheat\w*|hangs?|drain\w*",
    "refund_issue": r"refund\w*|money back|paise wapas|रिफंड",
    "return_issue": r"return\w*|replacement|exchange|रिटर्न",
    "payment_issue": r"payment|deducted|charged twice|upi|debited",
    "misleading_description": r"advertised|misleading|false claim|not as (shown|described|displayed)|fake",
    "comfort": r"uncomfortable|comfortable|comfort|ear(?:s)? (?:getting |are )?(?:pain|hurt|ache)|pain in (?:my |the )?ears?|kaan (?:mein |me )?dard|कान में दर्द|आरामदायक",
    "value_for_money": r"value (?:of|for) money|worth (?:the |every )?(?:money|price|penny)|overpriced|paisa vasool|पैसा वसूल",
    "durability": r"durable|durability|long[- ]lasting|flimsy|lasted only|टिकाऊ",
    "other": None,
    "insufficient_information": None,
}
SENTIMENTS = ["negative", "neutral", "positive", "mixed"]
LANGUAGES = ["en", "hi", "hinglish", "other", "unclear"]


def suggest(text):
    out = {}
    for clause in re.split(r"[.!?।,;]|\b(?:but|however|lekin)\b", text.lower()):
        pos = bool(
            re.search(r"\b(good|great|nice|excellent|love|accha|अच्छा)\b", clause)
        )
        neg = bool(
            re.search(
                r"\b(no|not|never|bad|poor|worst|disappointed|nahi|नहीं)\b", clause
            )
        )
        for label, rule in RULES.items():
            if not rule or not (
                hit := re.search(r"(?<!\w)(?:" + rule + r")(?!\w)", clause)
            ):
                continue
            polarity = (
                "mixed"
                if pos and neg
                else "positive"
                if pos
                else "negative"
                if neg
                or label
                in (
                    "damaged",
                    "defective",
                    "missing",
                    "wrong_product",
                    "delivery_delay",
                    "performance_issue",
                    "misleading_description",
                )
                else "neutral"
            )
            if label in {"comfort", "value_for_money", "durability"}:
                phrase = hit.group()
                if re.search(
                    r"(?<!\w)(?:not|never|no|nahi|नहीं)\s+(?:very\s+)?$",
                    clause[: hit.start()],
                ) or re.search(r"^\s+(?:nahi|नहीं)(?!\w)", clause[hit.end() :]):
                    polarity = "negative"
                elif re.search(
                    r"uncomfortable|pain|hurt|ache|dard|दर्द|overpriced|flimsy|lasted only",
                    phrase,
                ):
                    polarity = "negative"
                elif phrase not in {"comfort", "durability"}:
                    polarity = "positive"
            out[label] = polarity if out.get(label, polarity) == polarity else "mixed"
    return out


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern="^[a-f0-9]{64}$")
    revision: int = Field(ge=0)
    aspects: dict[str, Literal["negative", "neutral", "positive", "mixed"]]
    language: Literal["en", "hi", "hinglish", "other", "unclear"]
    exclude: bool = False

    @model_validator(mode="after")
    def validate_aspects(self):
        if (
            self.exclude != (not self.aspects)
            or not self.aspects.keys() <= RULES.keys()
        ):
            raise ValueError("Select at least one aspect or exclude this review")
        if len(self.aspects) > 1 and self.aspects.keys() & {
            "other",
            "insufficient_information",
        }:
            raise ValueError("Fallback categories must be used alone")
        return self


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def key(text):
    return "".join(
        c
        for c in unicodedata.normalize("NFKC", text).casefold()
        if c.isalnum() or unicodedata.category(c).startswith("M")
    )


def dataset(root=ROOT):
    pool = {
        r["id"]: r
        for r in map(json.loads, (root / "pool.jsonl").read_text().splitlines())
    }
    with (root / "queue.csv").open(encoding="utf-8-sig") as f:
        train = list(csv.DictReader(f))
    rows = {}
    seen = set()

    def add(r, split):
        text = r["complaint"]
        rows[r["id"]] = dict(id=r["id"], complaint=text, split=split)
        seen.add(key(text))

    for r in train:
        if r["id"] in rows or pool[r["id"]]["complaint"] != r["complaint"]:
            raise ValueError("Queue changed")
        add(r, "train")
    for r in sorted(pool.values(), key=lambda x: digest("blind1:" + x["id"])):
        if len(rows) >= 450:
            break
        if r["rating"] <= 2 and key(r["complaint"]) not in seen:
            add(r, "test")
    if len(train) != 300 or len(rows) != 450:
        raise ValueError("Expected 300 training and 150 blind reviews")
    return rows


@contextmanager
def connect(path):
    db = sqlite3.connect(path, timeout=8)
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS decisions(
            id TEXT, revision INTEGER, split TEXT, body TEXT, saved TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(id,revision))""")
            yield db
    finally:
        db.close()


def latest(db):
    return {
        k: json.loads(body)
        for k, body in db.execute("SELECT id,body FROM decisions ORDER BY revision")
    }


def save(db, d, split):
    db.execute("BEGIN IMMEDIATE")
    current = db.execute(
        "SELECT coalesce(max(revision),0) FROM decisions WHERE id=?", (d.id,)
    ).fetchone()[0]
    if current != d.revision or (current and split == "test"):
        raise ValueError("Review already changed. Refresh.")
    item = d.model_dump() | dict(revision=current + 1)
    db.execute(
        "INSERT INTO decisions(id,revision,split,body) VALUES(?,?,?,?)",
        (d.id, current + 1, split, json.dumps(item, sort_keys=True)),
    )
    return item


def snapshot(rows, labels, root=ROOT):
    records = [rows[k] | labels[k] for k in sorted(labels)]
    text = "".join(
        json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in records
    )
    version = digest(text)
    folder = root / "versions"
    folder.mkdir(exist_ok=True)
    file = folder / (version + ".jsonl")
    if not file.exists():
        with file.open("x") as f:
            f.write(text)
    return version
