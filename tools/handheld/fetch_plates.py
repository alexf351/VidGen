#!/usr/bin/env python3
"""Download the handheld pilot's base plates into assets/handheld/plates/.

The plates are free Mixkit stock clips. Their licence allows commercial use
and modification but not passing the raw clips on, so they stay out of git
(VidGen is a public repository) and are fetched here from the source listed
in plates.json. Only the tracking data is committed.

Usage: python tools/handheld/fetch_plates.py [plate ...]
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def main(argv: list[str]) -> None:
    plates = json.loads((HERE / "plates.json").read_text())["plates"]
    for name in argv or list(plates):
        cfg = plates[name]
        dest = ROOT / cfg["file"]
        if dest.exists() and dest.stat().st_size > 0:
            print(f"{name}: already here ({dest.relative_to(ROOT)})")
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(cfg["asset"], headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as r:
            dest.write_bytes(r.read())
        print(f"{name}: {dest.relative_to(ROOT)} ({dest.stat().st_size // 1024} KB) from {cfg['source']}")


if __name__ == "__main__":
    main(sys.argv[1:])
