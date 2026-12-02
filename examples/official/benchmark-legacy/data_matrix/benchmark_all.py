"""Re-run the Data Matrix benchmark with three current engines.

    python benchmark_all.py --dataset datasets/DataMatrix --output results/dm_2026
    python benchmark_all.py --dataset datasets/DataMatrix --output results/dm_2026 --summary-only

Dynamsoft is measured twice (stock preset and the tuned Data Matrix scenario);
libdmtx and zxing-cpp expose no equivalent tuning.

Scoring is one-to-one: a result counts only when its axis-aligned bounding box
overlaps a ground-truth code by more than 0.20 **and** the decoded text matches,
and each ground-truth code can absorb at most one result. This is stricter than
the QR runner's detection-side count and is the rule the Data Matrix article
publishes.
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEGACY = HERE.parent
sys.path.insert(0, str(LEGACY))
sys.path.insert(0, str(LEGACY / "common"))

from scoring import (  # noqa: E402
    gt_points, overlapping_percent, rect_from_points, result_points, text_correct,
)
from engines import ENGINE_NAMES, PYTHON_ENGINES, RECORD_SLUGS  # noqa: E402

CATEGORIES = (
    ("synthetic", ("DMX1",)),
    ("internet", ("DMX5",)),
    ("industrial", ("DMX2", "DMX3")),
    ("hard_industrial", ("DMX6",)),
)
SLUGS = {
    "Dynamsoft (default)": "dynamsoft_default",
    "Dynamsoft (tuned)": "dynamsoft_tuned",
    "libdmtx": "libdmtx",
    "zxing-cpp": "zxing",
}


def load_ground_truth(root: Path, images: list[str]) -> dict[str, list[dict]]:
    out = {}
    for image in images:
        stem = Path(image).with_suffix("").as_posix()
        out[stem] = json.loads((root / "ground_truth" / f"{stem}.txt").read_text(encoding="utf-8"))
    return out


def load_detections(directory: Path, engine: str, images: list[str]) -> dict[str, dict]:
    out = {}
    for image in images:
        stem = Path(image).with_suffix("").as_posix()
        path = directory / "detection_results" / f"{stem}-{RECORD_SLUGS[engine]}.json"
        try:
            out[stem] = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            out[stem] = {"results": [], "elapsedTime": 0, "error": "missing"}
    return out


def match_one_to_one(results: list[dict], ground_truth: list[dict]) -> tuple[int, int]:
    """Return (matched, unmatched_results) for one image."""
    pairs = []
    gt_rects = [rect_from_points(gt_points(g)) for g in ground_truth]
    for ri, result in enumerate(results):
        r_rect = rect_from_points(result_points(result))
        for gi, g in enumerate(ground_truth):
            if g.get("hasLocation") is False:
                overlap = 1.0
            else:
                overlap = overlapping_percent(r_rect, gt_rects[gi])
            if overlap <= 0.20:
                continue
            if g.get("text") and not text_correct(g, result):
                continue
            pairs.append((overlap, ri, gi))
    pairs.sort(reverse=True)
    used_results, used_gt = set(), set()
    for _, ri, gi in pairs:
        if ri in used_results or gi in used_gt:
            continue
        used_results.add(ri)
        used_gt.add(gi)
    return len(used_gt), len(results) - len(used_results)


def score(subset: list[str], gt: dict, detection: dict) -> dict:
    total = correct = detected = unmatched = 0
    elapsed = 0.0
    for image in subset:
        stem = Path(image).with_suffix("").as_posix()
        truth = gt.get(stem, [])
        record = detection.get(stem, {"results": [], "elapsedTime": 0})
        results = record.get("results", [])
        matched, extra = match_one_to_one(results, truth)
        total += len(truth)
        correct += matched
        detected += len(results)
        unmatched += extra
        elapsed += float(record.get("elapsedTime", 0) or 0)
    return {
        "totalBarcodes": total,
        "correct": correct,
        "detected": detected,
        "unmatched": unmatched,
        "readingRate": round(correct / total * 100, 2) if total else 0.0,
        "precision": round((detected - unmatched) / detected * 100, 2) if detected else 100.0,
        "averageTime": round(elapsed / len(subset), 2) if subset else 0.0,
    }


def build_summary(root: Path, output: Path, images: list[str], metadata: dict) -> dict:
    gt = load_ground_truth(root, images)
    category_subsets = {
        name: [i for i in images if Path(i).stem.startswith(prefixes)]
        for name, prefixes in CATEGORIES
    }
    engines = {}
    for engine in ENGINE_NAMES:
        detection = load_detections(output / SLUGS[engine], engine, images)
        overall = score(images, gt, detection)
        categories = {name: score(subset, gt, detection)
                      for name, subset in category_subsets.items()}
        engines[engine] = {
            **metadata.get(engine, {}),
            "overall": overall,
            "categories": categories,
        }
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": {"project": "DataMatrix", "images": len(images),
                    "ground_truth_codes": sum(len(v) for v in gt.values()),
                    "categories": {k: len(v) for k, v in category_subsets.items()}},
        "environment": {"python": platform.python_version(),
                        "platform": platform.platform(),
                        "processor": platform.processor() or "unknown"},
        "metric": {
            "readingRate": "one-to-one matches (overlap > 0.20 and decoded text equal) / ground-truth codes",
            "precision": "(returned results - unmatched results) / returned results",
            "averageTime": "mean decode-call wall time in ms/image; no file I/O",
        },
        "engines": engines,
    }
    (output / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def print_summary(summary: dict) -> None:
    print("\nData Matrix reading rate")
    for engine, values in summary["engines"].items():
        o = values["overall"]
        print(f"  {engine:20s} {o['correct']:3d}/{o['totalBarcodes']:<3d} "
              f"{o['readingRate']:6.2f}%  {o['averageTime']:9.2f} ms  "
              f"{values.get('version', '')}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--engines", nargs="*", default=list(ENGINE_NAMES), choices=list(ENGINE_NAMES))
    ap.add_argument("--license-key-file")
    ap.add_argument("--limit", type=int, default=0, help="Only the first N images (smoke test)")
    ap.add_argument("--summary-only", action="store_true")
    args = ap.parse_args()

    root = Path(args.dataset)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    images: list[str] = json.loads(
        (root / "project_manifest.json").read_text(encoding="utf-8"))["info"]["images"]
    if args.limit:
        images = images[: args.limit]
    print(f"DataMatrix: {len(images)} images, output {output}")

    metadata_path = output / "engine_metadata.json"
    metadata: dict[str, dict] = {}
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))

    if not args.summary_only:
        license_key = (Path(args.license_key_file).read_text(encoding="utf-8").strip()
                       if args.license_key_file else None)
        for engine in args.engines:
            print(f"\n=== {engine} ===", flush=True)
            det = output / SLUGS[engine] / "detection_results"
            det.mkdir(parents=True, exist_ok=True)
            metadata[engine] = PYTHON_ENGINES[engine](images, root, det, license_key)
        metadata_path.write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")

    summary = build_summary(root, output, images, metadata)
    print_summary(summary)
    print(f"\nwrote {output / 'summary.json'}")


if __name__ == "__main__":
    main()
