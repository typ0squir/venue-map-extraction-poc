"""Render exported JSON, retaining nonrectangular booth shapes."""
import argparse
import json
from pathlib import Path
import sys
import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from venue_map_extraction import ExtractionError, extract_map
from venue_map_extraction.render import render_map


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=ROOT / 'data/samples/map.png')
    parser.add_argument('--data', type=Path, help='Render this JSON instead of extracting --input')
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'outputs')
    parser.add_argument('--unit-pixels', type=float)
    parser.add_argument('--unit-meters', type=float, default=3)
    parser.add_argument('--partition-mode', choices=['auto', 'grid', 'boundaries'], default='auto')
    args = parser.parse_args()
    try:
        data = (json.loads(args.data.read_text(encoding='utf-8')) if args.data else
                extract_map(args.input, unit_pixels=args.unit_pixels, unit_meters=args.unit_meters,
                            partition_mode=args.partition_mode))
        image = render_map(data)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        output = args.output_dir / 'rebuilt_map.png'
        ok, encoded = cv2.imencode('.png', image)
        if not ok:
            raise ExtractionError('PNG encoding failed.')
        encoded.tofile(output)
    except (ExtractionError, OSError, ValueError, KeyError) as exc:
        parser.exit(2, f'Render failed: {exc}\n')
    print(f'Saved {output}')


if __name__ == '__main__':
    main()
