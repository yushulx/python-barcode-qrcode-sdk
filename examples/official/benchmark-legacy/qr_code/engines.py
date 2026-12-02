"""Python engine backends for the QR Code benchmark.

Four of the five engines have a first-class Python API; BoofCV does not and is
run by java/QRBenchmarkRunner.java. Keeping four engines in one process means
they share the same image loader, the same timer boundary and the same output
format -- the comparison measures the decoders, not the plumbing.

Versions used for the benchmark (see requirements.txt):
  Dynamsoft      dynamsoft-barcode-reader-bundle 11.6.6000
  ZXing          zxing-cpp 3.2.0.post1 (the maintained C++/Python port of ZXing)
  ZBar           pyzbar 0.1.9 (wraps libzbar)
  OpenCV WeChat  opencv-contrib-python 5.1.0.95 (models bundled in the wheel)
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

ENGINE_NAMES = ("Dynamsoft", "BoofCV", "ZXing", "ZBar", "OpenCV WeChat")


def load_bgr(path: Path):
    """cv2.imread with a PIL fallback for palette/CMYK images."""
    import cv2
    import numpy as np
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is not None:
        return image
    from PIL import Image
    rgb = np.asarray(Image.open(path).convert("RGB"))
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def elapsed_ms(begin_ns: int) -> float:
    return round((time.perf_counter_ns() - begin_ns) / 1_000_000.0, 2)


def make_row(fmt: str, text: str, quad: list[tuple[float, float]]) -> dict[str, Any]:
    value = text or ""
    row: dict[str, Any] = {
        "barcodeFormat": fmt,
        "barcodeText": value,
        "barcodeBytes": value.encode("utf-16-be").hex(),
    }
    for i, (x, y) in enumerate(quad[:4], 1):
        row[f"x{i}"] = round(float(x), 2)
        row[f"y{i}"] = round(float(y), 2)
    return row


def write_record(det_dir: Path, stem: str, engine: str, record: dict) -> None:
    path = det_dir / f"{stem}-{engine}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")


# The shipping Dynamsoft Barcode Reader Python package. It exposes the same
# CaptureVisionRouter API as the Capture Vision bundle, so the tuning below is
# applied directly here instead of importing the legacy common/ runner (which
# still serves the PDF417 / Data Matrix / 1D projects).
DBR_LICENSE = (
    "DLS2eyJoYW5kc2hha2VDb2RlIjoiMjAwMDAxLTE2NDk4Mjk3OTI2MzUiLCJvcmdhbml6YXRpb25JRCI6IjIwMDAwMSIsInNlc3Npb25QYXNzd29yZCI6IndTcGR6Vm05WDJrcEQ5YUoifQ=="
)
DBR_TEMPLATE = "ReadBarcodes_Default"
DBR_TUNING = {
    "scale_down_threshold": 99999,
    "localization_modes": [2, 8, 4, 16, 512, 32, 128, -1],
    "grayscale_enhancement_modes": [8, 2] + [-1] * 6,
}


def run_dynamsoft(images: list[str], root: Path, det_dir: Path,
                  license_key: str | None = None) -> dict:
    """Dynamsoft Barcode Reader bundle: QR-only, full resolution, full localization."""
    import dynamsoft_barcode_reader_bundle as dbr

    code, message = dbr.LicenseManager.init_license(license_key or DBR_LICENSE)
    ok = {dbr.EnumErrorCode.EC_OK}
    if hasattr(dbr.EnumErrorCode, "EC_LICENSE_CACHE_USED"):
        ok.add(dbr.EnumErrorCode.EC_LICENSE_CACHE_USED)
    if code not in ok:
        raise RuntimeError(f"license init failed: {code}, {message}")

    router = dbr.CaptureVisionRouter()
    code, message, settings = router.get_simplified_settings(DBR_TEMPLATE)
    if code != dbr.EnumErrorCode.EC_OK:
        raise RuntimeError(f"get_simplified_settings failed: {code}, {message}")
    settings.barcode_settings.barcode_format_ids = dbr.EnumBarcodeFormat.BF_QR_CODE
    for key, value in DBR_TUNING.items():
        setattr(settings.barcode_settings, key, value)
    code, message = router.update_settings(DBR_TEMPLATE, settings)
    if code != dbr.EnumErrorCode.EC_OK:
        raise RuntimeError(f"update_settings failed: {code}, {message}")

    for index, name in enumerate(images, 1):
        stem = Path(name).with_suffix("").as_posix()
        bgr = load_bgr(root / "images" / name)
        begin = time.perf_counter_ns()
        captured = router.capture(bgr, DBR_TEMPLATE)
        ms = elapsed_ms(begin)
        rows = []
        if captured.get_error_code() == dbr.EnumErrorCode.EC_OK:
            for item in captured.get_items():
                quad = item.get_location().points
                raw = item.get_bytes() or b""
                row = {
                    "barcodeFormat": item.get_format_string(),
                    "barcodeText": item.get_text(),
                    "barcodeBytes": raw.decode("utf-8", errors="replace").encode("utf-16-be").hex(),
                    "confidence": item.get_confidence(),
                }
                for i, point in enumerate(quad[:4], 1):
                    row[f"x{i}"] = point.x
                    row[f"y{i}"] = point.y
                rows.append(row)
        record = {"results": rows, "elapsedTime": ms}
        if captured.get_error_code() != dbr.EnumErrorCode.EC_OK:
            record["error"] = captured.get_error_string() if hasattr(captured, "get_error_string") else "capture failed"
        write_record(det_dir, stem, "Dynamsoft", record)
        if index % 100 == 0 or index == len(images):
            print(f"  Dynamsoft {index}/{len(images)}", flush=True)
    return {
        "version": f"dynamsoft-barcode-reader-bundle {getattr(dbr, '__version__', '11.6.6000')}",
        "settings": {
            "template": DBR_TEMPLATE,
            "format": "BF_QR_CODE",
            "tuning": "accuracy",
            "details": DBR_TUNING,
        },
    }


def run_zxing(images: list[str], root: Path, det_dir: Path) -> dict:
    """zxing-cpp: QR-only, multiple codes per image, rotation/inversion/downscale on."""
    import zxingcpp

    opts = {
        "formats": zxingcpp.QRCode,
        "try_rotate": True,
        "try_downscale": True,
        "try_invert": True,
        "try_denoise": True,
    }
    for index, name in enumerate(images, 1):
        stem = Path(name).with_suffix("").as_posix()
        bgr = load_bgr(root / "images" / name)
        begin = time.perf_counter_ns()
        found = zxingcpp.read_barcodes(bgr, **opts)
        ms = elapsed_ms(begin)
        results = []
        for item in found:
            p = item.position
            quad = [(p.top_left.x, p.top_left.y), (p.top_right.x, p.top_right.y),
                    (p.bottom_right.x, p.bottom_right.y), (p.bottom_left.x, p.bottom_left.y)]
            results.append(make_row("QR_CODE", item.text, quad))
        write_record(det_dir, stem, "ZXing", {"results": results, "elapsedTime": ms})
        if index % 100 == 0 or index == len(images):
            print(f"  ZXing {index}/{len(images)}", flush=True)
    return {
        "version": getattr(zxingcpp, "__version__", "3.2.0.post1"),
        "settings": {"formats": "QRCode", "try_rotate/try_downscale/try_invert/try_denoise": True,
                     "multiple_barcodes": True},
    }


def run_zbar(images: list[str], root: Path, det_dir: Path) -> dict:
    """pyzbar: QR-only filter; decode() owns the PIL->grayscale conversion."""
    from PIL import Image
    from pyzbar.pyzbar import ZBarSymbol, decode

    import importlib.metadata as md

    for index, name in enumerate(images, 1):
        stem = Path(name).with_suffix("").as_posix()
        pil = Image.open(root / "images" / name)
        begin = time.perf_counter_ns()
        found = decode(pil, symbols=[ZBarSymbol.QRCODE])
        ms = elapsed_ms(begin)
        results = []
        for item in found:
            pts = list(item.polygon)
            if len(pts) < 4:
                r = item.rect
                pts = [(r.left, r.top), (r.left + r.width, r.top),
                       (r.left + r.width, r.top + r.height), (r.left, r.top + r.height)]
            quad = [(p.x, p.y) for p in pts[:4]]
            results.append(make_row("QRCODE", item.data.decode("utf-8", errors="replace"), quad))
        write_record(det_dir, stem, "ZBar", {"results": results, "elapsedTime": ms})
        if index % 100 == 0 or index == len(images):
            print(f"  ZBar {index}/{len(images)}", flush=True)
    return {
        "version": f"pyzbar {md.version('pyzbar')} / libzbar",
        "settings": {"symbols": "QRCODE only"},
    }


def run_opencv_wechat(images: list[str], root: Path, det_dir: Path) -> dict:
    """opencv-contrib-python wechat_qrcode, models embedded in the official wheel."""
    import cv2

    detector = cv2.wechat_qrcode_WeChatQRCode()
    for index, name in enumerate(images, 1):
        stem = Path(name).with_suffix("").as_posix()
        bgr = load_bgr(root / "images" / name)
        begin = time.perf_counter_ns()
        texts, points = detector.detectAndDecode(bgr)
        ms = elapsed_ms(begin)
        results = []
        for text, quad in zip(texts, points):
            pts = [(float(p[0]), float(p[1])) for p in quad[:4]]
            results.append(make_row("QRCode", text, pts))
        write_record(det_dir, stem, "OpenCV WeChat", {"results": results, "elapsedTime": ms})
        if index % 100 == 0 or index == len(images):
            print(f"  OpenCV WeChat {index}/{len(images)}", flush=True)
    return {
        "version": f"opencv-contrib-python {cv2.__version__}",
        "settings": {"wechat_qrcode_WeChatQRCode": "default, bundled detect/sr models"},
    }


PYTHON_ENGINES = {
    "Dynamsoft": run_dynamsoft,
    "ZXing": run_zxing,
    "ZBar": run_zbar,
    "OpenCV WeChat": run_opencv_wechat,
}
