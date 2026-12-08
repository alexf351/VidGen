"""Makes a UGC video from a spec or a template in one command, the same way the editor does.
For scripts and for Claude: no editor needed, and the same spec always gives the same video.

    python tools/ugc_make.py --template mei-snapchat-lesson
    python tools/ugc_make.py --spec my_video.json
    python tools/ugc_make.py --spec my_video.json --no-render     # create it, open it in the editor
    python tools/ugc_make.py --list                               # templates, presets, cleared music

A spec is ugc.make()'s dict (see ugc.py, and assets/ugc-templates/ for complete examples):

    {"name": "...", "persona": "mina", "template": "<id>" (optional, laid first),
     "timeline": [{"type": "reaction", "clip": "mina-surprise-09", "seconds": 2.6,
                   "overlays": [{"text": "...", "preset": "snapchat_classic", "y": 0.13}],
                   "say": {"text": "...", "voice": "<ElevenLabs voice id>", "at": 0.1}},
                  {"type": "demo", "file": "lib/lesson-open-light.mp4", "seconds": 4, "layout": "framed",
                   "overlays": [...]}],
     "music": {"track": "vgal-002-monkeys", "level": 0.16, "start": 0, "loop": true,
               "fade_in": 0.4, "fade_out": 1.0, "duck": true, "duck_level": 0.4},
     "mix": {"voice": 1.0, "actor": 0.8}}

"music": {"pick": {"category": "humor", "mood": "funny", "talking": true}} picks the best track the
catalog clears for commercial use (never one whose use is unknown). "music": {"track": ""} = none.

Needs: the music library (tools/music_library/sync.py --clips), VOLUMEREEL_API_KEY for a reaction
clip (downloaded once) and ELEVENLABS_API_KEY for a spoken line (spoken once, then cached).
Nothing is posted.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import ugc  # noqa: E402
import ugc_text  # noqa: E402
from common import StepError  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Make a UGC video from a spec or a template")
    ap.add_argument("--spec", type=Path, help="a JSON spec (ugc.make)")
    ap.add_argument("--template", help="a template id (assets/ugc-templates/ or yours)")
    ap.add_argument("--name", help="the video's name (default: the spec's or the template's)")
    ap.add_argument("--no-render", action="store_true", help="create the video without making it")
    ap.add_argument("--list", action="store_true", help="list templates, text presets and cleared music")
    ap.add_argument("--json", action="store_true", help="print the result as JSON")
    a = ap.parse_args()
    if a.list:
        print("templates:")
        for t in ugc.templates():
            print(f"  {t['id']:28} {t['name']}{'' if t['shipped'] else '  (yours)'}")
        print("text presets: " + ", ".join(ugc_text.PRESETS))
        print("music cleared for commercial use:")
        for t in ugc.music_library(cleared=True):
            print(f"  {t['id']:28} {t['title']} - {t['artist']}  (credit: {t['licence']['credit']})")
        return 0
    if not a.spec and not a.template:
        ap.error("give --spec or --template (or --list)")
    spec = json.loads(a.spec.read_text(encoding="utf-8")) if a.spec else {}
    if a.template:
        spec = {"template": a.template, **spec}
        spec.setdefault("name", ugc.template(a.template).get("name") or a.template)
    if a.name:
        spec["name"] = a.name
    try:
        # with --json the progress goes to stderr, so stdout is the JSON alone
        log = (lambda *m: print(*m, file=sys.stderr)) if a.json else print
        st = ugc.make(spec, render=not a.no_render, log=log)
    except StepError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    out = {"id": st["id"], "made": st["made"], "seconds": st.get("seconds"),
           "video": str(Path(st["folder"]) / "final.mp4") if st["made"] else None,
           "music": st["music"], "music_info": st.get("music_info"), "warnings": st.get("warnings")}
    if a.json:
        print(json.dumps(out, indent=1))
    else:
        print(f"{st['id']}: {'made, %s s -> %s' % (out['seconds'], out['video']) if st['made'] else 'created (not made)'}")
        info = out["music_info"]
        if info:
            credit = info["licence"].get("credit")
            print(f"music: {info['title']} - {info['artist']} ({info['licence']['label']})" + (f"; credit: {credit}" if credit else ""))
        for w in out["warnings"] or []:
            print(f"check: {w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
