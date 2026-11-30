"""Load the Dynamsoft synthetic barcode corpus as benchmark test cases.

The corpus is published with the benchmark runner at
https://github.com/Dynamsoft/datasets-from-dynamsoft/tree/main/synthetic-benchmark

Point ``--dataset`` at a checkout of ``synthetic-benchmark/dataset-by-format``.
``manifest.jsonl`` is the only source of images and ground truth, so every
library in this project is scored against the same annotated symbols.
"""

import json
import os
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from .benchmark_framework import TestCase

CHALLENGING_SCENARIOS = {
    "perspective", "blur", "blur_stack", "motion_blur", "low_resolution",
    "low_contrast", "noise", "occlusion", "jpeg_compression", "glare",
    "uneven_lighting", "module_size", "high_density", "combined",
    "frame_crop", "frame_rotation", "frame_perspective", "frame_low_contrast",
    "frame_padding",
}
ANGLED_SCENARIOS = {"rotation", "frame_rotation"}


def default_dataset() -> Path:
    """Best guess at a local corpus checkout, used when --dataset is omitted.

    Checks ``SYNTHETIC_BENCHMARK_DATASET`` first, then a checkout next to this
    project, then the conventional clone location.
    """
    override = os.environ.get("SYNTHETIC_BENCHMARK_DATASET")
    candidates = [Path(override)] if override else []
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidates.append(parent / "datasets-from-dynamsoft" / "synthetic-benchmark" / "dataset-by-format")
        candidates.append(parent / "dataset-by-format")
    candidates.append(Path("D:/datasets-from-dynamsoft/synthetic-benchmark/dataset-by-format"))
    for candidate in candidates:
        if (candidate / "manifest.jsonl").exists():
            return candidate
    return Path("dataset-by-format")


def classify(sample: Dict) -> str:
    """Map a manifest scenario onto the buckets the analyzer understands."""
    count = len(sample["ground_truth"])
    if count == 0:
        return "control"
    if count > 1:
        return "multiple"
    if sample["scenario"] in ANGLED_SCENARIOS:
        return "angled"
    if sample["scenario"] in CHALLENGING_SCENARIOS:
        return "challenging"
    return "single"


def load_manifest(dataset_dir: Path) -> List[Dict]:
    manifest = Path(dataset_dir) / "manifest.jsonl"
    if not manifest.exists():
        raise FileNotFoundError(
            f"{manifest} is missing. Clone "
            "https://github.com/Dynamsoft/datasets-from-dynamsoft and point "
            "--dataset at synthetic-benchmark/dataset-by-format.")
    with manifest.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle]


def to_test_case(sample: Dict, dataset_dir: Path) -> TestCase:
    truth = sample["ground_truth"]
    test_type = classify(sample)
    metadata = {
        "test_type": test_type,
        "scenario": sample["scenario"],
        "severity": sample["severity"],
        "effects": sample["effects"],
        "format_group": sample["format_group"],
        "background": sample["background"],
        "formats": [item["format"] for item in truth],
        "ground_truth": truth,
        "source": "synthetic-benchmark",
        "degradations_list": sample["effects"],
        "barcode_count": len(truth),
    }
    return TestCase(
        test_id=sample["sample_id"],
        image_path=str(Path(dataset_dir) / sample["relative_path"]),
        expected_barcodes=[item["text"] for item in truth],
        expected_formats=[item["format"] for item in truth],
        rotation_angle=0.0,
        barcode_count=len(truth),
        test_type=test_type,
        metadata=metadata,
    )


def load_test_cases(dataset_dir: Path, limit: int = 0,
                    scenarios: Optional[Iterable[str]] = None) -> List[TestCase]:
    """Read the manifest and return test cases in manifest order."""
    wanted = set(scenarios) if scenarios else None
    cases: List[TestCase] = []
    for sample in load_manifest(dataset_dir):
        if wanted and sample["scenario"] not in wanted:
            continue
        cases.append(to_test_case(sample, dataset_dir))
        if limit and len(cases) >= limit:
            break
    return cases


def summarize(cases: List[TestCase]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for case in cases:
        counts[case.test_type] = counts.get(case.test_type, 0) + 1
    counts["images"] = len(cases)
    counts["symbols"] = sum(len(case.expected_barcodes) for case in cases)
    return counts
