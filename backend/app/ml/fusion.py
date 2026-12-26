"""Multimodal decision engine: combines image + text predictions.

Decisions:
  auto    -> category is trusted; routing engine may auto-assign
  review  -> admin must confirm category (disagreement / low confidence / no model)
  clarify -> ask citizen to clarify (image and description disagree strongly)
  reject  -> photo unrelated to civic issues; ask for a relevant photo

Text alone never auto-assigns: the image classifier must independently agree.
Thresholds come from settings and should be tuned on validation data with
ai_ml/evaluation/tune_thresholds.py.
"""
from __future__ import annotations

from ..config import settings

# visually / semantically adjacent categories that should not be treated as conflicts
RELATED = {frozenset(p) for p in [("pothole", "damaged_road"), ("flooding", "sewage_overflow"),
                                   ("streetlight", "electrical"), ("damaged_road", "public_infrastructure")]}


def _related(a: str | None, b: str | None) -> bool:
    return bool(a and b) and (a == b or frozenset((a, b)) in RELATED)


def _poe(pi: dict, pt: dict, wi=0.7, wt=0.3) -> dict:
    """Weighted product-of-experts over the shared label space."""
    keys = set(pi) & set(pt)
    if not keys:
        return {}
    raw = {k: (max(pi[k], 1e-6) ** wi) * (max(pt[k], 1e-6) ** wt) for k in keys}
    s = sum(raw.values())
    return {k: v / s for k, v in raw.items()}


def decide(img: dict, txt: dict) -> dict:
    ia, ta = settings.image_accept_threshold, settings.text_accept_threshold
    ic, iconf = img.get("category"), img.get("confidence")
    tc, tconf = txt.get("category"), txt.get("confidence")
    text_ok = txt.get("status") == "ok"
    text_strong = text_ok and (tconf or 0) >= ta

    def out(decision, category, confidence, reason):
        return {"decision": decision, "category": category,
                "confidence": None if confidence is None else round(float(confidence), 4), "reason": reason}

    if img.get("status") == "rejected":
        return out("reject", "unknown", iconf, f"Photo rejected: {img.get('explanation')}. Please upload a clear photo of the issue.")

    if img.get("status") == "model_unavailable":
        suggestion = tc if text_strong and tc != "unknown" else None
        return out("review", suggestion, tconf if suggestion else None,
                   "Image model unavailable, so the photo could not be verified; text alone is not enough "
                   "to auto-assign. Sent to admin review" + (f" (text suggests {tc})." if suggestion else "."))

    fused = _poe(img.get("probabilities", {}), txt.get("probabilities", {})) if text_ok else {}
    fused_conf = fused.get(ic, iconf) if fused else iconf

    if iconf is not None and iconf >= ia:
        if not text_ok:
            return out("auto", ic, iconf, f"Clear photo of {ic} ({iconf:.2f}); no description to cross-check.")
        if _related(ic, tc):
            note = "agree" if ic == tc else f"are compatible ({tc} ~ {ic})"
            return out("auto", ic, fused_conf, f"Image ({ic} {iconf:.2f}) and description {note}.")
        if tc == "unknown" and text_strong:
            return out("clarify", ic, iconf, f"Photo shows {ic} but the description does not describe a civic "
                                              "issue. Asked citizen to clarify; admin review.")
        if text_strong:
            return out("clarify", ic, iconf, f"Conflict: image says {ic} ({iconf:.2f}) but description says "
                                              f"{tc} ({tconf:.2f}). Clarification / admin review required.")
        return out("auto", ic, iconf, f"Clear photo of {ic} ({iconf:.2f}); description was ambiguous "
                                       f"(text {tc} {tconf:.2f} < {ta}).")

    # image is plausible but below the auto threshold
    if text_strong and _related(ic, tc) and fused_conf is not None and fused_conf >= ia:
        return out("auto", ic, fused_conf, f"Image ({ic} {iconf:.2f}) below threshold but description agrees; "
                                            f"fused confidence {fused_conf:.2f}.")
    return out("review", ic, iconf, f"Low image confidence ({ic} {iconf:.2f} < {ia}); admin review.")
