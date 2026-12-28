"""Handwritten smoke set. Do not extrapolate to live users."""

from sklearn.metrics import accuracy_score, f1_score
from app.classifier import clean, train, classify

examples = {
    "damaged": [
        "parcel is broken",
        "glass arrived cracked",
        "दूध का पैकेट फटा है",
        "फोन टूटा हुआ था",
        "bhai packet phata hua aaya",
        "mera dabba tut gya",
    ],
    "missing": [
        "charger is missing",
        "received an empty bag",
        "बैग में चावल नहीं मिला",
        "एक सामान गायब था",
        "mera item nhi mila",
        "dabba khali nikla",
    ],
    "wrong": [
        "you sent the wrong size",
        "this product is different",
        "गलत पैकेट आया",
        "चीनी की जगह नमक मिला",
        "galat product deliver hua",
        "order kisi aur ka hai",
    ],
    "other": [
        "please cancel",
        "help with my refund",
        "ऑर्डर कैसे रद्द करूं",
        "पैसे वापस चाहिए",
        "meri payment ka status",
        "bhai delivery kab hogi",
    ],
}
if __name__ == "__main__":
    rows = [(label, clean(s)) for label, values in examples.items() for s in values]
    y, x = zip(*rows)
    for name in ("word", "character"):
        pred = train(name).predict(x)
        print(
            name,
            "accuracy",
            round(accuracy_score(y, pred), 3),
            "macro F1",
            round(f1_score(y, pred, average="macro"), 3),
        )
    print(
        "Abstentions", sum(i["issue"] == "unknown" for i in classify(x)), "of", len(x)
    )
