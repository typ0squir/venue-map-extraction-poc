"""Shared command-line paths for the original analysis scripts."""

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def parse_paths():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/samples/map.png")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "outputs")
    args = parser.parse_args()
    args.input = args.input.resolve()
    args.output_dir = args.output_dir.resolve()
    if not args.input.is_file():
        parser.error(f"Input image does not exist: {args.input}")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    return args
