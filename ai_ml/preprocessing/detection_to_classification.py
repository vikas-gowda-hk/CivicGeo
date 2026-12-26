"""Convert object-detection datasets into classification crops.

Supports Pascal VOC XML (e.g. RDD2022) and COCO JSON (e.g. TACO).
Each box is cropped with --pad context and written to
raw/<source>/<label>/<file>_<i>.jpg, where <label> is the ORIGINAL class name;
map it to a project category in class_mapping.yaml.

    python detection_to_classification.py voc  --images RDD/India/train/images --ann RDD/India/train/annotations/xmls --source rdd2022_crops
    python detection_to_classification.py coco --images TACO/data --ann TACO/data/annotations.json --source taco_crops
"""
from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def crop(img, box, pad):
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    x1, y1 = max(0, x1 - pad * w), max(0, y1 - pad * h)
    x2, y2 = min(img.width, x2 + pad * w), min(img.height, y2 + pad * h)
    return img.crop((int(x1), int(y1), int(x2), int(y2)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fmt", choices=["voc", "coco"])
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--ann", type=Path, required=True)
    ap.add_argument("--source", required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "ai_ml/datasets/raw")
    ap.add_argument("--pad", type=float, default=0.25)
    ap.add_argument("--min-box", type=int, default=48)
    a = ap.parse_args()
    out, n = a.out / a.source, Counter()

    def save(img, box, label, stem, i):
        if min(box[2] - box[0], box[3] - box[1]) < a.min_box: n["skipped_small"] += 1; return
        d = out / label; d.mkdir(parents=True, exist_ok=True)
        crop(img, box, a.pad).convert("RGB").save(d / f"{stem}_{i}.jpg", quality=92); n[label] += 1

    if a.fmt == "voc":
        for x in sorted(a.ann.glob("*.xml")):
            r = ET.parse(x).getroot(); fn = r.findtext("filename")
            p = a.images / fn
            if not p.exists(): n["missing_image"] += 1; continue
            img = Image.open(p)
            for i, o in enumerate(r.iter("object")):
                b = o.find("bndbox")
                box = [float(b.findtext(k)) for k in ("xmin", "ymin", "xmax", "ymax")]
                save(img, box, o.findtext("name"), p.stem, i)
    else:
        coco = json.loads(a.ann.read_text())
        cats = {c["id"]: c["name"].replace("/", "_") for c in coco["categories"]}
        imgs = {i["id"]: i for i in coco["images"]}
        cache = {}
        for k, an in enumerate(coco["annotations"]):
            meta = imgs[an["image_id"]]; p = a.images / meta["file_name"]
            if not p.exists(): n["missing_image"] += 1; continue
            img = cache.setdefault(p, Image.open(p))
            x, y, w, h = an["bbox"]
            save(img, [x, y, x + w, y + h], cats[an["category_id"]], p.stem.replace("/", "_"), k)
    print(dict(n))


if __name__ == "__main__":
    main()
