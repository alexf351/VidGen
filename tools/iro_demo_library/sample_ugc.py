"""The three sample UGC videos for the Iro 4.0 demo library, made from the shipped templates in
assets/ugc-templates/. Local test renders only: nothing here posts anything.

    python tools/iro_demo_library/sample_ugc.py [mei ari iro]

    mei  Mei Learns AI (persona mina): Snapchat Classic text, Monkeys Spinning Monkeys
    ari  AI with Ari (persona terrence): TikTok Classic text, a spoken hook, the music ducked
         under it, Sneaky Snitch
    iro  Official Iro: a gameplay montage (light and dark clips), TikTok Background text,
         Monkeys Spinning Monkeys

Both tracks are Kevin MacLeod, CC BY 4.0: put "Kevin MacLeod (incompetech.com), licensed under
CC BY 4.0" in the caption. A reaction needs VolumeReel (VOLUMEREEL_API_KEY); a spoken line needs
ElevenLabs (ELEVENLABS_API_KEY), spoken once and cached in _ugc/_voices/. The same as
python tools/ugc_make.py --template <id>.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import ugc  # noqa: E402

SAMPLES = {"mei": "mei-snapchat-lesson", "ari": "ari-workplace-tiktok", "iro": "iro-gameplay-montage"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("which", nargs="*", default=list(SAMPLES), help="mei, ari and/or iro")
    a = ap.parse_args()
    if set(a.which) - set(SAMPLES):
        ap.error(f"pick from {', '.join(SAMPLES)}")
    for key in a.which:
        tid = SAMPLES[key]
        st = ugc.make({"template": tid, "name": f"TEST {ugc.template(tid)['name']}"})
        print(f"{key}: {st['seconds']} s -> {Path(st['folder']) / 'final.mp4'}")
        for w in st["warnings"]:
            print(f"  check: {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
