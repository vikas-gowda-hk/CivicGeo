"""Independently evaluate an exported ONNX model on a folder of labelled photos
(<dir>/<category>/*.jpg) using exactly the backend inference code path
(including blank-image checks and the rejection threshold).

    # held-out test split of the training data
    python ai_ml/evaluation/evaluate_onnx.py --data ai_ml/datasets/processed/test --out ai_ml/reports/onnx_test_eval.json
    # YOUR genuine photographs (never used in training) - the number that matters for real use
    python ai_ml/evaluation/evaluate_onnx.py --data /content/drive/MyDrive/CivicGeo/genuine_test --out ai_ml/reports/genuine_eval.json

Writes JSON metrics + a per-image CSV (file, true, predicted, confidence, rejected).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.ml.image import ImageClassifier, sanity_check  # noqa: E402

EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", type=Path, default=ROOT / "backend/model_store/image_classifier.onnx")
    ap.add_argument("--data", type=Path, default=ROOT / "ai_ml/datasets/processed/test")
    ap.add_argument("--out", type=Path, default=ROOT / "ai_ml/reports/onnx_test_eval.json")
    ap.add_argument("--reject-threshold", type=float, default=0.45)
    a = ap.parse_args()
    clf = ImageClassifier(a.model, a.model.with_suffix(".json"))
    rows, times = [], []
    for d in sorted(x for x in a.data.iterdir() if x.is_dir()):
        if d.name not in clf.classes:
            print(f"skip folder '{d.name}': not a model class"); continue
        for f in sorted(p for p in d.rglob("*") if p.suffix.lower() in EXT):
            img = Image.open(f)
            t = time.perf_counter()
            bad = sanity_check(img)
            r = {"category": "unknown", "confidence": 0.0} if bad else clf.predict(img)
            times.append(time.perf_counter() - t)
            rejected = bool(bad) or r["category"] == "unknown" or r["confidence"] < a.reject_threshold
            rows.append({"file": str(f.relative_to(a.data)), "true": d.name, "pred": r["category"],
                         "confidence": round(float(r["confidence"]), 4), "rejected": rejected})
    if not rows:
        raise SystemExit("No images found")
    y = [r["true"] for r in rows]; p = [r["pred"] for r in rows]
    labels = [c for c in clf.classes if c in set(y) | set(p)]
    civic = [r for r in rows if r["true"] != "unknown"]
    unk = [r for r in rows if r["true"] == "unknown"]
    accepted = [r for r in civic if not r["rejected"]]
    rep = {"model_version": clf.version, "data": str(a.data), "n": len(rows), "reject_threshold": a.reject_threshold,
           "accuracy": accuracy_score(y, p), "macro_f1": f1_score(y, p, average="macro", labels=labels, zero_division=0),
           "per_class": classification_report(y, p, labels=labels, output_dict=True, zero_division=0),
           "confusion_matrix": {"labels": labels, "matrix": confusion_matrix(y, p, labels=labels).tolist()},
           "unknown_rejection_recall": (sum(r["rejected"] for r in unk) / len(unk)) if unk else None,
           "civic_false_rejection_rate": (sum(r["rejected"] for r in civic) / len(civic)) if civic else None,
           "civic_accuracy_when_accepted": (sum(r["pred"] == r["true"] for r in accepted) / len(accepted)) if accepted else None,
           "latency_ms": {"mean": 1000 * float(np.mean(times)), "p95": 1000 * float(np.percentile(times, 95))}}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(rep, indent=2))
    with open(a.out.with_suffix(".csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(json.dumps({k: rep[k] for k in ("model_version", "n", "accuracy", "macro_f1", "unknown_rejection_recall",
                                          "civic_false_rejection_rate", "civic_accuracy_when_accepted", "latency_ms")}, indent=2))
    print("\nPer class (precision / recall / f1 / n):")
    for c in labels:
        m = rep["per_class"][c]
        print(f"  {c:24s} {m['precision']:.3f}  {m['recall']:.3f}  {m['f1-score']:.3f}  {int(m['support'])}")
    wrong = [r for r in rows if r["pred"] != r["true"]]
    if wrong:
        print(f"\n{len(wrong)} mistakes (see {a.out.with_suffix('.csv').name}), first 10:")
        for r in wrong[:10]:
            print(f"  {r['file']}: predicted {r['pred']} ({r['confidence']})")


if __name__ == "__main__":
    main()
