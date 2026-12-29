"""Extract a map into JSON; paths work from any current directory."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from venue_map_extraction import ExtractionError, extract_map


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT / 'data/samples/map.png')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'outputs')
    parser.add_argument('--unit-pixels', type=float, help='Manual cell pitch for ambiguous maps')
    parser.add_argument('--unit-meters', type=float, default=3, help='Physical cell side length (default: 3m assumption)')
    parser.add_argument('--partition-mode', choices=['auto', 'grid', 'boundaries'], default='auto',
                        help='auto: infer grid vs separate regions; boundaries: preserve separators; grid: merge internal cells')
    args = parser.parse_args()
    try:
        data = extract_map(args.input, unit_pixels=args.unit_pixels, unit_meters=args.unit_meters,
                           partition_mode=args.partition_mode)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        output = args.output_dir / 'booths.json'
        output.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    except (ExtractionError, OSError) as exc:
        parser.exit(2, f'Extraction failed: {exc}\n')
    print(f"Exported {len(data['booths'])} booths to {output}")
    for warning in data['diagnostics']['warnings']:
        print(f'Warning: {warning}', file=sys.stderr)


if __name__ == '__main__':
    main()
