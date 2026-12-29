import json
import joblib
import sklearn
from sklearn.metrics import multilabel_confusion_matrix, precision_score, recall_score
from sklearn.model_selection import KFold
from sklearn.calibration import CalibratedClassifierCV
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


def confidence_review(train, pending):
    """Use only human training examples for the optional disagreement check."""
    human = [r for r in train if r.get("source") == "human"]
    if len(human) < 60 or not pending:
        return {}
    labels = [
        k
        for k in RULES
        if 10 <= sum(k in r["aspects"] for r in human) <= len(human) - 10
    ]
    if len(labels) < 2:
        return {}
    y = np.array([[int(k in r["aspects"]) for k in labels] for r in human])
    estimator = make_pipeline(
        TfidfVectorizer(ngram_range=(1, 2)), LogisticRegression(max_iter=500)
    )
    model = OneVsRestClassifier(
        CalibratedClassifierCV(estimator, method="sigmoid", cv=3)
    )
    model.fit([r["complaint"] for r in human], y)
    scores = model.predict_proba([r["complaint"] for r in pending])
    # Only demote provisional matches. Never promote unsupported labels.
    return {
        r["id"]: float(
            min(p if k in r["aspects"] else 1 - p for k, p in zip(labels, probs))
        )
        for r, probs in zip(pending, scores)
        if set(r["aspects"]) <= set(labels)
    }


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
    report["selected"] = {}
    report["sklearn"] = sklearn.__version__
    report["pipeline"] = "v2"
    human = np.array([i for i, r in enumerate(tr) if r.get("source") != "provisional"])
    x = np.array([r["complaint"] for r in tr], dtype=object)
    for task in ["category", "aspect_sentiment"]:

        def targets(r):
            return [
                k if task == "category" else k + "=" + v
                for k, v in r["aspects"].items()
            ]

        labels = sorted({l for r in tr for l in targets(r)})
        if len(labels) < 2:
            raise ValueError("Need multiple training categories")
        enc = MultiLabelBinarizer(classes=labels)
        y = enc.fit_transform(map(targets, tr))
        # Select using out-of-fold predictions on human training labels only.
        # Never select a winner from the final blind scores.
        kinds = ["word", "character"]
        validation = {}
        if len(human) >= 10 and len({a for i in human for a in targets(tr[i])}) >= 2:
            for kind in kinds:
                oof = np.zeros_like(y)
                for _, val in KFold(3, shuffle=True, random_state=42).split(human):
                    held = human[val]
                    fit = np.setdiff1d(np.arange(len(tr)), held)
                    candidate = classifier(kind).fit(x[fit], y[fit])
                    oof[held] = candidate.predict(x[held])
                validation[kind] = float(
                    f1_score(y[human], oof[human], average="micro", zero_division=0)
                )
        winner = max(validation, key=validation.get) if validation else None
        report["selected"][task] = {
            "kind": winner,
            "validation_micro_f1": validation,
            "human_rows": len(human),
        }
        # Unseen blind categories count as missed predictions, never training features.
        names = labels + sorted({a for r in te for a in targets(r)} - set(labels))
        test = MultiLabelBinarizer(classes=names).fit_transform(map(targets, te))
        report[task] = {}
        for kind in kinds:
            model = classifier(kind).fit(x, y)
            pred = np.pad(
                model.predict([r["complaint"] for r in te]),
                ((0, 0), (0, len(names) - len(labels))),
            )
            if kind == winner:
                path = root / "versions" / f"{version}.v2.{task}.joblib"
                joblib.dump(
                    dict(version=version, labels=labels, kind=kind, model=model),
                    path,
                    compress=3,
                )
                report["selected"][task]["artifact"] = path.name
            report[task][kind] = {
                "micro_f1": float(
                    f1_score(test, pred, average="micro", zero_division=0)
                ),
                "macro_f1": float(
                    f1_score(test, pred, average="macro", zero_division=0)
                ),
                "precision": float(
                    precision_score(test, pred, average="micro", zero_division=0)
                ),
                "recall": float(
                    recall_score(test, pred, average="micro", zero_division=0)
                ),
                "confusion": dict(
                    zip(names, multilabel_confusion_matrix(test, pred).tolist())
                ),
                "details": classification_report(
                    test, pred, target_names=names, output_dict=True, zero_division=0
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
