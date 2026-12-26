"""Image classifier inference (ONNX Runtime, CPU).

The model is trained with ai_ml/training/train_image.py (PyTorch, ideally on a
Colab GPU) and exported to ONNX together with a JSON metadata file that holds
the class order, input size, normalisation and the temperature used for
calibration. The backend never invents a prediction: if no trained model is
installed it returns status="model_unavailable" and the complaint goes to review.

Unknown-image rejection uses three independent signals:
  1. the explicit "unknown" class (trained on unrelated images),
  2. max calibrated softmax below image_reject_threshold,
  3. basic image sanity checks (too small / near-uniform pixels).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from ..config import settings


def sanity_check(img: Image.Image) -> str | None:
    if min(img.size) < 64:
        return "Image is too small to analyse (min 64px)"
    g = np.asarray(img.convert("L").resize((64, 64)), dtype=np.float32)
    if g.std() < 4.0:
        return "Image is nearly blank / uniform"
    return None


class ImageClassifier:
    def __init__(self, model_path: Path, meta_path: Path):
        import onnxruntime as ort
        self.meta = json.loads(meta_path.read_text())
        self.classes: list[str] = self.meta["classes"]
        self.size: int = int(self.meta.get("input_size", 224))
        self.mean = np.array(self.meta.get("mean", [0.485, 0.456, 0.406]), dtype=np.float32)
        self.std = np.array(self.meta.get("std", [0.229, 0.224, 0.225]), dtype=np.float32)
        self.temperature = float(self.meta.get("temperature", 1.0))
        self.version = self.meta.get("version", model_path.stem)
        self.session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name

    def preprocess(self, img: Image.Image) -> np.ndarray:
        img = ImageOps.exif_transpose(img).convert("RGB")
        # resize shorter side to size*1.14 then centre crop (matches eval transform)
        s = int(round(self.size * 256 / 224))
        w, h = img.size
        r = s / min(w, h)
        img = img.resize((max(1, round(w * r)), max(1, round(h * r))), Image.BILINEAR)
        w, h = img.size
        l, t = (w - self.size) // 2, (h - self.size) // 2
        img = img.crop((l, t, l + self.size, t + self.size))
        x = (np.asarray(img, dtype=np.float32) / 255.0 - self.mean) / self.std
        return x.transpose(2, 0, 1)[None].astype(np.float32)

    def predict(self, img: Image.Image) -> dict:
        logits = self.session.run(None, {self.input_name: self.preprocess(img)})[0][0]
        z = logits / self.temperature
        p = np.exp(z - z.max()); p /= p.sum()
        order = np.argsort(-p)
        top = self.classes[order[0]]
        conf = float(p[order[0]])
        top3 = [{"category": self.classes[i], "confidence": round(float(p[i]), 4)} for i in order[:3]]
        return {"category": top, "confidence": conf, "top3": top3,
                "probabilities": {c: round(float(v), 4) for c, v in zip(self.classes, p)},
                "model_version": self.version, "status": "ok"}


@lru_cache(maxsize=1)
def get_image_classifier() -> ImageClassifier | None:
    if settings.image_model_path.exists() and settings.image_model_meta.exists():
        return ImageClassifier(settings.image_model_path, settings.image_model_meta)
    return None


def classify_image(img: Image.Image) -> dict:
    problem = sanity_check(img)
    if problem:
        return {"category": "unknown", "confidence": None, "probabilities": {}, "status": "rejected",
                "model_version": None, "explanation": problem}
    clf = get_image_classifier()
    if clf is None:
        return {"category": None, "confidence": None, "probabilities": {}, "status": "model_unavailable",
                "model_version": None,
                "explanation": "No trained image model installed in backend/model_store (see docs/MODEL_TRAINING.md)"}
    r = clf.predict(img)
    if r["category"] == "unknown":
        r.update(status="rejected", explanation="Model classified the photo as unrelated to civic issues")
    elif r["confidence"] < settings.image_reject_threshold:
        r.update(status="rejected", explanation=(
            f"Top confidence {r['confidence']:.2f} below rejection threshold {settings.image_reject_threshold}"))
    else:
        r["explanation"] = f"Top class {r['category']} at {r['confidence']:.2f}"
    return r
