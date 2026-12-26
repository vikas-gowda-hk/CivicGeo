"""Complaint-text classifier.

Model: TF-IDF (word 1-2 grams + char 2-5 grams, which also covers Kannada script)
+ calibrated logistic regression, trained by ai_ml/training/train_nlp.py.

Cause-vs-consequence handling: "pothole causing traffic" must resolve to the
cause (pothole), not the consequence (traffic). We split the sentence on causal
connectives and weight the *cause* clause more heavily than the full text.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np

from ..config import settings

# connective -> which side holds the cause
_FORWARD = r"(?:is\s+|are\s+|was\s+)?(?:causing|causes|caused|leading to|leads to|resulting in|results in|creating|creates|making|blocking)"
_BACKWARD = r"(?:because of|due to|caused by|owing to|from the|ಇಂದ|ಯಿಂದ|ದಿಂದ)"


def cause_clause(text: str) -> str | None:
    t = text.strip()
    m = re.search(rf"^(.*?)\s+{_FORWARD}\s+(.*)$", t, flags=re.I)
    if m and len(m.group(1).split()) >= 1:
        return m.group(1)
    m = re.search(rf"^(.*?)\s*{_BACKWARD}\s*(.*)$", t, flags=re.I)
    if m and m.group(2).strip():
        # Kannada suffix "-ಇಂದ/ಯಿಂದ" attaches to the cause word on the left
        if re.search(r"(ಇಂದ|ಯಿಂದ|ದಿಂದ)", m.group(0)):
            return m.group(1) or None
        return m.group(2)
    return None


class TextClassifier:
    def __init__(self, path: Path):
        bundle = joblib.load(path)
        self.pipeline = bundle["pipeline"]
        self.classes: list[str] = list(self.pipeline.classes_)
        self.version: str = bundle.get("version", path.stem)
        self.metrics: dict = bundle.get("metrics", {})

    def _proba(self, text: str) -> np.ndarray:
        return self.pipeline.predict_proba([text])[0]

    def predict(self, text: str) -> dict:
        full = self._proba(text)
        cause = cause_clause(text)
        if cause:
            p = 0.35 * full + 0.65 * self._proba(cause)
            how = f"cause clause '{cause}' weighted over full text"
        else:
            p, how = full, "full text"
        i = int(np.argmax(p))
        return {"category": self.classes[i], "confidence": float(p[i]),
                "probabilities": {c: round(float(v), 4) for c, v in zip(self.classes, p)},
                "model_version": self.version, "explanation": how, "status": "ok"}


@lru_cache(maxsize=1)
def get_text_classifier() -> TextClassifier | None:
    p = settings.nlp_model_path
    return TextClassifier(p) if p.exists() else None


def classify_text(text: str | None) -> dict:
    if not text or not text.strip():
        return {"category": None, "confidence": None, "probabilities": {}, "status": "no_text",
                "model_version": None, "explanation": "No description supplied"}
    clf = get_text_classifier()
    if clf is None:
        return {"category": None, "confidence": None, "probabilities": {}, "status": "model_unavailable",
                "model_version": None, "explanation": "NLP model file not found; run ai_ml/training/train_nlp.py"}
    return clf.predict(text)
