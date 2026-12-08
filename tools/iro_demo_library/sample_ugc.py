"""The three sample UGC videos for the Iro 4.0 demo library, made from the shipped templates in
assets/ugc-templates/. Local test renders only: nothing here posts anything.

    python tools/iro_demo_library/sample_ugc.py [mei ari iro]

    mei  Mei Learns AI (persona mina): Snapchat Classic text, Monkeys Spinning Monkeys
    ari  AI with Ari (persona terrence): TikTok Classic text, a spoken hook, the music ducked
         under it, Sneaky Snitch
    iro  Official Iro: a gameplay montage (light and dark clips), TikTok Background text,
         Monkeys Spinning Monkeys

Both tracks are Kevin MacLeod, CC BY 4.0: put "Kevin MacLeod (incompetech.com), licensed under
CC BY 4.0" in the caption. --pick lets the music picker choose instead, from the whole library
(ugc.pick_tracks, by the video's hook, pace and account); the result lists the rights to confirm
before posting. A reaction needs VolumeReel (VOLUMEREEL_API_KEY); a spoken line needs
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
    ap.add_argument("--pick", choices=["fast", "medium", "slow"], help="let the picker choose the music, at this pace")
    a = ap.parse_args()
    if set(a.which) - set(SAMPLES):
        ap.error(f"pick from {', '.join(SAMPLES)}")
    for key in a.which:
        tid = SAMPLES[key]
        spec = {"template": tid, "name": f"TEST {ugc.template(tid)['name']}"}
        if a.pick:
            spec["music"] = {**ugc.template(tid)["music"], "pick": {"pace": a.pick}}
            spec["music"].pop("track", None)
        st = ugc.make(spec)
        print(f"{key}: {st['seconds']} s -> {Path(st['folder']) / 'final.mp4'}")
        if st.get("music_pick"):
            print(f"  music: {st['music_pick']['title']} ({', '.join(st['music_pick']['why'])}; {st['music_pick']['licence']})")
        for issue in st["music_rights"]["issues"]:
            print(f"  rights, confirm before posting: {issue}")
        for w in st["warnings"]:
            print(f"  check: {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
