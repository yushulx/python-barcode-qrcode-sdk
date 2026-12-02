# Data Matrix — three-engine benchmark

Article: [Data Matrix SDK Benchmark 2026](https://www.dynamsoft.com/codepool/data-matrix-reading-benchmark-and-comparison.html)

Dynamsoft Barcode Reader, libdmtx and zxing-cpp on the public 57-image /
112-code Data Matrix dataset. The dataset comes from
[a published localization study](https://www.mdpi.com/2313-433X/7/9/163/htm)
and has four result groups: synthetic (DMX1), Internet (DMX5), industrial
(DMX2 + DMX3) and hard industrial DPM (DMX6).

## Engines

| Engine | Version used | Runtime | Notes |
|:---|:---|:---|:---|
| Dynamsoft Barcode Reader | `dynamsoft-barcode-reader-bundle` 11.6.6000 | Python | Stock `ReadBarcodes_Default` and a tuned Data Matrix scenario |
| libdmtx | libdmtx 0.7.5 via `pylibdmtx` 0.1.10 | Python | `timeout=8000`; y coordinates flipped to top-left origin |
| zxing-cpp | `zxing-cpp` 3.2.0.post1 | Python | `formats=DataMatrix`, defaults otherwise |

All three expose a Python API, so the whole comparison runs in one process with
the same image loader and timer. Only `capture()` / `decode()` is timed; image
I/O and conversion are outside the timer.

## Run

```bash
cd examples/official/benchmark-legacy/data_matrix
python -m pip install -r requirements.txt

python ../common/download_dataset.py --project DataMatrix --output ../datasets/DataMatrix
python benchmark_all.py --dataset ../datasets/DataMatrix --output results/run_2026
python make_charts.py --summary results/run_2026/summary.json \
  --images-dir D:/code/codepool/img/2026/datamatrix_benchmark
```

`benchmark_all.py` options: `--engines <name ...>`, `--limit N` (smoke test),
`--license-key-file`, `--summary-only`.

**Windows note for libdmtx:** the pylibdmtx wheel ships `libdmtx-64.dll` but not
its VC++/iconv dependencies. If `load_libdmtx()` raises
`FileNotFoundError: libdmtx-64.dll`, copy `msvcr120.dll` and `libiconv.dll`
(from the pyzbar package) into `Lib/site-packages/pylibdmtx/`, renaming the
latter to `libiconv-2.dll`.

**Python 3.12+ note:** pylibdmtx 0.1.10 imports `distutils.version`, so
`import setuptools` must run before importing it. `engines.py` does this.

## Metric

Reading rate is one-to-one: a returned result counts only when its axis-aligned
bounding box overlaps a ground-truth code by more than `0.20` **and** the
decoded text matches, and each ground-truth code can absorb at most one result.
A phantom code on textured metal therefore cannot inflate a score.

```
reading rate = correct one-to-one matches / ground-truth codes
precision    = (returned results - unmatched results) / returned results
average time = mean decode-call wall time / image
```

## Results

| Engine | Correct / 112 | Reading rate | Precision | Avg time |
|:---|---:|---:|---:|---:|
| Dynamsoft (stock preset) | 95 | 84.82% | 100.00% | 11.15 ms |
| **Dynamsoft (tuned)** | **112** | **100%** | 100.00% | 50.58 ms |
| libdmtx | 96 | 85.71% | 98.97% | 2203.61 ms |
| zxing-cpp | 73 | 65.18% | 91.25% | 4.11 ms |

### By category

| Category | Codes | Dynamsoft | libdmtx | zxing-cpp |
|:---|---:|---:|---:|---:|
| Synthetic | 21 | 18 (85.71%) | 14 (66.67%) | **21 (100%)** |
| Internet | 41 | **41 (100%)** | 40 (97.56%) | 34 (82.93%) |
| Industrial (DPM) | 35 | 23 (65.71%) | **28 (80.00%)** | 8 (22.86%) |
| Hard industrial | 15 | 13 (86.67%) | **14 (93.33%)** | 10 (66.67%) |
| **Total** | **112** | 95 (84.82%) | **96 (85.71%)** | 73 (65.18%) |

The tuned Dynamsoft column is the only configuration that reaches 100%; on
stock settings libdmtx edges Dynamsoft by one code. The reading-rate and
by-category charts plot both Dynamsoft configurations alongside the other two
engines. `common/benchmark_dynamsoft.py` can still run the Dynamsoft-only
column, but the article's numbers come from this runner.

## Reproducibility

| What | Where |
|:---|:---|
| Dataset | `project_manifest.json` (811 B, SHA-256 `fc038a713cd3…`) + `results.zip` (158,701 B, SHA-256 `25a889f203a2…`) on the [project page](https://www.dynamsoft.com/barcode-dataset/benchmark/project/DataMatrix) |
| Committed aggregates | [`results/summary_2026.json`](results/summary_2026.json), [`results/engine_metadata_2026.json`](results/engine_metadata_2026.json) |
| Per-image output | `results/run_*/<engine>/detection_results/<stem>-<engine>.json` (228 files, gitignored) |
| Charts | [`make_charts.py`](make_charts.py) regenerates `reading_rate_barcodes.svg`, `average_time.svg` and `reading_rate_by_category.svg` |

Test machine: Windows 11 (10.0.26200), Intel i5-13400F, 32 GB RAM,
Python 3.14.4.
