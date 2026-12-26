"""Train + evaluate the complaint-text classifier.

    python ai_ml/training/train_nlp.py --train ai_ml/datasets/nlp/seed_train.csv \
        --test ai_ml/datasets/nlp/seed_test.csv --out backend/model_store/nlp_classifier.joblib

Writes the model bundle and ai_ml/reports/nlp_evaluation.json. Metrics are
computed on the held-out test file only (no overlap with training rows is
enforced). NOTE: the bundled seed corpus was hand-written for bootstrapping;
replace/extend it with real, labelled citizen complaints before reporting
real-world accuracy.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import FeatureUnion, Pipeline

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.ml.nlp import cause_clause  # noqa: E402


def load(p):
    rows = list(csv.DictReader(open(p, encoding="utf-8")))
    return [r["text"].strip() for r in rows], [r["label"].strip() for r in rows]


def build():
    feats = FeatureUnion([
        ("word", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), lowercase=True, sublinear_tf=True, min_df=1)),
        ("char", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), lowercase=True, sublinear_tf=True, min_df=1)),
    ])
    clf = CalibratedClassifierCV(LogisticRegression(C=8.0, max_iter=3000, class_weight="balanced"), cv=3,
                                 method="sigmoid")
    return Pipeline([("features", feats), ("clf", clf)])


def predict_with_cause(pipe, texts):
    out = []
    for t in texts:
        p = pipe.predict_proba([t])[0]
        c = cause_clause(t)
        if c:
            p = 0.35 * p + 0.65 * pipe.predict_proba([c])[0]
        out.append(pipe.classes_[int(np.argmax(p))])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", default=ROOT / "ai_ml/datasets/nlp/seed_train.csv")
    ap.add_argument("--test", default=ROOT / "ai_ml/datasets/nlp/seed_test.csv")
    ap.add_argument("--out", default=ROOT / "backend/model_store/nlp_classifier.joblib")
    ap.add_argument("--report", default=ROOT / "ai_ml/reports/nlp_evaluation.json")
    a = ap.parse_args()

    Xtr, ytr = load(a.train)
    Xte, yte = load(a.test)
    overlap = {x.lower() for x in Xtr} & {x.lower() for x in Xte}
    if overlap:
        raise SystemExit(f"Train/test leakage: {sorted(overlap)[:5]}")

    pipe = build()
    cv = cross_val_score(build(), Xtr, ytr, cv=StratifiedKFold(3, shuffle=True, random_state=42), scoring="f1_macro")
    pipe.fit(Xtr, ytr)
    pred = predict_with_cause(pipe, Xte)
    labels = sorted(set(ytr))
    metrics = {
        "dataset": {"train_file": str(a.train), "test_file": str(a.test), "n_train": len(Xtr), "n_test": len(Xte),
                    "note": "Seed corpus hand-written for bootstrapping (English + Kannada). Not real citizen data."},
        "cv_macro_f1_train_3fold": round(float(cv.mean()), 4),
        "test_accuracy": round(accuracy_score(yte, pred), 4),
        "test_macro_f1": round(f1_score(yte, pred, average="macro", labels=labels, zero_division=0), 4),
        "per_class": classification_report(yte, pred, labels=labels, output_dict=True, zero_division=0),
        "confusion_matrix": {"labels": labels, "matrix": confusion_matrix(yte, pred, labels=labels).tolist()},
        "errors": [{"text": t, "true": y, "pred": p} for t, y, p in zip(Xte, yte, pred) if y != p],
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    version = f"nlp-tfidf-lr-{datetime.now():%Y%m%d%H%M}"
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"pipeline": pipe, "version": version,
                 "metrics": {k: metrics[k] for k in ("test_accuracy", "test_macro_f1", "dataset")}}, a.out)
    Path(a.report).parent.mkdir(parents=True, exist_ok=True)
    Path(a.report).write_text(json.dumps({"version": version, **metrics}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"version": version, "cv_macro_f1": metrics["cv_macro_f1_train_3fold"],
                      "test_accuracy": metrics["test_accuracy"], "test_macro_f1": metrics["test_macro_f1"],
                      "errors": metrics["errors"]}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
