"""Train, compare and export civic-issue image classifiers.

    python ai_ml/training/train_image.py --data ai_ml/datasets/processed \
        --models mobilenet_v3_large resnet50 efficientnet_b0 convnext_tiny --epochs 30

Per model: transfer learning (ImageNet weights) -> stage 1 head-only warm-up ->
stage 2 full fine-tune with AdamW + cosine LR, label smoothing, class-weighted
loss, train-only augmentation, early stopping on validation macro-F1.
Then temperature scaling on validation logits and ONE evaluation on the
independent test split.

Model selection uses VALIDATION macro-F1 (choosing on test would leak test data
into model selection); the selected model's TEST metrics are what you report.
Outputs under ai_ml/models/<run>/ and ai_ml/reports/<run>/; the selected model is
exported to ONNX + JSON metadata for backend/model_store.
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from sklearn.metrics import (accuracy_score, classification_report, confusion_matrix, f1_score,
                             precision_recall_fscore_support)
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.ml.categories import KEYS  # noqa: E402

MEAN, STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]

ARCHS = {
    "mobilenet_v3_large": (models.mobilenet_v3_large, "MobileNet_V3_Large_Weights", lambda m: m.classifier, 3),
    "resnet50": (models.resnet50, "ResNet50_Weights", None, None),
    "efficientnet_b0": (models.efficientnet_b0, "EfficientNet_B0_Weights", lambda m: m.classifier, 1),
    "efficientnet_v2_s": (models.efficientnet_v2_s, "EfficientNet_V2_S_Weights", lambda m: m.classifier, 1),
    "convnext_tiny": (models.convnext_tiny, "ConvNeXt_Tiny_Weights", lambda m: m.classifier, 2),
}


def build(name: str, n: int, pretrained: bool) -> tuple[nn.Module, list[nn.Parameter]]:
    fn, wname, head_of, idx = ARCHS[name]
    m = fn(weights=getattr(models, wname).DEFAULT if pretrained else None)
    if name == "resnet50":
        m.fc = nn.Sequential(nn.Dropout(0.3), nn.Linear(m.fc.in_features, n)); head = m.fc
    else:
        h = head_of(m); h[idx] = nn.Linear(h[idx].in_features, n); head = h
    return m, list(head.parameters())


def loaders(data: Path, size: int, bs: int, workers: int):
    train_tf = transforms.Compose([
        transforms.RandomResizedCrop(size, scale=(0.6, 1.0)), transforms.RandomHorizontalFlip(),
        transforms.TrivialAugmentWide(), transforms.ColorJitter(0.2, 0.2, 0.2),
        transforms.ToTensor(), transforms.Normalize(MEAN, STD), transforms.RandomErasing(p=0.2)])
    eval_tf = transforms.Compose([transforms.Resize(int(size * 256 / 224)), transforms.CenterCrop(size),
                                  transforms.ToTensor(), transforms.Normalize(MEAN, STD)])
    ds = {s: datasets.ImageFolder(data / s, train_tf if s == "train" else eval_tf) for s in ("train", "val", "test")}
    classes = ds["train"].classes
    for s in ("val", "test"):
        if ds[s].classes != classes:
            raise SystemExit(f"Class folders differ between train and {s}: {ds[s].classes} vs {classes}")
    bad = [c for c in classes if c not in KEYS]
    if bad: raise SystemExit(f"Unknown class folders {bad}; must match app/ml/categories.py")
    dl = {s: DataLoader(d, batch_size=bs, shuffle=(s == "train"), num_workers=workers, pin_memory=True)
          for s, d in ds.items()}
    return dl, classes, ds


@torch.no_grad()
def logits_of(model, dl, dev):
    model.eval(); L, Y = [], []
    for x, y in dl:
        L.append(model(x.to(dev, non_blocking=True)).float().cpu()); Y.append(y)
    return torch.cat(L), torch.cat(Y)


def fit_temperature(logits, y) -> float:
    t = torch.ones(1, requires_grad=True)
    opt = torch.optim.LBFGS([t], lr=0.05, max_iter=200)
    nll = nn.CrossEntropyLoss()
    def step():
        opt.zero_grad(); loss = nll(logits / t.clamp(min=0.05), y); loss.backward(); return loss
    opt.step(step)
    return float(t.clamp(min=0.05).item())


def metrics(y, p, conf, classes, reject_thr):
    labels = list(range(len(classes)))
    pr, rc, f1, sup = precision_recall_fscore_support(y, p, labels=labels, zero_division=0)
    out = {"accuracy": accuracy_score(y, p), "macro_precision": float(pr.mean()), "macro_recall": float(rc.mean()),
           "macro_f1": f1_score(y, p, average="macro", labels=labels, zero_division=0),
           "per_class": classification_report(y, p, labels=labels, target_names=classes, output_dict=True, zero_division=0),
           "confusion_matrix": confusion_matrix(y, p, labels=labels).tolist(), "classes": classes}
    if "unknown" in classes:
        u = classes.index("unknown")
        rejected = (p == u) | (conf < reject_thr)
        is_unk = y == u
        out["unknown_rejection"] = {
            "threshold": reject_thr,
            "unknown_rejection_recall": float(rejected[is_unk].mean()) if is_unk.any() else None,
            "civic_false_rejection_rate": float(rejected[~is_unk].mean()) if (~is_unk).any() else None,
            "civic_accuracy_when_accepted": float((p[~is_unk & ~rejected] == y[~is_unk & ~rejected]).mean())
            if (~is_unk & ~rejected).any() else None}
    return out


def plot(history, cm, classes, outdir: Path):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ep = [h["epoch"] for h in history]
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    ax[0].plot(ep, [h["train_loss"] for h in history], label="train"); ax[0].plot(ep, [h["val_loss"] for h in history], label="val")
    ax[0].set_title("Loss"); ax[0].legend()
    ax[1].plot(ep, [h["train_acc"] for h in history], label="train"); ax[1].plot(ep, [h["val_acc"] for h in history], label="val")
    ax[1].set_title("Accuracy"); ax[1].legend(); fig.tight_layout(); fig.savefig(outdir / "curves.png", dpi=130); plt.close(fig)
    cm = np.array(cm); fig, a = plt.subplots(figsize=(9, 8)); a.imshow(cm, cmap="Blues")
    a.set_xticks(range(len(classes)), classes, rotation=60, ha="right"); a.set_yticks(range(len(classes)), classes)
    for i in range(len(classes)):
        for j in range(len(classes)):
            a.text(j, i, cm[i, j], ha="center", va="center", fontsize=8, color="white" if cm[i, j] > cm.max() / 2 else "black")
    a.set_xlabel("Predicted"); a.set_ylabel("True"); a.set_title("Test confusion matrix")
    fig.tight_layout(); fig.savefig(outdir / "confusion_matrix.png", dpi=130); plt.close(fig)


def train_one(name, a, dl, classes, ds, dev, run_dir):
    out = run_dir / name; out.mkdir(parents=True, exist_ok=True)
    model, head_params = build(name, len(classes), a.pretrained)
    model.to(dev)
    counts = Counter(ds["train"].targets)
    w = torch.tensor([len(ds["train"]) / (len(classes) * max(counts[i], 1)) for i in range(len(classes))], dtype=torch.float)
    crit = nn.CrossEntropyLoss(weight=w.to(dev), label_smoothing=0.1)
    scaler = torch.amp.GradScaler("cuda", enabled=dev.type == "cuda")
    history, best_f1, best_state, patience = [], -1.0, None, 0

    def run_stage(params, lr, epochs, start_ep):
        nonlocal best_f1, best_state, patience
        opt = torch.optim.AdamW(params, lr=lr, weight_decay=1e-4)
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=max(1, epochs * len(dl["train"])), pct_start=0.15)
        for e in range(epochs):
            model.train(); tl, tc, tn = 0.0, 0, 0
            for x, y in dl["train"]:
                x, y = x.to(dev, non_blocking=True), y.to(dev, non_blocking=True)
                opt.zero_grad(set_to_none=True)
                with torch.autocast(dev.type, enabled=dev.type == "cuda"):
                    o = model(x); loss = crit(o, y)
                scaler.scale(loss).backward(); scaler.step(opt); scaler.update(); sched.step()
                tl += loss.item() * len(y); tc += (o.argmax(1) == y).sum().item(); tn += len(y)
            vl, vy = logits_of(model, dl["val"], dev)
            vp = vl.argmax(1).numpy()
            vf1 = f1_score(vy.numpy(), vp, average="macro", zero_division=0)
            h = {"epoch": start_ep + e + 1, "train_loss": tl / tn, "train_acc": tc / tn,
                 "val_loss": float(nn.functional.cross_entropy(vl, vy)), "val_acc": float((vp == vy.numpy()).mean()),
                 "val_macro_f1": float(vf1), "lr": opt.param_groups[0]["lr"]}
            history.append(h); print(name, json.dumps({k: round(v, 4) if isinstance(v, float) else v for k, v in h.items()}))
            if vf1 > best_f1 + 1e-4:
                best_f1, patience = vf1, 0
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            else:
                patience += 1
                if patience >= a.patience: print(f"{name}: early stop"); return True
        return False

    if a.pretrained and a.warmup_epochs:
        for p in model.parameters(): p.requires_grad = False
        for p in head_params: p.requires_grad = True
        run_stage(head_params, a.lr * 10, a.warmup_epochs, 0)
        for p in model.parameters(): p.requires_grad = True
    patience = 0
    run_stage(model.parameters(), a.lr, a.epochs, len(history))

    model.load_state_dict(best_state)
    vl, vy = logits_of(model, dl["val"], dev)
    T = fit_temperature(vl, vy)
    tl, ty = logits_of(model, dl["test"], dev)
    prob = torch.softmax(tl / T, 1)
    conf, pred = prob.max(1)
    m = metrics(ty.numpy(), pred.numpy(), conf.numpy(), classes, a.reject_threshold)
    vprob = torch.softmax(vl / T, 1)
    val_m = metrics(vy.numpy(), vprob.argmax(1).numpy(), vprob.max(1).values.numpy(), classes, a.reject_threshold)

    # CPU latency (single image, batch 1)
    cpu_model = model.to("cpu").eval(); x = torch.randn(1, 3, a.size, a.size)
    with torch.no_grad():
        for _ in range(3): cpu_model(x)
        t0 = time.perf_counter()
        for _ in range(20): cpu_model(x)
    lat = (time.perf_counter() - t0) / 20 * 1000

    torch.save({"state_dict": best_state, "arch": name, "classes": classes, "temperature": T, "size": a.size}, out / "best.pt")
    with open(out / "history.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(history[0])); wr.writeheader(); wr.writerows(history)
    res = {"model": name, "pretrained": a.pretrained, "epochs_run": len(history), "temperature": T,
           "train_acc_last": history[-1]["train_acc"], "val": val_m, "test": m, "cpu_latency_ms": round(lat, 2),
           "params_m": round(sum(p.numel() for p in model.parameters()) / 1e6, 2)}
    (out / "metrics.json").write_text(json.dumps(res, indent=2))
    plot(history, m["confusion_matrix"], classes, out)
    model.to(dev)
    return res, cpu_model, T


def export_onnx(model, classes, T, size, path: Path, version: str, res: dict):
    model.eval().cpu()
    kw = dict(input_names=["input"], output_names=["logits"],
              dynamic_axes={"input": {0: "batch"}, "logits": {0: "batch"}}, opset_version=17)
    try:                                   # newer torch defaults to the dynamo exporter; use the classic one
        torch.onnx.export(model, torch.randn(1, 3, size, size), str(path), dynamo=False, **kw)
    except TypeError:
        torch.onnx.export(model, torch.randn(1, 3, size, size), str(path), **kw)
    import onnx
    m = onnx.load(str(path))
    if m.ir_version > 10:                  # backend pins onnxruntime 1.20 (max IR 10); opset 17 only needs IR 8
        m.ir_version = 10
        onnx.save(m, str(path))
    # sanity check: ONNX output must match PyTorch
    import onnxruntime as ort
    x = torch.randn(2, 3, size, size)
    with torch.no_grad():
        ref = model(x).numpy()
    got = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"]).run(None, {"input": x.numpy()})[0]
    assert np.allclose(ref, got, atol=1e-3), "ONNX output differs from PyTorch"
    meta = {"version": version, "arch": res["model"], "classes": classes, "input_size": size, "mean": MEAN, "std": STD,
            "temperature": T, "test_metrics": {k: res["test"][k] for k in ("accuracy", "macro_precision", "macro_recall", "macro_f1")}
            | {"unknown_rejection": res["test"].get("unknown_rejection")},
            "val_macro_f1": res["val"]["macro_f1"]}
    path.with_suffix(".json").write_text(json.dumps(meta, indent=2))


def select_and_export(run_dir: Path, rep_root: Path, install_to: Path | None = None) -> dict:
    """Pick the best trained architecture in run_dir by VALIDATION macro-F1 and export it to ONNX."""
    results = [json.loads(p.read_text()) for p in sorted(run_dir.glob("*/metrics.json"))]
    if not results:
        raise SystemExit(f"No trained models found in {run_dir}")
    table = [{"model": r["model"], "val_macro_f1": round(r["val"]["macro_f1"], 4), "test_accuracy": round(r["test"]["accuracy"], 4),
              "test_macro_f1": round(r["test"]["macro_f1"], 4), "test_macro_recall": round(r["test"]["macro_recall"], 4),
              "test_macro_precision": round(r["test"]["macro_precision"], 4),
              "cpu_latency_ms": r["cpu_latency_ms"], "params_m": r["params_m"], "epochs_run": r["epochs_run"]} for r in results]
    best = max(results, key=lambda r: r["val"]["macro_f1"])
    ck = torch.load(run_dir / best["model"] / "best.pt", map_location="cpu", weights_only=False)
    model, _ = build(best["model"], len(ck["classes"]), pretrained=False)
    model.load_state_dict(ck["state_dict"])
    version = f"{best['model']}-{run_dir.name}"
    onnx_path = run_dir / "image_classifier.onnx"
    export_onnx(model, ck["classes"], ck["temperature"], ck["size"], onnx_path, version, best)
    rep = rep_root / run_dir.name; rep.mkdir(parents=True, exist_ok=True)
    summary = {"run": run_dir.name, "selected_by": "validation macro-F1", "selected": best["model"], "comparison": table,
               "selected_test_metrics": best["test"], "target_test_accuracy": 0.97,
               "target_met": best["test"]["accuracy"] >= 0.97}
    (rep / "summary.json").write_text(json.dumps(summary, indent=2))
    for f in ("curves.png", "confusion_matrix.png", "metrics.json", "history.csv"):
        if (run_dir / best["model"] / f).exists():
            shutil.copy(run_dir / best["model"] / f, rep / f)
    for f in ("image_classifier.onnx", "image_classifier.json"):
        shutil.copy(run_dir / f, rep / f)
    if install_to:
        install_to.mkdir(parents=True, exist_ok=True)
        for f in ("image_classifier.onnx", "image_classifier.json"):
            shutil.copy(run_dir / f, install_to / f)
    print(json.dumps({"comparison": table, "selected": best["model"], "target_met": summary["target_met"]}, indent=2))
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=ROOT / "ai_ml/datasets/processed")
    ap.add_argument("--models", nargs="+", default=["mobilenet_v3_large", "efficientnet_b0", "resnet50", "convnext_tiny"])
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--warmup-epochs", type=int, default=3)
    ap.add_argument("--patience", type=int, default=6)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--bs", type=int, default=32)
    ap.add_argument("--size", type=int, default=224)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--reject-threshold", type=float, default=0.45)
    ap.add_argument("--no-pretrained", dest="pretrained", action="store_false")
    ap.add_argument("--run-name", default=None)
    ap.add_argument("--out-root", type=Path, default=ROOT / "ai_ml", help="models/ and reports/ go here (e.g. Google Drive)")
    ap.add_argument("--skip-existing", action="store_true", help="do not retrain models that already have metrics.json")
    ap.add_argument("--export-only", action="store_true", help="only select the best trained model and export ONNX")
    ap.add_argument("--install-to", type=Path, default=None, help="copy selected ONNX into backend/model_store")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    run = a.run_name or f"img-{datetime.now():%Y%m%d-%H%M}"
    run_dir = a.out_root / "models" / run; run_dir.mkdir(parents=True, exist_ok=True)
    if not a.export_only:
        torch.manual_seed(a.seed); np.random.seed(a.seed)
        dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        dl, classes, ds = loaders(a.data, a.size, a.bs, a.workers)
        print(f"device={dev} classes={classes} sizes=" + str({s: len(d) for s, d in ds.items()}))
        for name in a.models:
            if a.skip_existing and (run_dir / name / "metrics.json").exists():
                print(f"{name}: already trained, skipping"); continue
            t0 = time.time()
            res, _, _ = train_one(name, a, dl, classes, ds, dev, run_dir)
            print(f"{name}: test acc {res['test']['accuracy']:.4f}, macro-F1 {res['test']['macro_f1']:.4f}, "
                  f"{(time.time() - t0) / 60:.1f} min")
    select_and_export(run_dir, a.out_root / "reports", a.install_to)


if __name__ == "__main__":
    main()
