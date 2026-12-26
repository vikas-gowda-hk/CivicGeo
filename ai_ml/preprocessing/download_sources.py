"""Download the real image sources listed in ai_ml/datasets/sources.yaml into
ai_ml/datasets/raw/<source>/<project_category>/*.jpg and write class_mapping.yaml
plus reports/download_log.json (actual image counts, original class names, licence).

Run in Google Colab (internet + Roboflow key):
    python ai_ml/preprocessing/download_sources.py --only huggingface roboflow rdd unknown
Environment: ROBOFLOW_API_KEY (free account -> Settings -> API Keys).
Every step is best-effort: a failing source is logged and skipped, never faked.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import random
import re
import shutil
import sys
import traceback
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

import yaml
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.ml.categories import KEYS  # noqa: E402

RAW = ROOT / "ai_ml/datasets/raw"
LOG: dict = {"sources": {}}
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
SMALL_OBJECT = 0.15   # largest box < 15% of image area -> padded crop
random.seed(42)


# ---------------------------------------------------------------- helpers
def slug(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()


def map_class(name: str, spec: dict) -> str:
    """Map an original class name to a project category or 'drop'."""
    n = name.strip().lower()
    for k, v in (spec.get("map") or {}).items():
        if k.strip().lower() == n:
            return v
    if any(s.lower() in n for s in spec.get("drop_if_contains", [])):
        return "drop"
    return spec.get("default", "drop")


def save(img: Image.Image, src: str, cat: str, name: str) -> bool:
    if cat not in KEYS:
        return False
    img = ImageOps.exif_transpose(img).convert("RGB")
    if min(img.size) < 64:
        return False
    img.thumbnail((800, 800))
    d = RAW / src / cat
    d.mkdir(parents=True, exist_ok=True)
    img.save(d / f"{slug(name)[:80]}.jpg", "JPEG", quality=92)
    return True


def crop_or_whole(img: Image.Image, box) -> Image.Image:
    """box = [x, y, w, h]. Whole image unless the object is small."""
    x, y, w, h = box
    W, H = img.size
    if w * h >= SMALL_OBJECT * W * H:
        return img
    pad = 0.5
    x0, y0 = max(0, x - pad * w), max(0, y - pad * h)
    x1, y1 = min(W, x + w + pad * w), min(H, y + h + pad * h)
    if min(x1 - x0, y1 - y0) < 96:       # too tiny even with padding: keep whole image
        return img
    return img.crop((int(x0), int(y0), int(x1), int(y1)))


def record(src: str, **kw):
    LOG["sources"].setdefault(src, {}).update(kw)


def ingest_coco_dir(root: Path, src: str, spec: dict, cap: int) -> Counter:
    """Every COCO json below root (Roboflow 'coco' export / roboflow2huggingface zips)."""
    counts, orig = Counter(), Counter()
    items = []
    for jf in root.rglob("*.json"):
        try:
            coco = json.loads(jf.read_text())
        except Exception:
            continue
        if not {"images", "annotations", "categories"} <= set(coco):
            continue
        cats = {c["id"]: c["name"] for c in coco["categories"]}
        anns = defaultdict(list)
        for a in coco["annotations"]:
            anns[a["image_id"]].append(a)
        for im in coco["images"]:
            area = defaultdict(float)
            biggest = {}
            for a in anns.get(im["id"], []):
                cname = cats.get(a["category_id"], "")
                orig[cname] += 1
                tgt = map_class(cname, spec)
                if tgt == "drop" or not a.get("bbox"):
                    continue
                ar = a["bbox"][2] * a["bbox"][3]
                area[tgt] += ar
                if ar > biggest.get(tgt, (0, None))[0]:
                    biggest[tgt] = (ar, a["bbox"])
            if area:
                tgt = max(area, key=area.get)
                items.append((jf.parent / im["file_name"], tgt, biggest[tgt][1]))
    random.shuffle(items)
    for p, tgt, box in items:
        if sum(counts.values()) >= cap:
            break
        if not p.exists():
            continue
        try:
            with Image.open(p) as im:
                if save(crop_or_whole(im, box), src, tgt, f"{p.stem}"):
                    counts[tgt] += 1
        except Exception:
            pass
    record(src, original_classes=dict(orig))
    return counts


def ingest_folder_dataset(root: Path, src: str, spec: dict, cap: int) -> Counter:
    """Classification export: <split>/<class>/*.jpg (class = parent folder name)."""
    counts, orig = Counter(), Counter()
    files = [p for p in root.rglob("*") if p.suffix.lower() in IMG_EXT]
    random.shuffle(files)
    for p in files:
        cname = p.parent.name
        orig[cname] += 1
        tgt = map_class(cname, spec)
        if tgt == "drop" or sum(counts.values()) >= cap:
            continue
        try:
            with Image.open(p) as im:
                if save(im, src, tgt, p.stem):
                    counts[tgt] += 1
        except Exception:
            pass
    record(src, original_classes=dict(orig))
    return counts


# ---------------------------------------------------------------- sources
def do_huggingface(cfg):
    from huggingface_hub import snapshot_download
    for s in cfg.get("huggingface", []):
        src = "hf_" + slug(s["id"])
        try:
            local = Path(snapshot_download(s["id"], repo_type="dataset", local_dir=f"/tmp/hf/{slug(s['id'])}"))
            cap = s.get("max_images", 10**9)
            if s["kind"] == "folders":
                counts = Counter()
                for folder, cat in s["folders"].items():
                    files = [p for p in (local / "data" / folder).rglob("*") if p.suffix.lower() in IMG_EXT]
                    random.shuffle(files)
                    for p in files[:cap]:
                        try:
                            with Image.open(p) as im:
                                if save(im, src, cat, f"{slug(folder)}_{p.stem}"):
                                    counts[cat] += 1
                        except Exception:
                            pass
                record(src, original_classes={k: None for k in s["folders"]})
            else:  # coco_zips (roboflow2huggingface)
                ex = Path(f"/tmp/hf_x/{slug(s['id'])}")
                for z in local.rglob("*.zip"):
                    with zipfile.ZipFile(z) as zf:
                        zf.extractall(ex / z.stem)
                counts = ingest_coco_dir(ex, src, s, cap)
            record(src, url=s["url"], licence=s["licence"], saved=dict(counts), status="ok")
        except Exception as e:
            record(src, url=s.get("url"), status=f"FAILED: {e}")
        print(src, LOG["sources"][src].get("saved"), LOG["sources"][src]["status"])


def _roboflow_export(ws: str, proj: str, version: int, fmt: str, key: str, target: Path) -> None:
    """Download a Roboflow Universe export via the REST API (no `roboflow` pip package needed)."""
    import time
    import requests
    url = f"https://api.roboflow.com/{ws}/{proj}/{version}/{fmt}"
    link = None
    for _ in range(40):                       # exports are generated on first request; poll up to ~4 min
        r = requests.get(url, params={"api_key": key}, timeout=120)
        r.raise_for_status()
        link = (r.json().get("export") or {}).get("link")
        if link:
            break
        time.sleep(6)
    if not link:
        raise RuntimeError("export not ready after 4 minutes - re-run this step later")
    zpath = target.with_suffix(".zip")
    with requests.get(link, stream=True, timeout=600) as resp:
        resp.raise_for_status()
        with open(zpath, "wb") as fh:
            for chunk in resp.iter_content(1 << 20):
                fh.write(chunk)
    with zipfile.ZipFile(zpath) as zf:
        zf.extractall(target)
    zpath.unlink()


def do_roboflow(cfg):
    import requests
    key = os.environ.get("ROBOFLOW_API_KEY")
    if not key:
        print("ROBOFLOW_API_KEY not set - skipping Roboflow sources"); return
    for s in cfg.get("roboflow", []):
        ws, proj = s["project"].split("/")
        src = "rf_" + slug(proj)
        url = f"https://universe.roboflow.com/{s['project']}"
        try:
            meta = requests.get(f"https://api.roboflow.com/{ws}/{proj}", params={"api_key": key}, timeout=60).json()
            if "error" in meta:
                raise RuntimeError(meta["error"])
            pinfo = meta.get("project", {})
            versions = sorted(int(str(v["id"]).split("/")[-1]) for v in meta.get("versions", []))
            if not versions:
                raise RuntimeError("project has no downloadable version")
            ptype = pinfo.get("type", "object-detection")
            fmt = "folder" if "classification" in ptype else "coco"
            target = Path(f"/tmp/rf/{proj}")
            if target.exists():
                shutil.rmtree(target)
            target.mkdir(parents=True)
            _roboflow_export(ws, proj, versions[-1], fmt, key, target)
            cap = s.get("max_images", 1500)
            counts = (ingest_folder_dataset if fmt == "folder" else ingest_coco_dir)(target, src, s, cap)
            record(src, url=url, version=versions[-1], type=ptype,
                   licence_config=s.get("licence"), licence_api=pinfo.get("license"),
                   images_reported=pinfo.get("images"), saved=dict(counts), status="ok")
        except Exception as e:
            record(src, url=url, status=f"FAILED: {e}")
        print(src, LOG["sources"][src].get("saved"), LOG["sources"][src]["status"])


def do_rdd(cfg):
    import requests
    from remotezip import RemoteZip
    s = cfg["rdd2022_india"]
    src = "rdd2022_india"
    try:
        final = requests.head(s["url"], allow_redirects=True, timeout=60).url
        with RemoteZip(final) as z:
            names = z.namelist()
            xmls = [n for n in names if "/India/" in n and n.endswith(".xml")]
            imgs = {Path(n).stem: n for n in names if "/India/" in n and n.lower().endswith(".jpg")}
            print(f"RDD2022 India: {len(xmls)} annotation files, {len(imgs)} images in remote zip")
            random.shuffle(xmls)
            counts, orig = Counter(), Counter()
            cap = s.get("max_images", 2500)
            for x in xmls:
                if sum(counts.values()) >= cap:
                    break
                root = ET.fromstring(z.read(x))
                best = None
                for o in root.iter("object"):
                    nm = (o.findtext("name") or "").strip()
                    orig[nm] += 1
                    tgt = map_class(nm, s)
                    b = o.find("bndbox")
                    if tgt == "drop" or b is None:
                        continue
                    x0, y0, x1, y1 = (float(b.findtext(k)) for k in ("xmin", "ymin", "xmax", "ymax"))
                    ar = (x1 - x0) * (y1 - y0)
                    # potholes win ties: they are the rarer, higher-priority class
                    if best is None or (tgt == "pothole" and best[0] != "pothole") or ar > best[1]:
                        best = (tgt, ar, [x0, y0, x1 - x0, y1 - y0])
                stem = Path(x).stem
                if best and stem in imgs:
                    im = Image.open(io.BytesIO(z.read(imgs[stem])))
                    if save(crop_or_whole(im, best[2]), src, best[0], stem):
                        counts[best[0]] += 1
        record(src, url=s["page"], licence=s["licence"], original_classes=dict(orig), saved=dict(counts), status="ok")
    except Exception as e:
        record(src, url=s.get("page"), status=f"FAILED: {e}")
    print(src, LOG["sources"][src].get("saved"), LOG["sources"][src]["status"])


def do_unknown(cfg):
    from datasets import load_dataset
    for s in cfg.get("unknown_negatives", []):
        src = "neg_" + slug(s["id"])
        try:
            try:
                ds = load_dataset(s["id"], split=s["split"], streaming=True)
            except Exception:
                ds = load_dataset(s["id"], name="full", split=s["split"], streaming=True)
            n = 0
            for i, row in enumerate(ds.shuffle(seed=42, buffer_size=2000)):
                img = next((v for v in row.values() if isinstance(v, Image.Image)), None)
                if img is not None and save(img, src, "unknown", f"{slug(s['id'])}_{i}"):
                    n += 1
                if n >= s["take"]:
                    break
            record(src, url=f"https://huggingface.co/datasets/{s['id']}", licence=s["licence"],
                   saved={"unknown": n}, status="ok")
        except Exception as e:
            record(src, url=f"https://huggingface.co/datasets/{s['id']}", status=f"FAILED: {e}")
        print(src, LOG["sources"][src].get("saved"), LOG["sources"][src]["status"])


def do_own(own_dir: Path):
    """Your own photos: <own_dir>/<category>/*.jpg  (folder names must be project categories)."""
    counts = Counter()
    for d in sorted(p for p in own_dir.iterdir() if p.is_dir()):
        if d.name not in KEYS:
            print("skip folder (not a category):", d.name); continue
        for p in d.rglob("*"):
            if p.suffix.lower() in IMG_EXT:
                try:
                    with Image.open(p) as im:
                        if save(im, "own_photos", d.name, p.stem):
                            counts[d.name] += 1
                except Exception:
                    pass
    record("own_photos", url="local", licence="Owned by the project team", saved=dict(counts), status="ok")
    print("own_photos", dict(counts))


def write_mapping():
    """Identity mapping for prepare_dataset.py (folders are already project categories)."""
    m = {"sources": {}}
    for src_dir in sorted(p for p in RAW.iterdir() if p.is_dir()):
        info = LOG["sources"].get(src_dir.name, {})
        m["sources"][src_dir.name] = {
            "url": info.get("url", "see download_log.json"),
            "license": info.get("licence") or info.get("licence_api") or info.get("licence_config") or "verify",
            "verified": False,
            "classes": {c.name: c.name for c in src_dir.iterdir() if c.is_dir()}}
    (ROOT / "ai_ml/datasets/class_mapping.yaml").write_text(yaml.safe_dump(m, sort_keys=False, allow_unicode=True))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="+", default=["huggingface", "roboflow", "rdd", "unknown"],
                    choices=["huggingface", "roboflow", "rdd", "unknown", "own"])
    ap.add_argument("--own-dir", type=Path, default=None)
    ap.add_argument("--fresh", action="store_true", help="delete ai_ml/datasets/raw first")
    a = ap.parse_args()
    cfg = yaml.safe_load((ROOT / "ai_ml/datasets/sources.yaml").read_text(encoding="utf-8"))
    log_path = ROOT / "ai_ml/reports/download_log.json"
    if log_path.exists() and not a.fresh:
        LOG.update(json.loads(log_path.read_text()))
    if a.fresh and RAW.exists():
        shutil.rmtree(RAW)
    RAW.mkdir(parents=True, exist_ok=True)
    steps = {"huggingface": do_huggingface, "roboflow": do_roboflow, "rdd": do_rdd, "unknown": do_unknown}
    for k in a.only:
        try:
            if k == "own":
                do_own(a.own_dir)
            else:
                steps[k](cfg)
        except Exception:
            traceback.print_exc()
    write_mapping()
    totals = Counter()
    for c_dir in RAW.glob("*/*"):
        totals[c_dir.name] += sum(1 for _ in c_dir.glob("*.jpg"))
    LOG["raw_totals_per_category"] = dict(sorted(totals.items()))
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(json.dumps(LOG, indent=2, default=str))
    print("\nRAW IMAGES PER CATEGORY (before de-duplication):")
    for k in KEYS:
        flag = "" if totals[k] >= 150 else "   <-- LOW: add your own photos"
        print(f"  {k:24s} {totals[k]:6d}{flag}")


if __name__ == "__main__":
    main()
