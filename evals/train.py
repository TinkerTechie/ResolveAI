"""Train on approved, independently labeled, chronological customer splits."""

from collections import Counter
import argparse, csv, hashlib, json
from pathlib import Path
from sklearn.metrics import classification_report
from app.classifier import clean, fit
from app.guard import unsafe


def prepare(path):
    groups = {}
    texts = {}
    rows = {"train": [], "test": []}
    for i, row in enumerate(csv.DictReader(path.open(encoding="utf-8-sig")), 2):
        label, group, split, text = [
            row[k].strip() for k in ("label", "buyer_group", "split", "complaint")
        ]
        text = clean(text)
        if (
            not group
            or not 1 <= len(text) <= 2000
            or label not in ("wrong", "missing", "damaged", "other")
            or split not in rows
            or "[private]" in text
            or unsafe(text)
        ):
            raise ValueError(f"Review input row {i}")
        if groups.setdefault(group, split) != split or texts.get(
            text, (split, label)
        ) != (split, label):
            raise ValueError(f"Cross-split leak or conflicting label at row {i}")
        if text not in texts:
            rows[split].append((label, text))
        texts[text] = (split, label)
    for split, n in (("train", 4), ("test", 1)):
        counts = Counter(y for y, x in rows[split])
        if len(counts) != 4 or min(counts.values()) < n:
            raise ValueError(f"Need {n} unique examples per class in {split}")
    return rows


def main():
    p = argparse.ArgumentParser()
    p.add_argument("csv", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    rows = prepare(a.csv)
    y, x = zip(*rows["test"])
    report = {
        "sha256": hashlib.sha256(a.csv.read_bytes()).hexdigest(),
        "train": len(rows["train"]),
        "test": len(x),
    }
    for kind in ["word", "character"]:
        model = fit(rows["train"], kind)
        report[kind] = classification_report(
            y, model.predict(x), output_dict=True, zero_division=0
        )
    a.out.mkdir(parents=True, exist_ok=False, mode=0o700)
    (a.out / "complaints.tsv").write_text(
        "".join(f"{l}\t{s}\n" for l, s in rows["train"])
    )
    (a.out / "metrics.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
