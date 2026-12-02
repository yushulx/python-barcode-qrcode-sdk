"""Regenerate the Data Matrix article charts from summary.json.

    python make_charts.py --summary results/dm_2026/summary.json \
        --images-dir D:/code/codepool/img/2026/datamatrix_benchmark

Writes reading_rate_barcodes.svg, average_time.svg and
reading_rate_by_category.svg with the same matplotlib layout as the published
figures.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ENGINES = ("Dynamsoft (default)", "libdmtx", "zxing-cpp")
LABELS = ("Dynamsoft", "LibDMTX", "ZxingCPP")
CATEGORIES = (
    ("synthetic", "Synthetic"),
    ("internet", "Internet"),
    ("industrial", "Industrial (DPM)"),
    ("hard_industrial", "Hard industrial"),
)
COLORS = ("#4C72B0", "#DD8452", "#55A868")
plt.rcParams["svg.hashsalt"] = "datamatrix-benchmark"
plt.rcParams["font.family"] = "DejaVu Sans"


def style(ax):
    ax.grid(axis="y", color="#e6e6e6", linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(labelsize=11)


def save(fig, destination: Path) -> None:
    fig.tight_layout()
    fig.savefig(destination, format="svg", bbox_inches="tight",
                metadata={"Date": None, "Creator": None})
    plt.close(fig)
    print("wrote", destination)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--summary", required=True)
    ap.add_argument("--images-dir", required=True,
                    help="codepool img/2026/datamatrix_benchmark")
    args = ap.parse_args()

    summary = json.loads(Path(args.summary).read_text(encoding="utf-8"))
    out = Path(args.images_dir)
    out.mkdir(parents=True, exist_ok=True)
    engines = summary["engines"]

    # 1. Overall reading rate
    values = [engines[e]["overall"]["readingRate"] for e in ENGINES]
    fig, ax = plt.subplots(figsize=(9.41, 4))
    bars = ax.bar(LABELS, values, color=COLORS[0], width=0.5)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 2,
                f"{value:.2f}%", ha="center", fontsize=11)
    ax.set_ylim(0, 100)
    ax.set_title("Reading Rate", fontsize=14)
    style(ax)
    save(fig, out / "reading_rate_barcodes.svg")

    # 2. Average time (log scale — libdmtx is orders of magnitude slower)
    times = [engines[e]["overall"]["averageTime"] for e in ENGINES]
    fig, ax = plt.subplots(figsize=(9.41, 4))
    bars = ax.bar(LABELS, times, color=COLORS[0], width=0.5)
    ax.set_yscale("log")
    ax.set_ylim(1, max(times) * 2)
    for bar, value in zip(bars, times):
        ax.text(bar.get_x() + bar.get_width() / 2, value * 1.15,
                f"{value:.1f} ms", ha="center", fontsize=11)
    ax.set_title("Average Time per Image (log scale)", fontsize=14)
    style(ax)
    save(fig, out / "average_time.svg")

    # 3. Reading rate by category
    x = np.arange(len(CATEGORIES))
    width = 0.26
    fig, ax = plt.subplots(figsize=(9.41, 4.2))
    for index, engine in enumerate(ENGINES):
        values = [engines[engine]["categories"][key]["readingRate"]
                  for key, _ in CATEGORIES]
        ax.bar(x + (index - 1) * width, values, width,
               label=LABELS[index], color=COLORS[index])
    ax.set_xticks(x)
    ax.set_xticklabels([label for _, label in CATEGORIES])
    ax.set_ylim(0, 100)
    ax.set_title("Reading Rate by Category", fontsize=14)
    ax.legend(frameon=False, fontsize=11, ncol=3,
              loc="upper center", bbox_to_anchor=(0.5, -0.12))
    style(ax)
    save(fig, out / "reading_rate_by_category.svg")


if __name__ == "__main__":
    main()
