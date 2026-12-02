"""Re-run the full QR Code benchmark with the current SDK versions.

Five engines, 536 images, 1,232 ground-truth quadrilaterals, 16 categories.
Four engines run in Python; BoofCV (Java-only) is driven through
java/QRBenchmarkRunner.java. Every engine writes per-image JSON in the shape of
the archived benchmark, and one summary.json aggregates the same 20% overlap
rule used by the original browser harness.

    python prepare_java.py                     # once: BoofCV jars + javac
    python benchmark_all.py --dataset datasets/QRCode --output results/qr_2026

    # recompute the tables without re-decoding
    python benchmark_all.py --dataset datasets/QRCode --output results/qr_2026 \
        --summary-only

Reading rate is `returned results / ground-truth codes`, the metric the article
has always used; `effectiveReadingRate` additionally counts only results whose
axis-aligned overlap with a ground-truth quadrilateral exceeds 0.20
(common/scoring.py). "total average" is the unweighted mean of the 16
per-category rates.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEGACY = HERE.parent
sys.path.insert(0, str(LEGACY))
sys.path.insert(0, str(LEGACY / "common"))

from scoring import engine_statistics  # noqa: E402
from engines import ENGINE_NAMES, PYTHON_ENGINES  # noqa: E402

CATEGORIES = (
    "blurred", "bright_spots", "brightness", "close", "curved", "damaged",
    "glare", "high_version", "lots", "monitor", "nominal", "noncompliant",
    "pathological", "perspective", "rotations", "shadows",
)
SLUGS = {
    "Dynamsoft": "dynamsoft", "BoofCV": "boofcv", "ZXing": "zxing",
    "ZBar": "zbar", "OpenCV WeChat": "opencv_wechat",
}


def engine_dir(output: Path, engine: str) -> Path:
    return output / SLUGS[engine]


def load_ground_truth(root: Path, images: list[str]) -> dict[str, list[dict]]:
    out = {}
    for image in images:
        stem = Path(image).with_suffix("").as_posix()
        path = root / "ground_truth" / f"{stem}.txt"
        try:
            out[stem] = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            out[stem] = []
    return out


def load_detections(directory: Path, engine: str, images: list[str]) -> dict[str, dict]:
    out = {}
    for image in images:
        stem = Path(image).with_suffix("").as_posix()
        path = directory / "detection_results" / f"{stem}-{engine}.json"
        try:
            out[stem] = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            out[stem] = {"results": [], "elapsedTime": 0, "error": "missing"}
    return out


def score(images: list[str], gt: dict, detection: dict, subset: list[str] | None = None):
    rows = subset if subset is not None else images
    if not rows:  # --limit runs do not cover every category
        return {"accuracy": 0.0, "precision": 100.0, "totalBarcodes": 0,
                "correct": 0, "misdetected": 0, "detected": 0,
                "detectedFilesRate": 0.0, "averageTime": 0.0,
                "readingRate": 0.0, "effectiveReadingRate": 0.0}
    s = engine_statistics(rows, gt, detection)
    total = s["totalBarcodes"] or 1
    # The article's reading rate counts every returned result against the
    # ground-truth codes, so numbers stay comparable with the published tables.
    s["readingRate"] = round(s["detected"] / total * 100, 2)
    # Stricter view: only results that actually overlap a ground-truth code.
    s["effectiveReadingRate"] = s["accuracy"]
    return s


def ensure_java() -> None:
    java_dir = HERE / "java"
    jars = java_dir / "lib"
    classes = java_dir / "classes" / "QRBenchmarkRunner.class"
    if not classes.exists() or not any(jars.glob("*.jar")):
        subprocess.run([sys.executable, str(HERE / "prepare_java.py")], check=True)


def run_java_engine(engine: str, images: list[str], root: Path,
                    output: Path, limit: int) -> dict:
    ensure_java()
    java_dir = HERE / "java"
    out = engine_dir(output, engine)
    out.mkdir(parents=True, exist_ok=True)
    (out / "image_list.txt").write_text("\n".join(images) + "\n", encoding="utf-8")
    classpath = os.pathsep.join([
        str(java_dir / "lib" / "*"), str(java_dir / "classes"),
    ])
    cmd = ["java", "-cp", classpath, "QRBenchmarkRunner",
           "--dataset", str(root), "--output", str(out)]
    if limit:
        cmd += ["--limit", str(limit)]
    subprocess.run(cmd, check=True)
    return {"version": "BoofCV 1.6.0", "settings": {
        "detector": "FactoryFiducial.qrcode(new ConfigQrCode(), GrayU8.class)",
        "input": "GrayU8, full resolution",
    }}


def build_summary(root: Path, output: Path, images: list[str],
                  metadata: dict) -> dict:
    gt = load_ground_truth(root, images)
    by_category = {
        cat: [i for i in images if i.split("/")[0] == cat] for cat in CATEGORIES
    }
    total_gt = sum(len(gt.get(Path(i).with_suffix("").as_posix(), [])) for i in images)
    engines: dict[str, dict] = {}
    for engine in ENGINE_NAMES:
        detection = load_detections(engine_dir(output, engine), engine, images)
        overall = score(images, gt, detection)
        categories = {}
        for cat, subset in by_category.items():
            categories[cat] = score(images, gt, detection, subset)
        overall["totalAverageReadingRate"] = round(
            statistics.fmean(categories[c]["readingRate"] for c in CATEGORIES), 2)
        engines[engine] = {
            **metadata.get(engine, {}),
            "overall": overall,
            "categories": categories,
        }
    table = {
        cat: {engine: engines[engine]["categories"][cat]["readingRate"]
              for engine in ENGINE_NAMES}
        for cat in CATEGORIES
    }
    table["total average"] = {
        engine: engines[engine]["overall"]["totalAverageReadingRate"]
        for engine in ENGINE_NAMES
    }
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": {
            "project": "QRCode",
            "images": len(images),
            "ground_truth_codes": total_gt,
            "categories": list(CATEGORIES),
        },
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor() or "unknown",
        },
        "metric": {
            "readingRate": "returned results / ground-truth codes (published metric)",
            "effectiveReadingRate": "results overlapping a ground-truth "
                                    "quadrilateral > 0.20 / ground-truth codes",
            "totalAverageReadingRate": "unweighted mean of the 16 category reading rates",
            "averageTime": "mean decode-call wall time in ms/image; no file I/O",
        },
        "engines": engines,
        "table": table,
    }
    (output / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def print_summary(summary: dict) -> None:
    engines = list(ENGINE_NAMES)
    print("\nReading rate (%) -- 16-category unweighted average")
    for engine in sorted(engines, key=lambda e: -summary["engines"][e]["overall"]["totalAverageReadingRate"]):
        o = summary["engines"][engine]["overall"]
        print(f"  {engine:16s} {o['totalAverageReadingRate']:6.2f}%  "
              f"global {o['readingRate']:6.2f}%  "
              f"precision {o['precision']:6.2f}%  "
              f"time {o['averageTime']:8.2f} ms  "
              f"{summary['engines'][engine].get('version', '')}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", required=True, help="Root produced by common/download_dataset.py")
    ap.add_argument("--output", required=True, help="Destination for per-engine results and summary.json")
    ap.add_argument("--engines", nargs="*", default=list(ENGINE_NAMES), choices=list(ENGINE_NAMES))
    ap.add_argument("--limit", type=int, default=0, help="Only the first N images (smoke test)")
    ap.add_argument("--license-key-file", help="Text file with a Dynamsoft trial license")
    ap.add_argument("--summary-only", action="store_true",
                    help="Recompute summary.json from existing per-image results")
    args = ap.parse_args()

    root = Path(args.dataset)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((root / "project_manifest.json").read_text(encoding="utf-8"))
    images: list[str] = manifest["info"]["images"]
    if args.limit:
        images = images[: args.limit]
    print(f"QRCode: {len(images)} images, output {output}")

    # Keep metadata from engines that are not part of this invocation, so a
    # single-engine re-run can refresh one column without losing the others.
    metadata_path = output / "engine_metadata.json"
    metadata: dict[str, dict] = {}
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if not args.summary_only:
        license_key = (Path(args.license_key_file).read_text(encoding="utf-8").strip()
                       if args.license_key_file else None)
        for engine in args.engines:
            print(f"\n=== {engine} ===", flush=True)
            if engine in PYTHON_ENGINES:
                fn = PYTHON_ENGINES[engine]
                det = engine_dir(output, engine) / "detection_results"
                det.mkdir(parents=True, exist_ok=True)
                if engine == "Dynamsoft":
                    metadata[engine] = fn(images, root, det, license_key)
                else:
                    metadata[engine] = fn(images, root, det)
            else:
                metadata[engine] = run_java_engine(engine, images, root, output, args.limit)
        metadata_path.write_text(
            json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")

    summary = build_summary(root, output, images, metadata)
    print_summary(summary)
    print(f"\nwrote {output / 'summary.json'}")


if __name__ == "__main__":
    main()
