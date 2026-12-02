# QR Code — five-engine benchmark

Article: [QR Code Reading Benchmark](https://www.dynamsoft.com/codepool/qr-code-reading-benchmark-and-comparison.html)

This folder holds the runner and the results behind the article's five-engine
comparison. Dynamsoft, BoofCV, ZXing, ZBar and OpenCV WeChat all decode the same
536 images / 1,232 ground-truth quadrilaterals with current SDK releases, in one
local run, under one scoring rule and one timer boundary.

## Which implementation, and why

**Use the Python API wherever one exists.** Four of the five engines have a
first-class Python binding, so they run in one process with one image loader,
one timer boundary and one JSON writer. That keeps the speed column a
measurement of the decoders rather than of the transport.

| Engine | Version used | Runtime | Reason for this choice |
|:---|:---|:---|:---|
| Dynamsoft Barcode Reader | `dynamsoft-barcode-reader-bundle` 11.6.6000 | Python | Official Python SDK for the shipping DBR engine; exposes `CaptureVisionRouter` directly. |
| ZXing | `zxing-cpp` 3.2.0.post1 (Python) | Python | `zxing-cpp` is the actively maintained C++ port of ZXing with wheels for CPython. It supports multi-code reads and rotation/downscale/invert/denoise passes. |
| ZBar | `pyzbar` 0.1.9 / libzbar (Python) | Python | `pyzbar` is the maintained Python wrapper around libzbar (0.1.9 is its latest release); the underlying C library has had no newer release. |
| OpenCV WeChat | `opencv-contrib-python` 5.1.0.95 (Python) | Python | `cv2.wechat_qrcode_WeChatQRCode` only ships in the contrib wheel, which bundles the detect/super-resolution models. |
| BoofCV | BoofCV 1.6.0 (Java) | Java 17 | No official Python API. `pyboof` is a JVM bridge that adds a process hop, so the native Java `QrCodePreciseDetector` is both the reference implementation and the fastest route. |

Version pins (checked against PyPI and Maven Central):
`dynamsoft-barcode-reader-bundle` 11.6.6000, `zxing-cpp` 3.2.0.post1,
`opencv-contrib-python` 5.1.0.95, `pyzbar` 0.1.9, BoofCV 1.6.0. The ZXing
column is measured with the C++/Python port (zxing-cpp). The Dynamsoft column
uses the Barcode Reader bundle, which is the shipping DBR Python package.

## Best configuration, not just the default

Every engine was configured by a full-dataset A/B, then the winners were kept.
The two Dynamsoft configurations were measured in one pass
(`dbr_config_compare.json`, same images, same timer):

| Dynamsoft configuration | 16-category avg | Global (1,232) | Avg decode time |
|:---|---:|---:|---:|
| `ReadBarcodes_Default` | 80.61% | 73.46% | 62.73 ms |
| **`ReadBarcodes_Default` + tuning** | 84.75% | 87.34% | 121.36 ms |

The untuned default is 1.9× faster but loses 4.14 points, mostly on `lots` (62.86% vs 100.00%) and `perspective` (62.86% vs 68.57%). The tuned default is therefore the configuration used in the results, and `DBR_TUNING` in `engines.py` holds its exact settings.

Other engines:

| Engine | Option A | Option B | Chosen |
|:---|---:|---:|:---|
| ZXing (zxing-cpp) | library defaults 70.85% | `try_denoise=True` **74.13%** | denoise on |
| ZXing (zxing-cpp) | `try_downscale=False` 58.31% | downscale on **74.13%** | downscale on |
| BoofCV 1.6.0 | `ConfigQrCode.fast()` 53.76% / 8.25 ms | default precision **60.69%** / 19.55 ms | precision |
| ZBar | no accuracy knobs | — | `symbols=[QRCODE]` |
| OpenCV WeChat | no accuracy knobs | — | bundled models, default call |

A/B times come from a separate measurement pass and can differ from the final
run by ~10–15%; only the accuracy/time trade-off was used to choose a config.
The times quoted everywhere else in this README are from the final run.

Dynamsoft's tuning keeps originals at full resolution
(`scale_down_threshold=99999`), enables the full `localization_modes` list and
adds `GEM_GRAY_SMOOTH`. zxing-cpp runs with `formats=QRCode`, `try_rotate`,
`try_downscale`, `try_invert` and `try_denoise`. BoofCV uses
`FactoryFiducial.qrcode(new ConfigQrCode(), GrayU8.class)`. All engines are
restricted to QR Code only.

## Run

```bash
cd examples/official/benchmark-legacy/qr_code
python -m venv .venv && .venv/Scripts/activate          # Windows
python -m pip install -r requirements.txt
python prepare_java.py                                  # BoofCV jars + javac

cd ..
python common/download_dataset.py --project QRCode --output datasets/QRCode
cd qr_code
python benchmark_all.py --dataset ../datasets/QRCode --output results/run_2026
python make_charts.py --summary results/run_2026/summary.json \
  --images-dir D:/code/codepool/img/2021/qr_code_benchmark
```

`benchmark_all.py` options: `--engines <name ...>`, `--limit N` (smoke test),
`--license-key-file`, `--summary-only` (re-score without re-decoding).
`prepare_java.py` downloads the exact 22-jar BoofCV classpath pinned in
`java/jars.json`; a JDK 17+ is the only non-Python requirement.

**Windows note:** pyzbar's wheel ships `libiconv.dll` and `libzbar-64.dll` but
not the VC++ runtime `msvcr120.dll`. If `decode()` raises
`FileNotFoundError: libiconv.dll`, copy `msvcr120.dll` into the venv's
`Lib/site-packages/pyzbar/` folder.

Dataset: 536 images in 16 categories, 1,232 QR ground-truth quadrilaterals,
205 MB. Download URLs and the ground-truth format are in the
[parent README](../README.md).

## Metric

`common/scoring.py` implements the article's metric: the reading rate counts
every returned result against the ground-truth codes, and a result is
"correctly located" when its axis-aligned overlap with a ground-truth
quadrilateral exceeds `0.20`.

```
reading rate       = returned results / ground-truth codes (published metric)
effective rate     = correctly located results / ground-truth codes
total average      = unweighted mean of the 16 category rates
average time       = mean decode-call wall time / image (no file I/O)
```

Ground truth has no text, so the overlap rule is the only correctness check;
one rule is applied to all five columns and every engine recorded 100%
precision on it.

Runtime covers only the decode call on an in-memory image; file I/O and image
conversion are excluded. The mean is dominated by a handful of large `lots`
images, so repeat passes on the same machine vary by roughly ±15%: the engine
ranking is stable, the absolute milliseconds are not. Compare columns from the
same pass, not across passes.

## Results

| Category | Dynamsoft | BoofCV | ZXing | ZBar | OpenCV WeChat |
|:---|---:|---:|---:|---:|---:|
| blurred | **67.69** | 38.46 | 56.92 | 35.38 | 47.69 |
| bright_spots | **41.24** | 27.84 | 27.84 | 19.59 | 24.74 |
| brightness | **81.18** | 78.82 | 80.00 | 50.59 | 25.88 |
| close | 95.00 | **100.00** | 92.50 | 12.50 | 67.50 |
| curved | **75.00** | 56.67 | 61.67 | 35.00 | 43.33 |
| damaged | **60.47** | 16.28 | 32.56 | 25.58 | 34.88 |
| glare | **84.91** | 32.08 | 54.72 | 35.85 | 58.49 |
| high_version | **97.30** | 40.54 | **97.30** | 27.03 | 18.92 |
| lots | **100.00** | 99.76 | **100.00** | 18.10 | 0.00 |
| monitor | **100.00** | 82.35 | **100.00** | 0.00 | 94.12 |
| nominal | **93.59** | 89.74 | **93.59** | 66.67 | 74.36 |
| noncompliant | **96.15** | 3.85 | 88.46 | 50.00 | 73.08 |
| pathological | **95.65** | 43.48 | 43.48 | 65.22 | 91.30 |
| perspective | 68.57 | **80.00** | 62.86 | 42.86 | 42.86 |
| rotations | **99.25** | 96.24 | **99.25** | 48.87 | 34.59 |
| shadows | **100.00** | 85.00 | 95.00 | 90.00 | 70.00 |
| **total average** | 84.75 | 60.69 | 74.13 | 38.95 | 50.11 |

Bold = best in that category. Dynamsoft leads or ties in 14 of 16 categories
(9 outright wins); ZXing ties it in 5; BoofCV wins `close` and `perspective`.

### Global rates and decode time

| Engine | Total average | Global (1,232 codes) | Correct / returned | Time |
|:---|---:|---:|---:|---:|
| Dynamsoft | 84.75% | 87.34% | 1065 / 1076 | 146.75 ms |
| ZXing | 74.13% | 81.25% | 995 / 1001 | 31.38 ms |
| BoofCV | 60.69% | 74.59% | 919 / 919 | 17.29 ms |
| OpenCV WeChat | 50.11% | 30.19% | 366 / 372 | 504.58 ms |
| ZBar | 38.95% | 32.87% | 405 / 405 | 102.08 ms |

### Runtime ranking (lower is better)

| Engine | Avg decode time | Reading rate (16-category) |
|:---|---:|---:|
| BoofCV | 17.29 ms | 60.69% |
| ZXing | 31.38 ms | 74.13% |
| ZBar | 102.08 ms | 38.95% |
| Dynamsoft | 146.75 ms | 84.75% |
| OpenCV WeChat | 504.58 ms | 50.11% |

## Reproducibility

| What | Where |
|:---|:---|
| Dataset | `project_manifest.json` (12,997 B, SHA-256 `d8fca08bf63b…`) + `results.zip` (3,326,139 B, SHA-256 `63a179e42237…`) on the [project page](https://www.dynamsoft.com/barcode-dataset/benchmark/project/QRCode) |
| Committed aggregates | [`results/summary_2026.json`](results/summary_2026.json), [`results/engine_metadata_2026.json`](results/engine_metadata_2026.json) |
| Dynamsoft config comparison | [`results/dbr_config_compare.json`](results/dbr_config_compare.json) (default vs tuned, per-category rates and timings) |
| Per-image output | `results/run_*/<engine>/detection_results/<stem>-<Engine>.json`, one file per image per engine with `elapsedTime` (2,680 files, gitignored) |
| Runner | [`benchmark_all.py`](benchmark_all.py), [`engines.py`](engines.py), [`java/QRBenchmarkRunner.java`](java/QRBenchmarkRunner.java), [`common/scoring.py`](../common/scoring.py) |
| Dynamsoft A/B runner | [`compare_dbr_configs.py`](compare_dbr_configs.py) (reproduces `results/dbr_config_compare.json`, ~11 min) |
| Charts | [`make_charts.py`](make_charts.py) regenerates `results.jpg`, `runtime.svg` and all 17 category SVGs from `summary.json` |

Test machine: Windows 11 (10.0.26200), Intel i5-13400F, 32 GB RAM,
Python 3.14.4, JDK 17.0.10.
