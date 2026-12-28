import csv
import pytest
from evals.train import prepare
from app.classifier import fit


def test_split(tmp_path):
    path = tmp_path / "labels.csv"
    with path.open("w") as f:
        w = csv.writer(f)
        w.writerow(["buyer_group", "split", "label", "complaint"])
        for label in ["wrong", "damaged", "missing", "other"]:
            for i in range(5):
                w.writerow(
                    [
                        str(i),
                        "test" if i == 4 else "train",
                        label,
                        f"example {label} {i}",
                    ]
                )
    data = prepare(path)
    assert len(data["test"]) == 4
    assert fit(data["train"], "character").predict_proba(["wrong"]).shape == (1, 4)
    with path.open("a") as f:
        f.write("0,test,other,new case\n")
    with pytest.raises(ValueError, match="Cross-split"):
        prepare(path)
