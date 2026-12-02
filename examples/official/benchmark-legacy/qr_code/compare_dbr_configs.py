"""Compare Dynamsoft Barcode Reader templates and tuning on the QR dataset.

Two configurations, one process, identical timing (capture() only):

  default         ReadBarcodes_Default, out of the box
  default_tuned   ReadBarcodes_Default + full resolution + full localization + gray smooth

    python compare_dbr_configs.py --dataset ../datasets/QRCode \
        --output results/dbr_config_compare.json

Takes roughly 2.5 minutes on the 536-image dataset. The committed result is
results/dbr_config_compare.json; the tuned default is the configuration used
by benchmark_all.py.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "common"))

from scoring import engine_statistics  # noqa: E402
from engines import DBR_LICENSE, load_bgr  # noqa: E402

import dynamsoft_barcode_reader_bundle as dbr  # noqa: E402

TUNING = {
    "scale_down_threshold": 99999,
    "localization_modes": [2, 8, 4, 16, 512, 32, 128, -1],
    "grayscale_enhancement_modes": [8, 2] + [-1] * 6,
}
CONFIGS = {
    "default": ("ReadBarcodes_Default", {}),
    "default_tuned": ("ReadBarcodes_Default", TUNING),
}


def decode_one(router, template, bgr):
    begin = time.perf_counter_ns()
    captured = router.capture(bgr, template)
    elapsed = (time.perf_counter_ns() - begin) / 1_000_000.0
    rows = []
    if captured.get_error_code() == dbr.EnumErrorCode.EC_OK:
        for item in captured.get_items():
            row = {}
            for n, point in enumerate(item.get_location().points[:4], 1):
                row[f"x{n}"] = point.x
                row[f"y{n}"] = point.y
            rows.append(row)
    return {"results": rows, "elapsedTime": round(elapsed, 2)}


def make_router(template: str, tuning: dict):
    router = dbr.CaptureVisionRouter()
    code, message, settings = router.get_simplified_settings(template)
    if code != dbr.EnumErrorCode.EC_OK:
        raise RuntimeError(f"get_simplified_settings failed: {code}, {message}")
    settings.barcode_settings.barcode_format_ids = dbr.EnumBarcodeFormat.BF_QR_CODE
    for key, value in tuning.items():
        setattr(settings.barcode_settings, key, value)
    code, message = router.update_settings(template, settings)
    if code != dbr.EnumErrorCode.EC_OK:
        raise RuntimeError(f"update_settings failed: {code}, {message}")
    return router


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", required=True, help="Root produced by common/download_dataset.py")
    ap.add_argument("--output", default="results/dbr_config_compare.json")
    ap.add_argument("--license-key-file")
    args = ap.parse_args()

    root = Path(args.dataset)
    images = json.loads((root / "project_manifest.json").read_text(encoding="utf-8"))["info"]["images"]
    categories = sorted({image.split("/")[0] for image in images})
    gt = {}
    for image in images:
        stem = Path(image).with_suffix("").as_posix()
        gt[stem] = json.loads((root / "ground_truth" / f"{stem}.txt").read_text(encoding="utf-8"))

    license_key = (Path(args.license_key_file).read_text(encoding="utf-8").strip()
                   if args.license_key_file else DBR_LICENSE)
    code, message = dbr.LicenseManager.init_license(license_key)
    if code != dbr.EnumErrorCode.EC_OK:
        raise RuntimeError(f"license init failed: {code}, {message}")

    report = {}
    for name, (template, tuning) in CONFIGS.items():
        router = make_router(template, tuning)
        detections = {}
        begin = time.perf_counter()
        for index, image in enumerate(images, 1):
            stem = Path(image).with_suffix("").as_posix()
            detections[stem] = decode_one(router, template, load_bgr(root / "images" / image))
            if index % 200 == 0:
                print(f"  {name} {index}/{len(images)}", flush=True)

        per_category = {}
        correct_all = 0
        detected_all = 0
        total_all = 0
        for category in categories:
            subset = [i for i in images if i.split("/")[0] == category]
            stats = engine_statistics(subset, gt, detections)
            per_category[category] = {
                "readingRate": round(stats["detected"] / stats["totalBarcodes"] * 100, 2),
                "effectiveReadingRate": stats["accuracy"],
                "detected": stats["detected"],
                "correct": stats["correct"],
                "totalBarcodes": stats["totalBarcodes"],
                "averageTime": stats["averageTime"],
            }
            correct_all += stats["correct"]
            detected_all += stats["detected"]
            total_all += stats["totalBarcodes"]
        overall = engine_statistics(images, gt, detections)
        report[name] = {
            "template": template,
            "tuning": tuning or "default",
            "totalAverageReadingRate": round(
                statistics.fmean(v["readingRate"] for v in per_category.values()), 2),
            "effectiveTotalAverageReadingRate": round(
                statistics.fmean(v["effectiveReadingRate"] for v in per_category.values()), 2),
            "globalReadingRate": round(detected_all / total_all * 100, 2),
            "effectiveGlobalReadingRate": round(correct_all / total_all * 100, 2),
            "averageTime": overall["averageTime"],
            "wallSeconds": round(time.perf_counter() - begin, 1),
            "categories": dict(sorted(per_category.items())),
        }
        print(f"  {name}: {report[name]['totalAverageReadingRate']:.2f}% "
              f"at {report[name]['averageTime']:.2f} ms", flush=True)

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    print("\nDynamsoft configuration comparison")
    for name, values in report.items():
        print(f"  {name:16s} {values['totalAverageReadingRate']:6.2f}%  "
              f"global {values['globalReadingRate']:6.2f}%  "
              f"{values['averageTime']:8.2f} ms")
    print(f"\nwrote {args.output}")


if __name__ == "__main__":
    main()
