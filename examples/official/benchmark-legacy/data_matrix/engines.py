"""Engine backends for the Data Matrix benchmark.

Three engines, all with a Python API:
  Dynamsoft Barcode Reader  dynamsoft-barcode-reader-bundle 11.6.6000
  libdmtx                   pylibdmtx 0.1.10 (libdmtx 0.7.5)
  ZXing                     zxing-cpp 3.2.0.post1

Dynamsoft is measured twice: the stock `ReadBarcodes_Default` preset and the
tuned Data Matrix scenario (expected barcode count 10, full localization,
full-resolution input). The other two engines expose no equivalent tuning.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

ENGINE_NAMES = ("Dynamsoft (default)", "Dynamsoft (tuned)", "libdmtx", "zxing-cpp")
RECORD_SLUGS = {
    "Dynamsoft (default)": "dynamsoft_default",
    "Dynamsoft (tuned)": "dynamsoft_tuned",
    "libdmtx": "libdmtx",
    "zxing-cpp": "zxing",
}

DBR_LICENSE = (
    "DLS2eyJoYW5kc2hha2VDb2RlIjoiMjAwMDAxLTE2NDk4Mjk3OTI2MzUiLCJvcmdhbml6YXRpb25JRCI6IjIwMDAwMSIsInNlc3Npb25wYXNzd29yZCI6IndTcGR6Vm05WDJrcEQ5YUoifQ=="
)
DBR_TEMPLATE = "ReadBarcodes_Default"
DBR_TUNING = {
    "expected_barcodes_count": 10,
    "localization_modes": [2, 8, 4, 16, 512, 32, 128, -1],
    "scale_down_threshold": 99999,
}


def load_bgr(path: Path):
    import cv2
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        import numpy as np
        from PIL import Image
        image = cv2.cvtColor(np.asarray(Image.open(path).convert("RGB")), cv2.COLOR_RGB2BGR)
    return image


def load_pil(path: Path):
    from PIL import Image
    return Image.open(path)


def write_record(det_dir: Path, stem: str, engine: str, record: dict) -> None:
    path = det_dir / f"{stem}-{engine}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")


def elapsed_ms(begin_ns: int) -> float:
    return round((time.perf_counter_ns() - begin_ns) / 1_000_000.0, 2)


def make_row(fmt: str, text: str, quad: list[tuple[float, float]]) -> dict[str, Any]:
    row: dict[str, Any] = {
        "barcodeFormat": fmt,
        "barcodeText": text or "",
        "barcodeBytes": (text or "").encode("utf-16-be").hex(),
    }
    for i, (x, y) in enumerate(quad[:4], 1):
        row[f"x{i}"] = round(float(x), 2)
        row[f"y{i}"] = round(float(y), 2)
    return row


def make_dynamsoft_router(dbr, tuning: str):
    router = dbr.CaptureVisionRouter()
    code, message, settings = router.get_simplified_settings(DBR_TEMPLATE)
    if code != dbr.EnumErrorCode.EC_OK:
        raise RuntimeError(f"get_simplified_settings failed: {code}, {message}")
    settings.barcode_settings.barcode_format_ids = dbr.EnumBarcodeFormat.BF_DATAMATRIX
    if tuning == "tuned":
        for key, value in DBR_TUNING.items():
            setattr(settings.barcode_settings, key, value)
    code, message = router.update_settings(DBR_TEMPLATE, settings)
    if code != dbr.EnumErrorCode.EC_OK:
        raise RuntimeError(f"update_settings failed: {code}, {message}")
    return router


def run_dynamsoft(images: list[str], root: Path, det_dir: Path, tuning: str,
                  license_key: str | None = None) -> dict:
    import dynamsoft_barcode_reader_bundle as dbr

    code, message = dbr.LicenseManager.init_license(license_key or DBR_LICENSE)
    ok = {dbr.EnumErrorCode.EC_OK}
    if hasattr(dbr.EnumErrorCode, "EC_LICENSE_CACHE_USED"):
        ok.add(dbr.EnumErrorCode.EC_LICENSE_CACHE_USED)
    if code not in ok:
        raise RuntimeError(f"license init failed: {code}, {message}")

    router = make_dynamsoft_router(dbr, tuning)
    label = "Dynamsoft (tuned)" if tuning == "tuned" else "Dynamsoft (default)"
    for index, name in enumerate(images, 1):
        bgr = load_bgr(root / "images" / name)
        begin = time.perf_counter_ns()
        captured = router.capture(bgr, DBR_TEMPLATE)
        ms = elapsed_ms(begin)
        rows = []
        if captured.get_error_code() == dbr.EnumErrorCode.EC_OK:
            for item in captured.get_items():
                points = item.get_location().points
                rows.append(make_row("DataMatrix", item.get_text(),
                                     [(p.x, p.y) for p in points[:4]]))
        write_record(det_dir, Path(name).with_suffix("").as_posix(), RECORD_SLUGS[label],
                     {"results": rows, "elapsedTime": ms})
        if index % 10 == 0 or index == len(images):
            print(f"  {label} {index}/{len(images)}", flush=True)
    return {
        "version": f"dynamsoft-barcode-reader-bundle {getattr(dbr, '__version__', '11.6.6000')}",
        "settings": {"template": DBR_TEMPLATE, "format": "BF_DATAMATRIX",
                     "tuning": tuning,
                     "details": DBR_TUNING if tuning == "tuned" else {}},
    }


def run_libdmtx(images: list[str], root: Path, det_dir: Path) -> dict:
    import setuptools  # pylibdmtx 0.1.10 imports distutils.version
    from pylibdmtx.pylibdmtx import decode
    import importlib.metadata as md

    for index, name in enumerate(images, 1):
        pil = load_pil(root / "images" / name)
        height = pil.size[1]
        begin = time.perf_counter_ns()
        found = decode(pil, timeout=8000)
        ms = elapsed_ms(begin)
        rows = []
        for item in found:
            rect = item.rect
            xs = sorted((rect.left, rect.left + rect.width))
            ys = sorted((height - rect.top, height - (rect.top + rect.height)))
            quad = [(xs[0], ys[0]), (xs[1], ys[0]), (xs[1], ys[1]), (xs[0], ys[1])]
            rows.append(make_row("DataMatrix", item.data.decode("utf-8", errors="replace"), quad))
        write_record(det_dir, Path(name).with_suffix("").as_posix(), RECORD_SLUGS["libdmtx"],
                     {"results": rows, "elapsedTime": ms})
        if index % 10 == 0 or index == len(images):
            print(f"  libdmtx {index}/{len(images)}", flush=True)
    return {"version": f"pylibdmtx {md.version('pylibdmtx')} / libdmtx 0.7.5",
            "settings": {"timeout_ms": 8000, "format": "DataMatrix"}}


def run_zxing(images: list[str], root: Path, det_dir: Path) -> dict:
    import zxingcpp

    for index, name in enumerate(images, 1):
        # Pass a BGR array, not a PIL image: the numpy path skips zxing-cpp's
        # internal PIL conversion and matches how the QR runner times it.
        bgr = load_bgr(root / "images" / name)
        begin = time.perf_counter_ns()
        found = zxingcpp.read_barcodes(bgr, formats=zxingcpp.DataMatrix)
        ms = elapsed_ms(begin)
        rows = []
        for item in found:
            p = item.position
            quad = [(p.top_left.x, p.top_left.y), (p.top_right.x, p.top_right.y),
                    (p.bottom_right.x, p.bottom_right.y), (p.bottom_left.x, p.bottom_left.y)]
            rows.append(make_row("DataMatrix", item.text, quad))
        write_record(det_dir, Path(name).with_suffix("").as_posix(), RECORD_SLUGS["zxing-cpp"],
                     {"results": rows, "elapsedTime": ms})
        if index % 10 == 0 or index == len(images):
            print(f"  zxing-cpp {index}/{len(images)}", flush=True)
    return {"version": f"zxing-cpp {getattr(zxingcpp, '__version__', '3.2.0.post1')}",
            "settings": {"format": "DataMatrix", "defaults": True}}


PYTHON_ENGINES = {
    "Dynamsoft (default)": lambda i, r, d, _: run_dynamsoft(i, r, d, "default"),
    "Dynamsoft (tuned)": lambda i, r, d, _: run_dynamsoft(i, r, d, "tuned"),
    "libdmtx": lambda i, r, d, _: run_libdmtx(i, r, d),
    "zxing-cpp": lambda i, r, d, _: run_zxing(i, r, d),
}
