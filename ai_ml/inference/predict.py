"""Command-line inference using exactly the backend code path.

    python ai_ml/inference/predict.py --image demo_assets/pothole_1.jpg --text "Pothole causing huge traffic"
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from PIL import Image  # noqa: E402

from app.ml.fusion import decide  # noqa: E402
from app.ml.image import classify_image  # noqa: E402
from app.ml.nlp import classify_text  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--image", required=True); ap.add_argument("--text")
a = ap.parse_args()
img, txt = classify_image(Image.open(a.image)), classify_text(a.text)
print(json.dumps({"image": {k: img.get(k) for k in ("category", "confidence", "status", "explanation", "model_version")},
                  "text": {k: txt.get(k) for k in ("category", "confidence", "status", "explanation")},
                  "final": decide(img, txt)}, indent=2, ensure_ascii=False))
