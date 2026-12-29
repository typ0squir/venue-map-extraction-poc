"""Download or verify the pinned external floorplans; never run extraction."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.request import Request, urlopen

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "data/external"


def corpus_path(relative):
    path = (CORPUS / relative).resolve()
    if not path.is_relative_to(CORPUS.resolve()):
        raise ValueError(f"Path outside corpus: {relative}")
    return path


def verify_bytes(data, entry):
    if len(data) != entry["bytes"]:
        raise ValueError(f"Size mismatch: expected {entry['bytes']}, got {len(data)}")
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        raise ValueError("SHA-256 mismatch; review the source version before updating the manifest")


def validate_manifest(manifest):
    """Reject duplicated maps or known related maps crossing the frozen split."""
    entries = manifest["maps"] + manifest.get("legacy_development_maps", [])
    for field in ("id", "sha256", "event_group"):
        values = [entry[field] for entry in entries]
        if len(values) != len(set(values)):
            raise ValueError(f"Duplicate {field} in counted maps")
    counts = Counter(entry["split"] for entry in entries)
    if set(counts) - {"development", "holdout"}:
        raise ValueError("Unknown split")
    if dict(counts) != manifest["target_counts"]:
        raise ValueError(f"Split counts do not match targets: {dict(counts)}")
    for split, count in counts.items():
        if manifest["actual_counts"][split] != count:
            raise ValueError(f"Incorrect recorded count: {split}")
    for key, field in (("external", "maps"), ("legacy", "legacy_development_maps"),
                       ("reserve_not_counted", "reserves")):
        if manifest["actual_counts"][key] != len(manifest.get(field, [])):
            raise ValueError(f"Incorrect recorded count: {key}")
    groups = {}
    for entry in entries:
        previous = groups.setdefault(entry["group_id"], entry["split"])
        if previous != entry["split"]:
            raise ValueError(f"Group crosses splits: {entry['group_id']}")
    for entry in manifest["maps"]:
        corpus_path(entry["original_path"])
        if entry["format"] == "pdf":
            if not 1 <= entry["map_page"] <= entry["pdf_pages"]:
                raise ValueError(f"Invalid PDF map page: {entry['id']}")
            corpus_path(entry["render"]["path"])
    return counts


def verify_legacy(entry):
    path = (ROOT / entry["original_path"]).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError("Legacy path outside repository")
    verify_bytes(path.read_bytes(), entry)
    print(f"OK {entry['id']} ({entry['split']}): {path.relative_to(ROOT)}", flush=True)


def verify_rendered(entry):
    if entry["format"] != "pdf":
        return
    metadata = entry["render"]
    path = corpus_path(metadata["path"])
    if hashlib.sha256(path.read_bytes()).hexdigest() != metadata["sha256"]:
        raise ValueError("Rendered SHA-256 mismatch; check Poppler version or modified pixels")
    with Image.open(path) as image:
        if list(image.size) != metadata["image_size"] or image.format != "PNG":
            raise ValueError("Unexpected rendered dimensions or format")
        image.verify()


def collect(entry, verify_only):
    path = corpus_path(entry["original_path"])
    if path.exists():
        verify_bytes(path.read_bytes(), entry)
    elif verify_only:
        raise FileNotFoundError(path)
    else:
        request = Request(entry["asset_url"], headers={"User-Agent": "venue-map-corpus/1.0"})
        with urlopen(request, timeout=30) as response:
            data = response.read(entry["bytes"] + 1)
        verify_bytes(data, entry)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".part")
        try:
            temporary.write_bytes(data)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    if entry["format"] == "jpeg":
        with Image.open(path) as image:
            if list(image.size) != entry["image_size"] or image.format != "JPEG":
                raise ValueError("Unexpected image dimensions or format")
            image.verify()
    print(f"OK {entry['id']} ({entry['split']}): {path.relative_to(ROOT)}", flush=True)
    return path


def render(entry, path):
    if entry["format"] != "pdf":
        return
    executable = shutil.which("pdftoppm")
    if not executable:
        raise RuntimeError("PDF rendering requires Poppler pdftoppm on PATH")
    output = corpus_path(entry["render"]["path"])
    output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        executable, "-f", str(entry["map_page"]), "-singlefile", "-scale-to",
        str(entry["render"]["long_edge_pixels"]), "-png", str(path),
        str(output.with_suffix("")),
    ], check=True, timeout=60)
    with Image.open(output) as image:
        if list(image.size) != entry["render"]["image_size"]:
            raise ValueError("Unexpected rendered dimensions")
        image.verify()
    print(f"RENDERED {output.relative_to(ROOT)}", flush=True)


def main():
    manifest = json.loads((CORPUS / "manifest.json").read_text(encoding="utf-8"))
    entries = manifest["maps"]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id", nargs="+", choices=[entry["id"] for entry in entries])
    parser.add_argument("--verify-only", action="store_true", help="Check local originals without network access")
    parser.add_argument("--render", action="store_true", help="Also render the selected PDF map pages with Poppler")
    parser.add_argument("--verify-rendered", action="store_true", help="Verify pinned PDF render hashes and dimensions")
    args = parser.parse_args()
    try:
        counts = validate_manifest(manifest)
        if not args.id:
            for entry in manifest.get("legacy_development_maps", []):
                verify_legacy(entry)
    except (OSError, ValueError, KeyError) as error:
        print(f"ERROR manifest/legacy: {error}", file=sys.stderr, flush=True)
        return 1
    selected = [entry for entry in entries if not args.id or entry["id"] in args.id]
    failures = 0
    for entry in selected:
        try:
            path = collect(entry, args.verify_only)
            if args.render:
                render(entry, path)
            if args.verify_rendered:
                verify_rendered(entry)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            print(f"ERROR {entry['id']}: {error}", file=sys.stderr, flush=True)
            failures += 1
    print(f"Manifest: {counts['development']} development + {counts['holdout']} holdout; "
          f"checked {len(selected)} external originals; errors={failures}", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
