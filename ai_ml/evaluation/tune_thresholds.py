"""Pick decision thresholds on the VALIDATION split (never test).

For each candidate accept threshold t: coverage = share of civic images with
confidence >= t, and precision = accuracy among those. Chooses the lowest t whose
precision >= --target-precision; and a reject threshold that keeps the false
rejection of civic images <= --max-false-reject.

    python ai_ml/evaluation/tune_thresholds.py --model backend/model_store/image_classifier.onnx \
        --data ai_ml/datasets/processed/val
Prints values to put in .env (CIVICGEO_IMAGE_ACCEPT_THRESHOLD / CIVICGEO_IMAGE_REJECT_THRESHOLD).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.ml.image import ImageClassifier  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", type=Path, default=ROOT / "backend/model_store/image_classifier.onnx")
    ap.add_argument("--data", type=Path, default=ROOT / "ai_ml/datasets/processed/val")
    ap.add_argument("--target-precision", type=float, default=0.98)
    ap.add_argument("--max-false-reject", type=float, default=0.03)
    a = ap.parse_args()
    clf = ImageClassifier(a.model, a.model.with_suffix(".json"))
    y, p, c = [], [], []
    for d in sorted(x for x in a.data.iterdir() if x.is_dir()):
        for f in d.glob("*.jpg"):
            r = clf.predict(Image.open(f)); y.append(d.name); p.append(r["category"]); c.append(r["confidence"])
    y, p, c = map(np.array, (y, p, c))
    civic = y != "unknown"
    table, accept = [], None
    for t in np.arange(0.30, 0.99, 0.01):
        m = civic & (c >= t) & (p != "unknown")
        prec = float((p[m] == y[m]).mean()) if m.any() else 0.0
        cov = float(m.sum() / max(civic.sum(), 1))
        table.append({"t": round(float(t), 2), "precision": round(prec, 4), "coverage": round(cov, 4)})
        if accept is None and prec >= a.target_precision: accept = round(float(t), 2)
    reject = None
    for t in np.arange(0.95, 0.05, -0.01):
        if float(((c < t) | (p == "unknown"))[civic].mean()) <= a.max_false_reject:
            reject = round(float(t), 2); break
    print(json.dumps({"CIVICGEO_IMAGE_ACCEPT_THRESHOLD": accept, "CIVICGEO_IMAGE_REJECT_THRESHOLD": reject,
                      "curve": table[::5]}, indent=2))


if __name__ == "__main__":
    main()
