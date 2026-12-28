"""Small supervised triage baseline. Has no order or settlement privileges."""

from functools import lru_cache
from pathlib import Path
import re
from .guard import redact, unsafe


def clean(text):
    s = redact(text).casefold()
    s = re.sub(r"\b(nhi|nai|nahin|ni)\b", "nahi", s)
    s = re.sub(r"\b(tuta|tootaa|tutta)\b", "toota", s)
    return " ".join(s.split())


@lru_cache(maxsize=2)
def train(kind="character"):
    import os

    path = (
        Path(os.environ["COMPLAINT_TSV"])
        if os.getenv("COMPLAINT_TSV")
        else Path(__file__).with_name("complaints.tsv")
    )
    return fit([line.split("\t") for line in path.read_text().splitlines()], kind)


def fit(pairs, kind):
    from sklearn.pipeline import make_pipeline
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.svm import LinearSVC
    from sklearn.calibration import CalibratedClassifierCV

    labels, examples = zip(*pairs)
    if kind == "character":
        estimator = CalibratedClassifierCV(
            make_pipeline(
                TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5)),
                LinearSVC(random_state=7),
            ),
            cv=4,
        )
    else:
        estimator = make_pipeline(
            TfidfVectorizer(ngram_range=(1, 2)), LogisticRegression(max_iter=300)
        )
    return estimator.fit([clean(s) for s in examples], labels)


def classify(messages):
    model = train()
    cleaned = [clean(s) for s in messages]
    result = []
    for s, probs in zip(cleaned, model.predict_proba(cleaned)):
        index = probs.argmax()
        issue = str(model.classes_[index])
        score = float(probs[index])
        if (
            unsafe(s)
            or "[private]" in s
            or score < 0.60
            or issue == "other"
            or re.search("not damaged|nothing missing|नहीं टूटा|toota nahi", s)
        ):
            issue = "unknown"
        result.append(dict(issue=issue, score=round(score, 4), model="char-svm-v1"))
    return result
