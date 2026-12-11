"""Wall-clock scaling check for the static analyzer. Not collected by pytest.

Usage (from backend/):
  PYTHONPATH=. python tests/analyzer/benchmark_scaling.py --files 100 --files 1000
"""

import argparse
import json
import os
import tempfile
import time
from pathlib import Path
from statistics import median

from app.analysis.pipeline import analyze_repository_indexed

TEMPLATE = """from .base import helper

VALUE_{index} = {index}


def function_{index}(value):
    return helper(value) + VALUE_{index}


def caller_{index}():
    return function_{index}({index})
"""


def build(root: Path, count: int) -> None:
    package = root / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    (package / "base.py").write_text("def helper(value):\n    return value\n")
    for index in range(count):
        (package / f"module_{index}.py").write_text(TEMPLATE.format(index=index))


def run(count: int, repeats: int) -> dict:
    # Resolve symlinked temp roots on macOS; the scanner rejects link components.
    base = os.path.realpath(tempfile.gettempdir())
    with tempfile.TemporaryDirectory(dir=base) as directory:
        root = Path(directory)
        build(root, count)
        timings = []
        result = None
        for _ in range(repeats):
            started = time.perf_counter()
            result = analyze_repository_indexed(root)
            timings.append(time.perf_counter() - started)
        bundle = result.bundle
        return {
            "requested_source_files": count,
            "files": len(bundle.files),
            "nodes": len(bundle.nodes),
            "facts": len(bundle.facts),
            "edges": len(bundle.edges),
            "resolved_calls": sum(1 for edge in bundle.edges
                                  if edge.type == "CALLS" and edge.status == "resolved"),
            "seconds": [round(value, 3) for value in timings],
            "median_seconds": round(median(timings), 3),
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--files", type=int, action="append", required=True)
    parser.add_argument("--repeats", type=int, default=2)
    args = parser.parse_args()
    for count in args.files:
        print(json.dumps(run(count, args.repeats), sort_keys=True))


if __name__ == "__main__":
    main()
