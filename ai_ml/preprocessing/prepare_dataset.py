"""Build a clean, leakage-safe image-classification dataset.

Input: a raw folder laid out as  raw/<source_name>/<original_class>/*.jpg
       plus ai_ml/datasets/class_mapping.yaml mapping each (source, original_class)
       to one project category (see app/ml/categories.py) or 'drop'.

Steps
 1. Verify + decode every image; drop corrupted / tiny ones.
 2. Exact duplicates (SHA-256) removed.
 3. Near-duplicates (perceptual hash, Hamming <= --phash-threshold) grouped with
    union-find so a whole near-duplicate cluster lands in ONE split.
 4. Group-aware split 70/15/15 (stratified by class). If a file name carries a
    scene / video / location id via --group-regex it is used as the group key,
    so frames of the same video never straddle train and test.
 5. Writes processed/<split>/<category>/*.jpg (resized, EXIF stripped),
    splits.csv, and reports/dataset_inventory.json with ACTUAL counts.

Augmentation is applied only at training time, only to the train split.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import imagehash
import yaml
from PIL import Image, ImageOps, UnidentifiedImageError

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.ml.categories import KEYS  # noqa: E402

EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


class DSU:
    def __init__(self): self.p = {}
    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]; x = self.p[x]
        return x
    def union(self, a, b): self.p[self.find(a)] = self.find(b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=ROOT / "ai_ml/datasets/raw")
    ap.add_argument("--mapping", default=ROOT / "ai_ml/datasets/class_mapping.yaml")
    ap.add_argument("--out", default=ROOT / "ai_ml/datasets/processed")
    ap.add_argument("--report", default=ROOT / "ai_ml/reports/dataset_inventory.json")
    ap.add_argument("--min-size", type=int, default=96)
    ap.add_argument("--max-side", type=int, default=640)
    ap.add_argument("--phash-threshold", type=int, default=6)
    ap.add_argument("--group-regex", default=None, help=r"e.g. '^(\w+?)_frame' to group video frames")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--max-per-class", type=int, default=0, help="cap per (class, source) to rebalance (0 = no cap)")
    ap.add_argument("--min-per-class", type=int, default=30, help="classes with fewer images are excluded and reported")
    a = ap.parse_args()

    mapping = yaml.safe_load(Path(a.mapping).read_text(encoding="utf-8"))
    raw, out = Path(a.raw), Path(a.out)
    items, stats = [], Counter()
    seen_sha = {}
    for src_dir in sorted(p for p in raw.iterdir() if p.is_dir()):
        src_map = mapping.get("sources", {}).get(src_dir.name, {})
        for cls_dir in sorted(p for p in src_dir.iterdir() if p.is_dir()):
            target = src_map.get("classes", {}).get(cls_dir.name)
            if target in (None, "drop"):
                stats["unmapped_or_dropped_dirs"] += 1; continue
            if target not in KEYS:
                raise SystemExit(f"Mapping target '{target}' is not a project category")
            for f in sorted(cls_dir.rglob("*")):
                if f.suffix.lower() not in EXTS: continue
                try:
                    with Image.open(f) as im:
                        im.verify()
                    im = ImageOps.exif_transpose(Image.open(f)).convert("RGB")
                except (UnidentifiedImageError, OSError, SyntaxError):
                    stats["corrupted"] += 1; continue
                if min(im.size) < a.min_size:
                    stats["too_small"] += 1; continue
                sha = hashlib.sha256(f.read_bytes()).hexdigest()
                if sha in seen_sha:
                    stats["exact_duplicates"] += 1; continue
                seen_sha[sha] = f
                g = None
                if a.group_regex:
                    m = re.search(a.group_regex, f.stem); g = m.group(1) if m else None
                items.append({"path": f, "source": src_dir.name, "orig": cls_dir.name, "label": target,
                              "phash": imagehash.phash(im), "group": f"{src_dir.name}:{g}" if g else None})

    # near-duplicate clustering
    # near-duplicate clustering, exhaustive by pigeonhole: a 64-bit pHash split into 8 bytes;
    # two hashes within Hamming distance <= 7 must share at least one identical byte.
    assert a.phash_threshold <= 7, "phash threshold must be <= 7 for exhaustive search"
    dsu = DSU()
    hint = [int(str(it["phash"]), 16) for it in items]
    groups_kw, buckets = defaultdict(list), defaultdict(list)
    for i, it in enumerate(items):
        dsu.find(i)
        if it["group"]:
            groups_kw[it["group"]].append(i)
        for b in range(8):
            buckets[(b, (hint[i] >> (8 * b)) & 0xFF)].append(i)
    for idx in groups_kw.values():          # same original photo / video / scene
        for j in idx[1:]:
            dsu.union(idx[0], j)
    seen = set()
    for idx in buckets.values():
        for x in range(len(idx)):
            for y in range(x + 1, len(idx)):
                pair = (idx[x], idx[y])
                if pair in seen:
                    continue
                if bin(hint[idx[x]] ^ hint[idx[y]]).count("1") <= a.phash_threshold:
                    seen.add(pair); dsu.union(*pair); stats["near_duplicate_links"] += 1

    clusters = defaultdict(list)
    for i in range(len(items)): clusters[dsu.find(i)].append(i)
    rng = random.Random(a.seed)
    by_label = defaultdict(list)   # stratify by (label, source) so every source appears in val/test
    for root, members in clusters.items():
        labs = Counter(items[m]["label"] for m in members)
        if len(labs) > 1:
            stats["clusters_with_conflicting_labels"] += 1
        lab = labs.most_common(1)[0][0]
        srcs = Counter(items[m]["source"] for m in members).most_common(1)[0][0]
        by_label[(lab, srcs)].append(members)

    per_label = Counter()
    for (lab, _src), groups in by_label.items():
        per_label[lab] += sum(len(g) for g in groups)
    excluded = {lab: n for lab, n in per_label.items() if n < a.min_per_class}
    if excluded:
        print(f"WARNING: excluded (fewer than {a.min_per_class} images): {excluded}")
    split_of = {}
    for (lab, _src), groups in sorted(by_label.items()):
        if lab in excluded:
            continue
        rng.shuffle(groups)
        if a.max_per_class:
            kept, n = [], 0
            for g in groups:
                if n >= a.max_per_class: break
                kept.append(g); n += len(g)
            groups = kept
        total = sum(len(g) for g in groups); acc = 0
        for g in groups:
            frac = acc / max(total, 1)
            s = "train" if frac < 0.70 else "val" if frac < 0.85 else "test"
            for m in g:
                split_of[m] = s
                items[m]["label"] = lab   # whole cluster gets one label
            acc += len(g)

    if out.exists():
        import shutil; shutil.rmtree(out)
    rows, counts = [], defaultdict(Counter)
    for i, s in split_of.items():
        it = items[i]
        d = out / s / it["label"]; d.mkdir(parents=True, exist_ok=True)
        im = ImageOps.exif_transpose(Image.open(it["path"])).convert("RGB")
        im.thumbnail((a.max_side, a.max_side))
        name = f"{it['source']}__{hashlib.md5(str(it['path']).encode()).hexdigest()[:12]}.jpg"
        im.save(d / name, "JPEG", quality=92)
        rows.append([s, it["label"], it["source"], it["orig"], str(it["path"].relative_to(raw)), name, str(it["phash"])])
        counts[s][it["label"]] += 1
    with open(out / "splits.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["split", "label", "source", "original_class", "raw_path", "file", "phash"]); w.writerows(rows)

    # leakage assertion: no near-duplicate pair across train/test (vectorised Hamming distance)
    import numpy as np
    tr = np.array([hint[i] for i, sp in split_of.items() if sp == "train"], dtype=np.uint64)
    te = np.array([hint[i] for i, sp in split_of.items() if sp == "test"], dtype=np.uint64)
    leaks = 0
    for h in te:
        x = np.bitwise_xor(tr, h)
        d = np.bitwise_count(x) if hasattr(np, "bitwise_count") else np.unpackbits(x.view(np.uint8).reshape(-1, 8), axis=1).sum(1)
        leaks += int((d <= a.phash_threshold).sum())

    report = {"sources": {k: {kk: vv for kk, vv in v.items() if kk != "classes"} | {"class_map": v.get("classes", {})}
                          for k, v in mapping.get("sources", {}).items()},
              "cleaning": dict(stats), "usable_images": len(split_of),
              "split_counts": {s: dict(c) for s, c in counts.items()},
              "class_totals": dict(Counter(items[i]["label"] for i in split_of)),
              "train_test_near_duplicate_leaks": leaks, "excluded_classes": excluded, "phash_threshold": a.phash_threshold, "seed": a.seed}
    Path(a.report).parent.mkdir(parents=True, exist_ok=True)
    Path(a.report).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("cleaning", "usable_images", "split_counts", "train_test_near_duplicate_leaks", "excluded_classes")}, indent=2))


if __name__ == "__main__":
    main()
