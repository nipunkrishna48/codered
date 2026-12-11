"""Run from backend: python -m app.analysis.export_schema [--check]."""

import argparse
import json
from pathlib import Path

from .contracts import AnalysisBundle, GraphSnapshot

CONTRACT_DIR = Path(__file__).resolve().parents[3] / "contracts"


def export(directory: Path, *, check: bool) -> bool:
    current = True
    for name, model in (("analysis-bundle-schema.json", AnalysisBundle), ("graph-schema.json", GraphSnapshot)):
        schema = model.model_json_schema()
        schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
        expected = (json.dumps(schema, indent=2, sort_keys=True) + "\n").encode()
        path = directory / name
        if check:
            if not path.is_file() or path.read_bytes() != expected:
                print(f"missing or stale schema: {name}")
                current = False
        else:
            directory.mkdir(parents=True, exist_ok=True)
            path.write_bytes(expected)
    return current


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    raise SystemExit(0 if export(CONTRACT_DIR, check=parser.parse_args().check) else 1)
