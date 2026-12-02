"""Regenerate the Codepool QR Code article's charts from summary.json.

    python make_charts.py --summary results/qr_2026/summary.json \
        --images-dir D:/code/codepool/img/2021/qr_code_benchmark

Writes results.jpg (ranked reading-rate table), runtime.svg and the 17
reading-rate-charts/*.svg files. Nothing is hand-edited: every number comes
from the run that produced summary.json.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ENGINES = ("Dynamsoft", "BoofCV", "ZXing", "ZBar", "OpenCV WeChat")
COLORS = {
    "Dynamsoft": "#fe8e14",
    "BoofCV": "#323234",
    "ZXing": "#779aa7",
    "ZBar": "#306877",
    "OpenCV WeChat": "#5a5c60",
}
LABEL_STYLE = {
    "Dynamsoft": ("#333", None),
    "BoofCV": ("#ccc", "#323234"),
    "ZXing": ("#333", None),
    "ZBar": ("#eee", "#306877"),
    "OpenCV WeChat": ("#eee", "#5a5c60"),
}
CHART_CATEGORIES = (
    "blurred", "bright_spots", "brightness", "close", "curved", "damaged",
    "glare", "high_version", "lots", "monitor", "nominal", "noncompliant",
    "pathological", "perspective", "rotations", "shadows",
)
TOP, BOTTOM, LEFT, RIGHT = 60.5, 330.5, 60.0, 540.0
HEIGHT = BOTTOM - TOP
BAR_W = 58.2857


def esc(value: str) -> str:
    return (value.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def nice_max(value: float) -> float:
    for candidate in (10, 20, 50, 100, 200, 300, 500, 750, 1000, 1500,
                      2000, 3000, 5000, 10000, 20000):
        if candidate >= value * 1.05:
            return float(candidate)
    return float(value * 1.2)


def tick_label(value: float) -> str:
    if value >= 1000:
        return f"{value:,.0f}"
    if value == int(value):
        return str(int(value))
    return f"{value:g}"


def svg_chart(values: dict[str, float], axis_max: float, caption: str,
              suffix: str) -> str:
    lines = [
        '<svg width="600" height="400" xmlns="http://www.w3.org/2000/svg" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" version="1.1" baseProfile="full" '
        'viewBox="0 0 600 400">',
        '<rect width="600" height="400" x="0" y="0" id="0" fill="none"></rect>',
    ]
    for i in range(6):
        value = axis_max * i / 5
        y = round(BOTTOM - HEIGHT * i / 5, 1)
        lines.append(f'<path d="M{LEFT:.0f} {y}L{RIGHT:.0f} {y}" fill="none" stroke="#E0E6F1"></path>')
    lines.append(f'<path d="M{LEFT:.0f} {BOTTOM}L{RIGHT:.0f} {BOTTOM}" fill="none" '
                 'stroke="#6E7079" stroke-linecap="round"></path>')
    for i in range(6):
        value = axis_max * i / 5
        y = round(BOTTOM - HEIGHT * i / 5, 1)
        lines.append('<text dominant-baseline="central" text-anchor="end" '
                     'style="font-size:12px;font-family:Microsoft YaHei;" '
                     f'transform="translate(52 {y:.0f})" fill="#6E7079">{tick_label(value)}</text>')
    lines.append('<text dominant-baseline="central" text-anchor="middle" '
                 'style="font-size:12px;font-family:Microsoft YaHei;" xml:space="preserve" '
                 f'y="6" transform="translate(300 338)" fill="#6E7079">{esc(caption)}</text>')

    band = (RIGHT - LEFT) / len(ENGINES)
    bar_x = [LEFT + i * band + (band - BAR_W) / 2 for i in range(len(ENGINES))]
    for engine, x in zip(ENGINES, bar_x):
        h = max(0.0, values[engine] / axis_max * HEIGHT)
        lines.append(f'<path d="M{x:.4f} {BOTTOM}l{BAR_W} 0l0 -{h:.4f}l-{BAR_W} 0Z" '
                     f'fill="{COLORS[engine]}"></path>')
    for engine, x in zip(ENGINES, bar_x):
        h = max(0.0, values[engine] / axis_max * HEIGHT)
        cx, cy = x + BAR_W / 2, BOTTOM - h / 2
        foreground, stroke = LABEL_STYLE[engine]
        extra = (f' stroke="{stroke}" stroke-width="2" paint-order="stroke" stroke-miterlimit="2"'
                 if stroke else "")
        lines.append('<text dominant-baseline="central" text-anchor="middle" '
                     'style="font: normal normal 12px Microsoft YaHei" '
                     f'transform="translate({cx:.4f} {cy:.4f})" fill="{foreground}"{extra}>'
                     f'{values[engine]:.2f}{suffix}</text>')

    # Legend, one centred row (ECharts-style rounded swatches).
    widths = [30 + len(e) * 7.2 + 12 for e in ENGINES]
    total = sum(widths) + 10 * (len(ENGINES) - 1)
    x = (600 - total) / 2
    lines.append(f'<path d="M-5 -5l{total:.1f} 0l0 48l-{total:.1f} 0Z" '
                 f'transform="translate({x:.4f} 5)" fill="rgb(0,0,0)" fill-opacity="0" '
                 'stroke="#ccc" stroke-width="0"></path>')
    for engine, w in zip(ENGINES, widths):
        lines.append('<path d="M3.5 0L21.5 0A3.5 3.5 0 0 1 25 3.5L25 10.5A3.5 3.5 0 0 1 '
                     f'21.5 14L3.5 14A3.5 3.5 0 0 1 0 10.5L0 3.5A3.5 3.5 0 0 1 3.5 0" '
                     f'transform="translate({x:.4f} 5)" fill="{COLORS[engine]}"></path>')
        lines.append('<text dominant-baseline="central" text-anchor="start" '
                     'style="font-size:12px;font-family:Microsoft YaHei;" xml:space="preserve" '
                     f'x="30" y="7" transform="translate({x:.4f} 5)" fill="#333">{esc(engine)}</text>')
        x += w + 10
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def results_table(values: dict[str, float], destination: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    ranking = sorted(ENGINES, key=lambda e: -values[e])
    width = 1000
    row_h = 80
    header_h = 90
    height = header_h + row_h * len(ranking) + 20
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    bold = "C:/Windows/Fonts/arialbd.ttf"
    regular = "C:/Windows/Fonts/arial.ttf"
    font_header = ImageFont.truetype(bold, 42)
    font_row = ImageFont.truetype(regular, 38)
    col = width * 0.57
    ink = (20, 20, 20)

    draw.rectangle([10, 10, width - 10, height - 10], outline=ink, width=3)
    draw.line([10, header_h, width - 10, header_h], fill=ink, width=3)
    draw.line([col, 10, col, height - 10], fill=ink, width=3)
    for i in range(1, len(ranking)):
        y = header_h + i * row_h
        draw.line([10, y, width - 10, y], fill=ink, width=2)

    draw.text((35, 22), "Engine", font=font_header, fill=ink)
    label = "Reading Rate"
    bbox = draw.textbbox((0, 0), label, font=font_header)
    draw.text((col + (width - 10 - col - (bbox[2] - bbox[0])) / 2, 22),
              label, font=font_header, fill=ink)

    for i, engine in enumerate(ranking):
        top = header_h + i * row_h
        cy = top + row_h / 2
        draw.text((35, cy - 24), engine, font=font_row, fill=ink)
        value = f"{values[engine]:.2f}%"
        bbox = draw.textbbox((0, 0), value, font=font_row)
        draw.text((width - 35 - (bbox[2] - bbox[0]), cy - 24), value,
                  font=font_row, fill=ink)
    destination.parent.mkdir(parents=True, exist_ok=True)
    image.save(destination, "JPEG", quality=92)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--summary", required=True, help="summary.json from benchmark_all.py")
    ap.add_argument("--images-dir", required=True, help="codepool img/2021/qr_code_benchmark")
    args = ap.parse_args()

    summary = json.loads(Path(args.summary).read_text(encoding="utf-8"))
    table = summary["table"]
    out = Path(args.images_dir)
    charts = out / "reading-rate-charts"
    charts.mkdir(parents=True, exist_ok=True)

    for cat in CHART_CATEGORIES:
        values = {e: float(table[cat][e]) for e in ENGINES}
        (charts / f"{cat}.svg").write_text(
            svg_chart(values, 100.0, cat.replace("_", " "), "%"), encoding="utf-8")
    total = {e: float(table["total average"][e]) for e in ENGINES}
    (charts / "total_average.svg").write_text(
        svg_chart(total, 100.0, "total average", "%"), encoding="utf-8")

    times = {e: float(summary["engines"][e]["overall"]["averageTime"]) for e in ENGINES}
    (out / "runtime.svg").write_text(
        svg_chart(times, nice_max(max(times.values())), "Average Time", "ms"),
        encoding="utf-8")
    results_table(total, out / "results.jpg")

    print(f"wrote {len(CHART_CATEGORIES) + 1} category SVGs, runtime.svg and results.jpg -> {out}")


if __name__ == "__main__":
    main()
