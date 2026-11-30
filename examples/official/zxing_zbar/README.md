# Barcode SDK Benchmark on the Synthetic Barcode Corpus

Compare three pip-installable Python barcode readers — **zxing-cpp**, **PyZBar** and
[Dynamsoft Barcode Reader](https://pypi.org/project/dynamsoft-barcode-reader-bundle/) —
on the [Dynamsoft synthetic barcode corpus](https://github.com/Dynamsoft/datasets-from-dynamsoft/tree/main/synthetic-benchmark):
8,000 JPEGs, 11,372 annotated symbols, 24 symbologies, and 200 background-only controls.

Every reader is scored against the same `manifest.jsonl`, so an image counts as a success
only when every annotated payload comes back.

![Python barcode SDK benchmark](https://www.dynamsoft.com/codepool/img/2026/11/python-barcode-benchmark-synthetic-results.png)

## Results

One pass over all 8,000 images on Windows 11 with Python 3.14.4. The HTML report
and charts are in `results/`. The per-image JSON log and CSV are generated locally
when you run the benchmark.

| Reader | Version | Success rate | Mean detection time |
| --- | --- | ---: | ---: |
| Dynamsoft Barcode Reader | 11.6.50.1028 | 84.20% | 53.96 ms |
| ZXing-C++ | 3.1.1 | 48.64% | 16.33 ms |
| PyZBar | 0.1.9 (libzbar 0.10.1) | 34.42% | 20.06 ms |

Success here means every annotated payload in the image came back. The audited harness
also penalizes extra predictions, so it reports 83.76%, 48.15% and 33.21% on the same
8,000 images; the difference is 35, 39 and 97 images that matched everything but returned
one extra prediction.

## Prerequisites

- Python 3.10 or later and the packages in `requirements.txt`:

    ```bash
    pip install -r requirements.txt
    ```

- The synthetic corpus. Clone the dataset repository and point `--dataset` at the corpus
  folder; nothing is downloaded at run time.

    ```powershell
    git clone https://github.com/Dynamsoft/datasets-from-dynamsoft.git D:\datasets-from-dynamsoft
    ```

    The folder you want is `synthetic-benchmark/dataset-by-format`. It contains
    `manifest.jsonl`, `inventory.json`, the per-symbology `images/` folders and the
    `controls/` folder. You can set `SYNTHETIC_BENCHMARK_DATASET` instead of passing
    `--dataset` on every command.

- A Dynamsoft license key in `config/benchmark_config.json`. Get a
  [30-day free trial license](https://www.dynamsoft.com/customer/license/trialLicense/?product=dcv&package=cross-platform).

## Reader configuration

All three readers get one call per image, the same OpenCV array, and no preprocessing or
retry pass, so the numbers measure the libraries rather than a binarization pipeline.

| Reader | Settings |
| --- | --- |
| Dynamsoft Barcode Reader | `ReadBarcodes_Default` preset widened to `BF_ALL`, `expectedBarcodesCount = 0`, one thread per task |
| ZXing-C++ | every format, `try_rotate`, `try_downscale`, `try_invert`, `LocalAverage` binarizer, `Plain` text mode, EAN add-on `Read` |
| PyZBar | `pyzbar.decode(image)` with every symbology the bundled zbar supports; pyzbar exposes no binarizer, rotation or multi-symbol controls |

## Usage

### Simple benchmark (simple.py)

Per-image report in `benchmark.xlsx`: one row per image, the expected payloads, and a
Passed or Failed result for each reader.

```bash
# A single image, with OpenCV windows showing what each reader found
python simple.py -i image.jpg

# The whole corpus, or a folder of your own images
python simple.py -d D:/datasets-from-dynamsoft/synthetic-benchmark/dataset-by-format
```

`simple.py` also accepts a plain folder without a manifest. In that case the expected value
is read from the file name, which is the older convention used by the 170-image Open Food
Facts dataset. The workbook is generated locally and is not committed.

### Full benchmark (run_benchmark.py)

```bash
python run_benchmark.py --dataset D:/datasets-from-dynamsoft/synthetic-benchmark/dataset-by-format
```

Options:

- `--limit N` — score the first N images (smoke test).
- `--scenario clean rotation` — restrict the run to manifest scenarios.
- `--libraries zxing_cpp pyzbar` — run a subset of the configured readers.
- `--no-charts` — skip chart rendering.

The run writes `results/detailed_results.json` (every decode, with timing),
`results/summary_results.csv`, `results/benchmark_report.html` and `results/charts/`.
On the full corpus expect about 12 minutes, dominated by Dynamsoft.

### Interactive walkthrough (advanced.py)

`advanced.py` runs the same three steps — load the manifest, decode every image, analyze
and report — with verbose console output.

```bash
python advanced.py --dataset D:/datasets-from-dynamsoft/synthetic-benchmark/dataset-by-format
```

## Test scenarios

The corpus labels every image with a scenario, a severity and its annotated symbols. The
runner maps them onto the report buckets:

| Bucket | What it contains |
| --- | --- |
| single | clean frames with one symbol |
| multiple | frames with 2–16 symbols |
| angled | `rotation` and `frame_rotation` frames |
| challenging | perspective, blur, noise, low resolution, low contrast, occlusion, glare, JPEG compression and combined effects |
| control | 200 background-only images where an empty response is correct |

## Supported symbologies

| Reader | Symbologies |
| --- | ---: |
| Dynamsoft Barcode Reader | 23 of 24 |
| ZXing-C++ | 16 of 24 |
| PyZBar (bundled zbar 0.10.1) | 11 of 24 |

1D: Codabar, Code 39, Code 93, Code 128, EAN-8, EAN-13, GS1-128, IATA 2 of 5, Interleaved 2 of 5,
MSI, Pharmacode, UPC-A, UPC-E. Postal: KIX, POSTNET, Royal Mail, USPS Intelligent Mail.
2D: Aztec, Data Matrix, DotCode, MaxiCode, Micro QR, PDF417, QR Code.

## Project structure

```
├── simple.py                   # Per-image benchmark with an Excel report
├── run_benchmark.py            # Full corpus benchmark, charts and HTML report
├── advanced.py                 # Same pipeline with verbose console output
├── config/benchmark_config.json
├── src/
│   ├── synthetic_dataset.py    # manifest.jsonl -> test cases
│   ├── barcode_readers.py      # ZXing-C++, PyZBar and Dynamsoft adapters
│   ├── benchmark_framework.py  # timing, matching, result records
│   └── performance_analysis.py # statistics, charts, HTML report
└── results/
```

## Blog

[Python Barcode Library Benchmark: ZXing vs ZBar vs Dynamsoft](https://www.dynamsoft.com/codepool/python-zxing-zbar-barcode.html)
