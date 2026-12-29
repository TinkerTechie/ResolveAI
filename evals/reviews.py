"""Rebuild an unlabeled review pool. Does not modify live training or tickets."""

import argparse, csv, hashlib, io, json, re, zipfile
from collections import Counter
from pathlib import Path
from urllib.request import urlopen
from app.guard import normalize, unsafe, redact

SOURCES = [
    (
        "naushads/flipkart-reviews",
        3,
        "flipkart_reviews_dataset.csv",
        "680209deca5933169962ec0219c22460c878e53e503affb6501f61244e0f1a6c",
    ),
    (
        "kabirnagpal/flipkart-customer-review-and-rating",
        3,
        "data.csv",
        "183a3991bd5cbf37c90e383a31362adec2d5283b0ecd45c7275f4643f89c1df7",
    ),
    (
        "harishedison/flipkart-reviews-sentiment-analysis",
        1,
        "flipkart.csv",
        "429f6605d0f44c38a1a53ecc1a039cad08d96d8574a32ea4fc4070d4ad6a5780",
    ),
]
ROOT = Path("private/reviews-v1")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def read(source, folder):
    slug, v, member, expected = source
    archive = folder / (slug.split("/")[0] + ".zip")
    if archive.exists():
        blob = archive.read_bytes()
    else:
        with urlopen(
            f"https://www.kaggle.com/api/v1/datasets/download/{slug}?datasetVersionNumber={v}",
            timeout=90,
        ) as res:
            blob = res.read(8000001)
    if len(blob) > 8000000 or not zipfile.is_zipfile(io.BytesIO(blob)):
        raise ValueError(f"Download {slug} v{v} manually to {archive}")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        if z.getinfo(member).file_size > 5000000:
            raise ValueError("Unexpected size")
        raw = z.read(member)
    if sha(raw) != expected:
        raise ValueError(f"Source changed: {slug}. Review before updating checksum.")
    if not archive.exists():
        archive.write_bytes(blob)
    return csv.DictReader(io.StringIO(raw.decode("utf-8-sig", errors="replace")))


def clean(raw):
    text = " ".join(normalize(raw).split())
    text = re.sub(r"(?i)\s*read more\s*$", "", text).strip()
    if not 10 <= len(text) <= 2000 or "�" in text or not text.isprintable():
        return "", "quality"
    if (
        text.startswith(("=", "+", "-", "@"))
        or redact(text) != text
        or unsafe(text)
        or re.search(r"@|\bwww\.|\d{6}", text)
    ):
        return "", "restricted"
    return text, ""


def hint(text):
    if re.search("[ऀ-ॿ]", text):
        return "devanagari"
    if re.search(
        r"(?i)\b(hai|hain|bahut|bohot|acha|accha|achha|nahi|nhi|kharab|toota|bekar|paisa|bhai|mila|aaya)\b",
        text,
    ):
        return "possible_hinglish"
    return "unclassified"


def build(folder):
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if (folder / "queue.csv").exists():
        raise FileExistsError(
            "Preserve your annotations. Move the existing queue before rebuilding."
        )
    counts = Counter()
    pool = {}
    for source in SOURCES:
        for row in read(source, folder):
            counts["raw"] += 1
            text, reason = clean(row.get("review") or row.get("Review") or "")
            if reason:
                counts[reason] += 1
                continue
            ident = sha(re.sub(r"[\W_]+", "", text.casefold()).encode())
            if ident in pool:
                counts["duplicate"] += 1
                continue
            rating = int(row.get("rating") or row.get("Rating"))
            pool[ident] = dict(
                id=ident,
                source=source[0],
                rating=rating,
                hint=hint(text),
                complaint=text,
            )
    rows = sorted(pool.values(), key=lambda r: r["id"])
    low = [r for r in rows if r["rating"] <= 2]
    likely = re.compile(
        r"damag|broken|broke|crack|defect|leak|missing|empty|wrong|different|instead|not received|never received|not delivered",
        re.I,
    )
    priority = sorted(
        low,
        key=lambda r: (r["hint"] == "unclassified", not likely.search(r["complaint"])),
    )[:200]
    chosen = {r["id"] for r in priority}
    queue = sorted(
        priority + [r for r in low if r["id"] not in chosen][:100],
        key=lambda r: sha(("queue:" + r["id"]).encode()),
    )
    with (folder / "pool.jsonl").open("w") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    with (folder / "queue.csv").open("x", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["id", "complaint", "label", "language"],
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(queue)
    summary = dict(
        counts,
        unique=len(rows),
        low_rating=len(low),
        queue=len(queue),
        hints=Counter(r["hint"] for r in rows),
        queue_hints=Counter(r["hint"] for r in queue),
        retained_by_source=Counter(r["source"] for r in rows),
    )
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(summary)


def check(folder):
    pool = {
        r["id"]: r["complaint"]
        for r in map(json.loads, (folder / "pool.jsonl").read_text().splitlines())
    }
    labels = Counter()
    seen = set()
    with (folder / "queue.csv").open(encoding="utf-8-sig") as f:
        for i, row in enumerate(csv.DictReader(f), 2):
            k = row["id"]
            if (
                k in seen
                or k not in pool
                or pool[k] != row["complaint"]
                or row["language"] not in {"en", "hi", "hinglish", "other", "unclear"}
                or row["label"]
                not in {"damaged", "missing", "wrong", "other", "exclude"}
            ):
                raise ValueError(f"Review annotation row {i}")
            labels[row["label"]] += 1
            seen.add(k)
    if len(seen) != 300:
        raise ValueError("Expected 300 rows")
    print(labels)


def audit_hf():
    repo = (
        "karanverma19/Multilingual_Customer_Support_Intent_Dataset_for_Indian_Contexts"
    )
    revision = "313684a98b70e4ed6e531678e41dfcd12f3cd145"
    url = f"https://huggingface.co/datasets/{repo}/resolve/{revision}/multilingual_customer_support_intent_dataset.csv"
    with urlopen(url, timeout=60) as res:
        raw = res.read(1000000)
    if sha(raw) != "7c1806a92c56cfe634d38dc8ce2e1810003f3d166f12f53cfc7b8063cde132be":
        raise ValueError("Unexpected HF file")
    print(Counter(r["category"] for r in csv.DictReader(io.StringIO(raw.decode()))))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--check", action="store_true")
    p.add_argument("--audit-hf", action="store_true")
    args = p.parse_args()
    if args.audit_hf:
        audit_hf()
    else:
        (check if args.check else build)(ROOT)
