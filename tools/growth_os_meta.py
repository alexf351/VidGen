"""Writes the Growth OS creative metadata file for a video that already exists.

    python tools/growth_os_meta.py runs/_ugc/<video id>/final.mp4     # a UGC video
    python tools/growth_os_meta.py <video id>                         # the same, by id
    python tools/growth_os_meta.py runs/<run id>                      # a story video (run.json)
    python tools/growth_os_meta.py my_spec.json --output runs/_ugc/<video id>/final.mp4
    python tools/growth_os_meta.py <target> --print                   # show it, write nothing

A new video gets this file by itself when it is made (growth_os/creative_meta.py). This command
is for the ones made before, or made with GROWTH_OS_META=0. It writes
<output>.growthos.json beside the video, from what VidGen saved about it and nothing else:
meta.json and made.json for a UGC video; run.json, script.json and the voice timings for a
story video. What those files do not say stays null: nothing is guessed, and the money a video
cost when it was made is only recorded when the saved files show it.

The target is the video file, its folder, its id, or its saved state file (meta.json, run.json).
A spec file (what tools/ugc_make.py --spec took) names no video, so give the video with
--output: the spec then only supplies its "growth_os" block and its template id. Any other
finished video (a lesson, a Contrast video) gets a record with the file's own facts and null
for the rest.

It renders nothing, calls no paid service and posts nothing. The record is sent to Growth OS
only with --send, and only when GROWTH_OS_URL and GROWTH_OS_TOKEN are both set.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import common  # noqa: E402
from common import StepError  # noqa: E402
from growth_os import creative_meta  # noqa: E402

VIDEO_EXT = (".mp4", ".mov", ".m4v", ".webm")
STATE_FILES = ("meta.json", "made.json", "run.json", "script.json")


def _roots() -> list[Path]:
    out = []
    try:
        out.append(common.peek_runs_dir())
    except Exception:
        pass
    out.append(ROOT / "runs")
    return list(dict.fromkeys(out))


def resolve(target: str) -> tuple[str, Path]:
    """("ugc", the video's folder) | ("story", the run's folder) | ("video", the file)."""
    p = Path(target).expanduser()
    if p.exists():
        p = p.resolve()
        folder = p if p.is_dir() else p.parent
        own = p.is_dir() or p.name == "final.mp4" or p.name in STATE_FILES
        if own and (folder / "meta.json").is_file() and folder.parent.name == "_ugc":
            return "ugc", folder
        if own and ((folder / "run.json").is_file() or (folder / "premise.txt").is_file()):
            return "story", folder
        if p.is_file() and p.suffix.lower() in VIDEO_EXT:
            return "video", p
        if p.is_file() and p.suffix.lower() == ".json":
            raise StepError(f"{p.name} is a spec, not a video: say which video it made with --output <final.mp4>")
        raise StepError(f"{target} is not a video, a UGC video folder or a run folder")
    for root in _roots():
        if (root / "_ugc" / target / "meta.json").is_file():
            return "ugc", root / "_ugc" / target
        if (root / target / "run.json").is_file():
            return "story", root / target
    raise StepError(f"there is no video, UGC video or run called {target}")


def build(kind: str, where: Path, allow_stale: bool = False) -> tuple[dict, Path]:
    if kind == "ugc":
        common.RUNS_DIR = where.parent.parent            # the output folder this video lives in
        import ugc
        state = ugc.state(where.name)
        if state.get("stale") and not allow_stale:
            raise StepError("this video's settings changed after it was made, so they no longer describe the file. "
                            "Make it again, or pass --allow-stale to record the settings as they are now "
                            "(flagged spec_changed_since_render)")
        return creative_meta.ugc_record(where.name, state, rerender=False)
    if kind == "story":
        config = None
        try:
            config = common.load_config(format_name=common.run_format(where), cast=common.run_cast(where))
        except Exception as e:
            print(f"note: the config did not load ({e}); the caption style, music and cost estimate stay null",
                  file=sys.stderr)
        common.RUNS_DIR = where.parent
        return creative_meta.story_record(where, config, rerender=False)
    print("note: this video is not a UGC video or a run; only the file's own facts are recorded", file=sys.stderr)
    return creative_meta.generic_record(where)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Write the Growth OS creative metadata file for an existing video")
    ap.add_argument("target", help="the video file, its folder, its id, its meta.json / run.json, or a spec with --output")
    ap.add_argument("--output", type=Path, help="the video a spec file made (the target is then the spec)")
    ap.add_argument("--finding-id", help="the Growth OS finding this video came from, if you know it")
    ap.add_argument("--concept-id", help="the Growth OS concept this video came from, if you know it")
    ap.add_argument("--allow-stale", action="store_true",
                    help="a UGC video whose settings changed after it was made: record them anyway, flagged")
    ap.add_argument("--print", dest="show", action="store_true", help="print the record and write nothing")
    ap.add_argument("--send", action="store_true",
                    help="also send it to Growth OS (needs GROWTH_OS_URL and GROWTH_OS_TOKEN)")
    a = ap.parse_args(argv)
    try:
        note: dict = {}
        target = a.target
        if a.output is not None:
            try:
                spec = json.loads(Path(a.target).read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                raise StepError(f"could not read the spec {a.target}: {e}") from None
            if not isinstance(spec, dict):
                raise StepError(f"{a.target} is not a spec")
            if isinstance(spec.get("growth_os"), dict):
                note["growth_os"] = dict(spec["growth_os"])
            if isinstance(spec.get("template"), str) and spec["template"]:
                note["template_id"] = spec["template"]
            target = str(a.output)
        kind, where = resolve(target)
        stated = {k: v for k, v in (("finding_id", a.finding_id), ("concept_id", a.concept_id)) if v}
        if stated:
            note["growth_os"] = {**note.get("growth_os", {}), **stated}
        folder = where if where.is_dir() else where.parent
        if note and not a.show:
            creative_meta.write_note(folder, note)
        record, output = build(kind, where, a.allow_stale)
        if note and a.show:                               # shown, not saved: lay the stated values on the record
            block = creative_meta.clean_block(note.get("growth_os"))
            record["source"].update({k: block[k] for k in ("finding_id", "concept_id") if k in block})
            if note.get("template_id") and kind == "ugc":
                record["variables"]["template_id"] = note["template_id"]
        if a.show:
            print(json.dumps(record, indent=2, ensure_ascii=False))
            return 0
        path = creative_meta.write(record, output)
        print(f"wrote {creative_meta.rel(path)}  ({record['production_id']}, revision {record['revision']})")
        if a.send:
            from growth_os import client
            if not client.configured():
                print("not sent: set GROWTH_OS_URL and GROWTH_OS_TOKEN first", file=sys.stderr)
            else:
                result = creative_meta.send(record)
                if result and result["ok"]:
                    print("sent to Growth OS")
        return 0
    except StepError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print(f"error: {e.__class__.__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
