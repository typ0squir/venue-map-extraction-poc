"""Explicitly acquire the checksum-pinned optional OCR asset; never run on import."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-only',action='store_true')
    args=parser.parse_args()
    manifest=json.loads((ROOT/'data/models/manifest.json').read_text(encoding='utf-8'))
    for model in manifest['models']:
        target=ROOT/'data/models'/model['file']
        if not target.is_file():
            if args.verify_only:raise FileNotFoundError(target)
            with urllib.request.urlopen(model['url'],timeout=60) as response:content=response.read()
        else:content=target.read_bytes()
        if len(content)!=model['bytes'] or hashlib.sha256(content).hexdigest()!=model['sha256']:
            raise ValueError(f"Model verification failed: {model['id']}")
        if not target.is_file():target.write_bytes(content)
        print(f"Verified {model['id']}: {model['sha256']}")


if __name__=='__main__':main()
