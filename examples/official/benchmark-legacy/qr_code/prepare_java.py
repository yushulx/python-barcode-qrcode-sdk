"""Download the pinned BoofCV classpath and compile QRBenchmarkRunner.

BoofCV is the only engine here without an official Python API. `jars.json` pins
the exact transitive classpath Maven resolves for BoofCV 1.6.0, so reproducing
the run needs only a JDK (17+) and this script -- no Maven installation.

The other four engines all run in Python (see engines.py), which keeps one
process, one image loader and one timer for the whole comparison.

    python prepare_java.py

Writes java/lib/*.jar and java/classes/QRBenchmarkRunner.class. Both are
gitignored; delete them and re-run this script to start from a clean classpath.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
JAVA_DIR = HERE / "java"
LIB_DIR = JAVA_DIR / "lib"
CLASSES_DIR = JAVA_DIR / "classes"
MIN_JAR_BYTES = 1024


def download(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size >= MIN_JAR_BYTES:
        return
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "codepool-qr-benchmark/1.0"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            if "text/html" in resp.headers.get("Content-Type", ""):
                raise ValueError("SPA/HTML fallback instead of a jar")
            if len(data) < MIN_JAR_BYTES:
                raise ValueError(f"suspiciously small jar: {len(data)} bytes")
            dest.write_bytes(data)
            return
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(1 + attempt)
    raise RuntimeError(f"failed to fetch {url}: {last}")


def main() -> None:
    cfg = json.loads((JAVA_DIR / "jars.json").read_text(encoding="utf-8"))
    base = cfg["base"].rstrip("/")
    LIB_DIR.mkdir(parents=True, exist_ok=True)
    CLASSES_DIR.mkdir(parents=True, exist_ok=True)

    jobs = []
    for coord in cfg["coordinates"]:
        group, artifact, version = coord.split(":")
        url = f"{base}/{group.replace('.', '/')}/{artifact}/{version}/{artifact}-{version}.jar"
        jobs.append((url, LIB_DIR / f"{artifact}-{version}.jar"))

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(download, url, dest) for url, dest in jobs]
        for future in as_completed(futures):
            future.result()
    print(f"{len(jobs)} jars ready in {LIB_DIR}")

    javac = "javac"
    subprocess.run(
        [javac, "-encoding", "UTF-8", "-cp", f"{LIB_DIR}{os.sep}*",
         "-d", str(CLASSES_DIR), str(JAVA_DIR / "QRBenchmarkRunner.java")],
        check=True,
    )
    print(f"compiled -> {CLASSES_DIR / 'QRBenchmarkRunner.class'}")


if __name__ == "__main__":
    sys.exit(main())
