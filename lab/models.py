import json
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC
from sklearn.metrics import f1_score, classification_report
from sklearn.multiclass import OneVsRestClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import MultiLabelBinarizer
from .data import RULES, ROOT, digest, key


def classifier(kind):
    vec = (
        TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), max_features=40000)
        if kind == "character"
        else TfidfVectorizer(ngram_range=(1, 2))
    )
    base = (
        LinearSVC(random_state=42, class_weight="balanced")
        if kind == "character"
        else LogisticRegression(max_iter=500, class_weight="balanced")
    )
    return make_pipeline(vec, OneVsRestClassifier(base))


def rank(train, pending):
    if len(train) < 20 or not pending:
        return {}
    labels = [
        l for l in RULES if 3 <= sum(l in r["aspects"] for r in train) <= len(train) - 3
    ]
    if len(labels) < 2:
        return {}
    y = np.array([[int(l in r["aspects"]) for l in labels] for r in train])
    model = classifier("word").fit([r["complaint"] for r in train], y)
    scores = model.predict_proba([r["complaint"] for r in pending])
    return {r["id"]: float(np.min(abs(p - 0.5))) for r, p in zip(pending, scores)}


def benchmark(version, root=None):
    root = root or ROOT
    if len(version) != 64 or not all(c in "0123456789abcdef" for c in version):
        raise ValueError("Invalid version")
    text = (root / "versions" / (version + ".jsonl")).read_text()
    if digest(text) != version:
        raise ValueError("Snapshot has changed")
    rows = [r for r in map(json.loads, text.splitlines()) if not r["exclude"]]
    tr, te = ([r for r in rows if r["split"] == s] for s in ("train", "test"))
    if any(r.get("source", "human") != "human" for r in te):
        raise ValueError("Blind evaluation requires human decisions")
    if len(tr) < 20 or len(te) < 10:
        raise ValueError("Label at least 20 training and 10 blind reviews")
    if {key(r["complaint"]) for r in tr} & {key(r["complaint"]) for r in te}:
        raise ValueError("Overlapping text")
    report = {
        "version": version,
        "train": len(tr),
        "test": len(te),
        "provisional": sum(r.get("source") == "provisional" for r in tr),
    }
    for task in ["category", "aspect_sentiment"]:

        def targets(r):
            return [
                k if task == "category" else k + "=" + v
                for k, v in r["aspects"].items()
            ]

        labels = sorted({l for r in rows for l in targets(r)})
        if len(labels) < 2:
            raise ValueError("Need multiple categories")
        enc = MultiLabelBinarizer(classes=labels)
        y = enc.fit_transform(map(targets, tr))
        test = enc.transform(map(targets, te))
        report[task] = {}
        for kind in ["word", "character"]:
            model = classifier(kind).fit([r["complaint"] for r in tr], y)
            pred = model.predict([r["complaint"] for r in te])
            report[task][kind] = {
                "micro_f1": f1_score(test, pred, average="micro", zero_division=0),
                "macro_f1": f1_score(test, pred, average="macro", zero_division=0),
                "details": classification_report(
                    test, pred, target_names=labels, output_dict=True, zero_division=0
                ),
            }
    return report


if __name__ == "__main__":
    import sys

    result = benchmark(sys.argv[1])
    path = ROOT / "versions" / (sys.argv[1] + ".metrics.json")
    path.write_text(json.dumps(result, indent=2))
    for task in ("category", "aspect_sentiment"):
        for kind, metrics in result[task].items():
            print(task, kind, metrics["micro_f1"], metrics["macro_f1"])
