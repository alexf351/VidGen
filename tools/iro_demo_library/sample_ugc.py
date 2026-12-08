"""Three sample UGC videos built from the Iro 4.0 demo library: a hook, app clips, a spoken
line, captions and a music bed. Local test renders only: nothing here posts anything.

    python tools/iro_demo_library/sample_ugc.py [--music <track in assets/music>] [mei ari iro]

A reaction hook needs VolumeReel (VOLUMEREEL_API_KEY) and a spoken line needs ElevenLabs
(ELEVENLABS_API_KEY): each line costs a few characters, once, and is cached in _ugc/_voices/.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import ugc  # noqa: E402

VOICES = {"mei": "NCXuWNJQQvNzPsNoESwl", "ari": "TX3LPaxmHKxFdv7VOQHJ", "iro": "UgBBYS2sOqTuMpoF3BR0"}


def lib(cid: str) -> str:
    return f"lib/{cid}.mp4"


def demo(cid: str, seconds: float, start: float = 0.0, lines: list | None = None) -> dict:
    return {"type": "demo", "file": lib(cid), "start": start, "seconds": seconds,
            "lines": [{"text": t, "at": a} for a, t in (lines or [])], "style": "white", "y": 0.74}


SAMPLES = {
    # Mei Learns AI: a beginner's hook, then one lesson from start to reward.
    "mei": {
        "name": "TEST Mei hook + lesson demo",
        "persona": "mina",
        "timeline": [
            {"type": "reaction", "clip": "mina-surprise-09", "start": 0, "seconds": 2.6, "style": "white", "y": 0.2,
             "lines": [{"text": "me realising I can actually learn AI in 5 minutes a day", "at": 0}],
             "say": {"text": "Okay, five minutes a day and I actually get AI now.", "voice": VOICES["mei"]}},
            demo("lesson-open-light", 4.5, 0.0, [(0, "it starts like a game")]),
            demo("correct-answer-light", 4.0, 0.0, [(0, "bite-sized questions")]),
            demo("lesson-complete-xp-light", 4.5, 1.0, [(0, "and you level up")]),
        ],
    },
    # AI with Ari: a workplace hook, then the work-focused practice.
    "ari": {
        "name": "TEST Ari hook + workplace AI demo",
        "persona": "nikhil",
        "timeline": [
            {"type": "reaction", "clip": "nikhil-shock-071", "start": 0, "seconds": 2.6, "style": "white", "y": 0.2,
             "lines": [{"text": "how my coworker finishes everything by 2pm", "at": 0}],
             "say": {"text": "My coworker leaves at two every day. This is how.", "voice": VOICES["ari"]}},
            demo("productivity-compare-light", 4.0, 0.0, [(0, "he stopped writing vague prompts")]),
            demo("delegate-or-diy-light", 4.0, 0.0, [(0, "he knows what to hand to AI")]),
            demo("prompt-lab-compare-light", 5.0, 0.0, [(0, "and practises until it's a 10/10")]),
        ],
    },
    # Official Iro: Iro opens, then a fast gameplay and reward montage.
    "iro": {
        "name": "TEST Official Iro hook + gameplay montage",
        "persona": "",
        "timeline": [
            {**demo("iro-celebrates-silver-light", 2.6, 0.3, [(0, "Learn AI like a game")]), "y": 0.18,
             "say": {"text": "Learn AI like a game. Five minutes a day.", "voice": VOICES["iro"]}},
            demo("combo-strike-light", 2.4, 0.4),
            demo("chest-legendary-dark", 3.0, 1.4),
            demo("rank-up-silver-to-gold", 3.0, 2.5),
            demo("streak-milestone-30-light", 2.6, 1.0),
            demo("duel-win-dark", 3.0, 2.0, [(0, "search Iro on the App Store")]),
        ],
    },
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("which", nargs="*", default=list(SAMPLES))
    ap.add_argument("--music", default="", help="a track in assets/music/ (check its licence before posting)")
    ap.add_argument("--level", type=float, default=0.2)
    a = ap.parse_args()
    for key in a.which:
        s = SAMPLES[key]
        v = ugc.new(s["name"], s["persona"])
        ugc.update(v["id"], {"timeline": s["timeline"], "music": {"track": a.music, "level": a.level}})
        st = ugc.produce(v["id"])
        print(f"{key}: {st['seconds']} s -> {Path(st['folder']) / 'final.mp4'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
