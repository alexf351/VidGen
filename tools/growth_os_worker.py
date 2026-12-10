"""A local render worker for Growth OS (contract growth-os.render-job/v1, docs/growth-os-integration.md).

    python tools/growth_os_worker.py                      # a dry run: nothing is claimed, nothing is made
    python tools/growth_os_worker.py --job job.json       # check one job from a file, print what it would run
    python tools/growth_os_worker.py --check              # which code is this, and can this computer render?
    GROWTH_OS_WORKER_ENABLED=1 python tools/growth_os_worker.py --once      # do one job for real
    GROWTH_OS_WORKER_ENABLED=1 python tools/growth_os_worker.py             # keep asking (Ctrl-C stops it)

It asks Growth OS for one render job, makes the video on this computer with VidGen's own
functions (ugc.make for a UGC job, commands.create_new_run + commands.execute_new for a story
job: the same calls tools/ugc_make.py and `python main.py new` make), and reports how it went
together with the creative metadata record. The video file stays here: only the record and the
file's place under the output folder are sent.

It is OFF unless GROWTH_OS_WORKER_ENABLED=1. Without that every run is a dry run: it claims
nothing (unless GROWTH_OS_URL is this computer, which is how the tests run it), checks the job
against what the make functions accept, and prints what it would run. Nothing in VidGen imports
or starts this file.

What a job can never do, whatever it says:

  - post, schedule or upload anything. A job with a posting field anywhere is refused, and this
    file never loads the posting code. Posting stays a person's step in VidGen's own Post.
  - spend without the owner's yes. A spoken line costs ElevenLabs characters, and a story video
    calls the model services. Both are refused unless the job carries "approved_spend": true.
    With it, spoken lines are still held to the job's "spend_cap": {"elevenlabs_characters": N}
    and to this worker's own ceiling (GROWTH_OS_WORKER_MAX_CHARS, default 2000). A line already
    spoken and cached costs nothing and is not counted.

A job is done at most once here: its outcome is kept in <output folder>/_growth_os/worker_jobs.json,
and a job that is handed out again is answered from that file, not made again.

One working worker per output folder: a second one started while the first is still working
does nothing and says so (exit code 3). Without that, the second would find the first one's job
"running" in the list above, take it for a job left by a crash and report it failed while it
is still being made. Two computers must not share a --worker-name either: Growth OS hands a
worker that asks again its own job back, so two workers with one name can be given the same job.

Which code runs: every start prints the checkout's commit, whether its files were changed, and
this worker's own version number (WORKER_VERSION). The "running" reports carry the same words,
so the queue page shows them. --check prints them with a check of this computer (imports,
ffmpeg, the safety refusals, the media) and asks Growth OS nothing.

Updates (docs/worker-update.md): tools/growth_os_worker_update.py brings the code up to date.
A worker that keeps asking can look for updates itself, between jobs: GROWTH_OS_WORKER_AUTO_UPDATE
=notify says so in one line and in its next "running" report; =apply runs the update between
jobs and starts itself again on the new code. Unset (the default), it never looks.

Exit codes: 0 nothing to do, or the job was done (dry run: the job is acceptable); 1 the job was
refused or failed (--check: something is wrong); 2 Growth OS could not be reached or is not
configured; 3 another worker is already working in this output folder; 4 the worker updated
itself and the new code failed its self-check (it stopped; the way back is printed).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from growth_os import checkout, client  # noqa: E402

SCHEMA = "growth-os.render-job/v1"
# This worker's own number. It goes up when what the worker takes, sends or does changes.
#   1: UGC and story jobs.  2: a UGC spec may be a Wall of Text (format, wall, duration).
#   3: says which code it runs (the start line, --check, the "running" reports), can look for
#      updates between jobs.
WORKER_VERSION = 3
ENABLED_VAR = "GROWTH_OS_WORKER_ENABLED"
UNAPPROVED_VAR = "GROWTH_OS_WORKER_UNAPPROVED_CHARS"   # spoken characters allowed with no approval (default 0)
MAX_VAR = "GROWTH_OS_WORKER_MAX_CHARS"                 # this worker's ceiling even with approval (default 2000)
MAX_CHARS_DEFAULT = 2000
AUTO_VAR = "GROWTH_OS_WORKER_AUTO_UPDATE"              # "notify" or "apply"; anything else: never looks
AUTO_EVERY_VAR = "GROWTH_OS_WORKER_UPDATE_MINUTES"     # the least minutes between two looks (default 30, never under 5)
AUTO_EVERY_DEFAULT, AUTO_EVERY_LEAST = 30, 5
INFO_FIELD_VAR = "GROWTH_OS_WORKER_SEND_INFO"          # "1": also send the version as a "worker_info" field (see version_info)
CAPABILITIES = ("ugc", "story")
DEFAULT_NAME = "vidgen-worker"
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
JOB_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
LEDGER = ("_growth_os", "worker_jobs.json")
LOCK = ("_growth_os", "worker.lock")
HEARTBEAT = 60.0              # seconds between "running" reports while a video is being made
CLAIM = "/api/v1/render-jobs/claim"

# What a spec may hold: exactly what the make functions read. Anything else is refused, so a
# job cannot smuggle in a setting nobody checked.
UGC_KEYS = ("name", "persona", "template", "timeline", "music", "mix", "format", "wall", "duration", "growth_os")
STORY_KEYS = ("premise", "format", "cast", "engine", "captions", "screens", "ready_script", "length", "music",
              "growth_os")
# A field with one of these names, anywhere in a job, asks for something to be posted.
POST_KEYS = {"post", "posts", "posting", "publish", "published", "publication", "publications", "schedule",
             "scheduled", "scheduled_at", "schedule_at", "social_accounts", "accounts", "account_ids", "postbridge",
             "auto_post", "autopost", "tiktok_draft", "music_ok", "upload", "uploads", "share", "go_live"}
POST_PREFIXES = ("post_", "publish_", "schedule_", "postbridge_", "upload_", "auto_post")


def log(*parts) -> None:
    print("[worker]", *parts, flush=True)


def warn(*parts) -> None:
    print("[worker] warning:", *parts, file=sys.stderr, flush=True)


def enabled() -> bool:
    return os.environ.get(ENABLED_VAR, "").strip() == "1"


def load_env() -> None:
    """Read .env the way `python main.py` does, so the worker sees the same settings."""
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except Exception:
        pass


def _int_env(var: str, default: int) -> int:
    try:
        return max(0, int(os.environ.get(var, "").strip() or default))
    except ValueError:
        return default


def scrub(text) -> str:
    """A message safe to send: no folder of this computer in it."""
    out = " ".join(str(text).split())
    try:
        import common
        out = out.replace(str(common.runs_dir()), "runs")
    except Exception:
        pass
    out = out.replace(str(ROOT), ".")
    home = str(Path.home())
    if len(home) > 1:
        out = out.replace(home, "~")
    return out[:600]


# ------------------------------------------------------------- which code is this ----

_INFO: list = []
_UPDATE = {"at": None, "notice": None, "told": None}


def version_info(fresh: bool = False) -> dict:
    """The checkout this worker runs from (growth_os/checkout.py) and its own version number.
    Read once per process: the code of a running worker does not change under it."""
    if fresh or not _INFO:
        _INFO[:] = [{**checkout.describe(ROOT), "worker_version": WORKER_VERSION}]
    return _INFO[0]


def version_line(info: dict | None = None) -> str:
    info = info or version_info()
    where = {"standalone": "VidGen's own repository", "subfolder": f"the folder {info['folder']}/ of another repository",
             "no-git": "not a git checkout"}[info["layout"]]
    state = "" if info["dirty"] is None else (", with local changes" if info["dirty"] else ", no local changes")
    return (f"{checkout.label(info)}" + (f" on {info['branch']}" if info["branch"] else "") + state
            + f"; worker version {WORKER_VERSION}, contract {SCHEMA}; {where}")


def stamp() -> str:
    """The few words a "running" report carries, so Growth OS shows which code made a video."""
    notice = _UPDATE["notice"]
    return f"{checkout.label(version_info())}, worker {WORKER_VERSION}" + (f"; {notice}" if notice else "")


def worker_info() -> dict | None:
    """The same as a field, sent only when GROWTH_OS_WORKER_SEND_INFO=1 (Growth OS ignores a
    field it does not know, and stores this one only once it has been taught to)."""
    if os.environ.get(INFO_FIELD_VAR, "").strip() != "1":
        return None
    info = version_info()
    return {"commit": info["commit"], "dirty": info["dirty"], "branch": info["branch"], "layout": info["layout"],
            "worker_version": WORKER_VERSION, "update": "available" if _UPDATE["notice"] else None}


def _tool(name: str):
    """Another file of tools/, loaded by its place (tools/ is not a package)."""
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ the checks ----

def posting_fields(value, where: str = "job") -> list[str]:
    """Every field in the job whose name asks for posting, as paths (job.spec.schedule ...)."""
    found: list[str] = []
    if isinstance(value, dict):
        for key, inner in value.items():
            name = re.sub(r"[^a-z0-9]+", "_", str(key).lower()).strip("_")
            if name in POST_KEYS or name.startswith(POST_PREFIXES):
                found.append(f"{where}.{key}")
            found += posting_fields(inner, f"{where}.{key}")
    elif isinstance(value, list):
        for k, inner in enumerate(value):
            found += posting_fields(inner, f"{where}[{k}]")
    return found


def _voice_cached(say: dict) -> bool:
    """Was this line already spoken? (the same file name ugc._voice keeps it under)"""
    import ugc
    key = hashlib.sha1(f"{say['voice']}|{say['text']}".encode()).hexdigest()[:16]
    f = ugc.root() / "_voices" / f"{key}.mp3"
    try:
        return f.is_file() and f.stat().st_size > 1000
    except OSError:
        return False


def check_ugc(spec: dict) -> dict:
    """Is this what ugc.make() accepts? Offline: nothing is downloaded, spoken or made."""
    import ugc
    import volumereel
    from common import StepError
    reasons: list[str] = []
    plan: list[str] = []
    unknown = sorted(set(spec) - set(UGC_KEYS))
    if unknown:
        reasons.append(f"the spec has fields ugc.make does not read: {', '.join(unknown)}")
    template = {}
    if spec.get("template"):
        try:
            template = ugc.template(str(spec["template"]))
        except StepError as e:
            reasons.append(str(e))
    persona = spec["persona"] if "persona" in spec else template.get("persona")
    persona = "" if persona is None else persona
    if not isinstance(persona, str) or (persona and not volumereel.PERSONA_RE.match(persona)):
        reasons.append(f"{persona!r} is not a persona name")
        persona = ""
    own = isinstance(spec.get("timeline"), list)
    timeline = spec["timeline"] if own else template.get("timeline") or []
    if not own and "persona" in spec and template and persona != (template.get("persona") or ""):
        # ugc.update(): another persona clears the template's reactions
        timeline = [{**p, "clip": ""} if isinstance(p, dict) and p.get("type") == "reaction" else p for p in timeline]
    # "y": "auto" is measured from the clip when the video is made; a stand-in is enough to check the rest
    timeline = [{**p, "overlays": [{**o, "y": 0.5} if isinstance(o, dict) and o.get("y") == "auto" else o
                                   for o in p.get("overlays") or []]} if isinstance(p, dict) else p for p in timeline]
    music = spec["music"] if "music" in spec else template.get("music")
    picking = isinstance(music, dict) and "pick" in music
    if picking and not isinstance(music.get("pick"), dict):
        reasons.append("music.pick must be a block (category, mood, pace, hook, talking)")
    if music is not None and not isinstance(music, dict):
        reasons.append("music must be a block")
    mix = spec["mix"] if "mix" in spec else template.get("mix")
    # A Wall of Text video (ugc.make: "format": "wall_of_text", "wall", "duration"). The spec's
    # wall settings go on top of the template's, as ugc.make lays them.
    fmt = spec["format"] if "format" in spec else template.get("format")
    wall = spec["wall"] if "wall" in spec else template.get("wall")
    if "wall" in spec and not isinstance(spec["wall"], dict):
        reasons.append("wall must be a block (text, and any text setting)")
        wall = None
    elif isinstance(spec.get("wall"), dict) and isinstance(template.get("wall"), dict):
        wall = {**template["wall"], **spec["wall"]}
    tidy, problems = ugc.clean({"name": spec.get("name") or template.get("name") or "", "persona": persona,
                                "timeline": timeline,
                                "music": {k: v for k, v in music.items() if k != "pick"} if isinstance(music, dict) else None,
                                "mix": mix, "format": fmt, "wall": wall,
                                "duration": spec["duration"] if "duration" in spec else template.get("duration")})
    reasons += problems + ugc.missing(tidy)
    report = ugc.wall_info(tidy)
    if report:
        reasons += [f"the text {p}" for p in report["problems"]]      # what ugc.produce refuses to render
    pieces = tidy["timeline"]
    reactions = [p["clip"] for p in pieces if p["type"] == "reaction" and p.get("clip")]
    says = [p["say"] for p in pieces if p.get("say")]
    new_lines = [s for s in says if not _voice_cached(s)]
    known = [p["seconds"] for p in pieces if p.get("seconds")]
    plan.append(f"{len(pieces)} piece{'s' if len(pieces) != 1 else ''}: {len(reactions)} reaction, "
                f"{sum(1 for p in pieces if p['type'] == 'demo')} app clip"
                + (f", {sum(known):g} s set" if known else ""))
    to_fetch = [c for c in dict.fromkeys(reactions) if not (volumereel.root() / "clips" / f"{c}.mp4").is_file()]
    if to_fetch:
        plan.append(f"reaction clips VolumeReel would be asked for (once each): {', '.join(to_fetch)}")
    if report and report.get("chars"):
        plan.append(f"wall of text: {report['chars']} characters on {report['lines']} lines at {report['size']} px, "
                    f"about {report['reading_seconds']:g} s to read, shown for {report['seconds']:g} s")
        plan += [f"text warning: {w}" for w in report.get("warnings") or []]
    plan.append("music: " + ("picked from the library when made" if picking
                              else tidy["music"]["track"] or "none"))
    plan.append(f"spoken lines: {len(says)}" + (f", {sum(len(s['text']) for s in new_lines)} ElevenLabs characters "
                                                f"to pay for ({len(says) - len(new_lines)} already spoken)" if says else ""))
    return {"reasons": reasons, "plan": plan, "characters": sum(len(s["text"]) for s in new_lines), "paid": bool(new_lines),
            "call": "ugc.make(spec, render=True)   (as: python tools/ugc_make.py --spec <the spec>)"}


def check_story(spec: dict) -> dict:
    """Is this what a run.json holds and `python main.py new` accepts? Offline; the format's own
    rules (how many app screens, which lengths) are checked when the run is created."""
    import caption_styles
    reasons: list[str] = []
    unknown = sorted(set(spec) - set(STORY_KEYS))
    if unknown:
        reasons.append(f"the spec has fields a run does not take: {', '.join(unknown)}")
    from format_loader import DEFAULT_FORMAT
    fmt = spec.get("format") or DEFAULT_FORMAT
    if not isinstance(fmt, str) or not re.fullmatch(r"[a-z0-9_]{1,60}", fmt) or not (ROOT / "formats" / fmt / "format.yaml").is_file():
        reasons.append(f"there is no format named {fmt!r}")
        fmt = None
    ready = spec.get("ready_script")
    if ready is not None and (not isinstance(ready, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", ready)):
        reasons.append("ready_script must be the name of a ready-made script")
        ready = None
    if ready and fmt and not (ROOT / "formats" / fmt / "scripts" / f"{ready}.json").is_file():
        reasons.append(f"the {fmt} format has no ready-made script named {ready}")
    premise = spec.get("premise")
    if premise is not None and not isinstance(premise, str):
        reasons.append("premise must be text")
    if not (isinstance(premise, str) and premise.strip()) and not ready:
        reasons.append("give a premise, or a ready_script")
    if spec.get("engine") not in (None, "ai", "claude_code"):
        reasons.append("engine must be ai or claude_code")
    if spec.get("captions") is not None and spec["captions"] not in caption_styles.ids():
        reasons.append(f"captions must be one of {', '.join(caption_styles.ids())}")
    cast = spec.get("cast")
    if cast is not None and not (isinstance(cast, list) and all(
            isinstance(c, dict) and isinstance(c.get("character"), str) and c["character"]
            and set(c) <= {"character", "replaces"} for c in cast)):
        reasons.append('cast must be a list of {"character": id, "replaces": id or null}')
    screens = spec.get("screens")
    if screens is not None and not (isinstance(screens, list) and all(isinstance(s, str) and s for s in screens)):
        reasons.append("screens must be a list of app screen names")
    if spec.get("length") is not None and not isinstance(spec["length"], str):
        reasons.append("length must be the name of a length")
    if spec.get("music") is not None and not isinstance(spec["music"], dict):
        reasons.append("music must be a block (track, level, loud, voices, speed, start)")
    plan = [f"format {fmt}" + (f", ready-made script {ready}" if ready else ", a new script from the premise"),
            "paid: the script, image, video and voice services (or the Claude Code engine); "
            "VidGen cannot cap that before the run, only report its estimate after"]
    return {"reasons": reasons, "plan": plan, "characters": 0, "paid": True,
            "call": "commands.create_new_run(...) then commands.execute_new(...)   (as: python main.py new ...)"}


def _block(job: dict, spec: dict) -> dict:
    """The spec's growth_os block with the job's own links on top, so the record points back."""
    block = dict(spec["growth_os"]) if isinstance(spec.get("growth_os"), dict) else {}
    source = job.get("source") if isinstance(job.get("source"), dict) else {}
    for key in ("finding_id", "concept_id"):
        if isinstance(source.get(key), str) and source[key].strip():
            block[key] = source[key].strip()
    asked = job.get("production_id") if isinstance(job.get("production_id"), str) else block.get("production_id")
    if not (isinstance(asked, str) and re.fullmatch(r"[a-z0-9-]{8,120}", asked)):
        slug = re.sub(r"[^a-z0-9]+", "-", str(job.get("job_id")).lower()).strip("-")[:100]
        asked = f"vidgen-job-{slug}"
    block["production_id"] = asked
    return block


def check_job(job, capabilities=CAPABILITIES) -> dict:
    """{"ok", "code", "reasons", "plan", "kind", "job_id", "spec", "call"}: may this job be made here?"""
    out = {"ok": False, "code": "invalid_job", "reasons": [], "plan": [], "kind": None, "job_id": None, "spec": None,
           "call": None}
    if not isinstance(job, dict):
        out["reasons"].append("the job is not an object")
        return out
    job_id = job.get("job_id")
    if not isinstance(job_id, str) or not JOB_ID_RE.match(job_id):
        out["reasons"].append("the job has no usable job_id")
        return out
    out["job_id"] = job_id
    kind = job.get("kind")
    out["kind"] = kind if isinstance(kind, str) else None
    posting = posting_fields(job)
    if posting:
        out.update(code="asks_to_post")
        out["reasons"].append("a render job can never post, schedule or upload; it has: " + ", ".join(posting[:8]))
        return out
    if kind not in CAPABILITIES or kind not in capabilities:
        out.update(code="unsupported_kind")
        out["reasons"].append(f"this worker makes {' and '.join(capabilities)} videos, not {kind!r}")
        return out
    spec = job.get("spec")
    if not isinstance(spec, dict):
        out.update(code="invalid_spec")
        out["reasons"].append("the job's spec must be an object")
        return out
    try:
        found = check_ugc(spec) if kind == "ugc" else check_story(spec)
    except Exception as e:                                  # a spec so odd the check itself tripped
        out.update(code="invalid_spec")
        out["reasons"].append(f"the spec could not be checked: {e.__class__.__name__}: {scrub(e)}")
        return out
    out.update(plan=found["plan"], call=found["call"])
    if found["reasons"]:
        out.update(code="invalid_spec", reasons=[scrub(r) for r in found["reasons"]])
        return out
    approved = job.get("approved_spend") is True            # true, and nothing that merely looks like it
    if kind == "story" and not approved:
        out.update(code="spend_not_approved")
        out["reasons"].append('a story video calls paid services; the job needs "approved_spend": true from the owner')
        return out
    if kind == "ugc" and found["paid"]:
        n = found["characters"]
        free = _int_env(UNAPPROVED_VAR, 0)
        if not approved and n > free:
            out.update(code="spend_not_approved")
            out["reasons"].append(f"its spoken lines cost {n} ElevenLabs characters; the job needs "
                                  f'"approved_spend": true from the owner')
            return out
        if approved:
            cap = _int_env(MAX_VAR, MAX_CHARS_DEFAULT)
            stated = (job.get("spend_cap") or {}).get("elevenlabs_characters") if isinstance(job.get("spend_cap"), dict) else None
            if isinstance(stated, int) and not isinstance(stated, bool):
                cap = min(cap, max(0, stated))
            if n > cap:
                out.update(code="over_spend_cap")
                out["reasons"].append(f"its spoken lines cost {n} ElevenLabs characters, over the cap of {cap}")
                return out
    spec = {**spec, "growth_os": _block(job, spec)}
    out.update(ok=True, code=None, spec=spec)
    return out


# -------------------------------------------------------- making (existing code) ----

def make_ugc(spec: dict) -> tuple[Path, str]:
    """A UGC video, by the same call tools/ugc_make.py makes."""
    import ugc
    from common import StepError
    st = ugc.make(spec, render=True, log=log)
    if not st.get("made"):
        raise StepError("the video was not made")
    return Path(st["folder"]) / "final.mp4", str(st["id"])


def make_story(spec: dict) -> tuple[Path, str]:
    """A story video, by the same calls `python main.py new` makes."""
    load_env()
    import commands
    from common import StepError, load_config
    from format_loader import DEFAULT_FORMAT
    config = load_config(format_name=spec.get("format") or DEFAULT_FORMAT, cast=spec.get("cast") or [])
    run_dir = commands.create_new_run(spec.get("premise") or "", config, log=log, engine=spec.get("engine"),
                                      captions=spec.get("captions"), screens=spec.get("screens") or [],
                                      ready=spec.get("ready_script"), length=spec.get("length"))
    try:
        from growth_os import creative_meta
        if creative_meta.enabled():
            creative_meta.write_note(run_dir, {"growth_os": spec.get("growth_os")})
    except Exception as e:
        warn(f"the job's links were not kept beside the run: {scrub(e)}")
    if isinstance(spec.get("music"), dict):
        import music
        music.set_for_run(run_dir, spec["music"])
    commands.execute_new(run_dir, config, False)
    final = run_dir / "final.mp4"
    if not final.is_file():
        raise StepError("the run finished without a final.mp4")
    return final, run_dir.name


MAKERS = {"ugc": make_ugc, "story": make_story}


def record_for(kind: str, final: Path, native_id: str) -> dict | None:
    """The creative metadata record of what was just made: the one the pipeline wrote beside the
    video, or (when records are switched off) the same record built without writing it."""
    from growth_os import creative_meta
    try:
        record = creative_meta.read_sidecar(final)
        if record is None:
            built = creative_meta.ugc_record(native_id, rerender=False) if kind == "ugc" \
                else creative_meta.story_record(final.parent, rerender=False)
            record = built[0]
        return record
    except Exception as e:
        warn(f"no creative metadata record for {native_id}: {e.__class__.__name__}: {scrub(e)}")
        return None


# ------------------------------------------------------------------- the ledger ----

def _ledger_path() -> Path:
    import common
    return common.runs_dir().joinpath(*LEDGER)


def ledger() -> dict:
    try:
        data = json.loads(_ledger_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def remember(job_id: str, **changes) -> dict:
    """Keep a job's outcome. If it cannot be written the worker says so and carries on."""
    data = ledger()
    entry = {**(data.get(job_id) if isinstance(data.get(job_id), dict) else {}), **changes,
             "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    data[job_id] = entry
    try:
        path = _ledger_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        part.write_text(json.dumps(data, indent=1), encoding="utf-8")
        os.replace(part, path)
    except OSError as e:
        warn(f"the job list could not be saved: {scrub(e)}")
    return entry


# --------------------------------------------------------------------- the lock ----

def hold_lock():
    """Take the one-worker lock of this output folder. Returns the open file to keep (the lock
    lasts until it is closed or the process ends, a crash included), False when another worker
    holds it, or None when this system cannot lock (the worker then works as it always did)."""
    import errno
    try:
        import common
        path = common.runs_dir().joinpath(*LOCK)
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(path, "a+")
    except Exception:
        return None
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return handle
    except OSError as e:
        handle.close()
        return False if e.errno in (errno.EACCES, errno.EAGAIN, errno.EWOULDBLOCK, errno.EDEADLK) else None
    except Exception:
        handle.close()
        return None


def release_lock(handle) -> None:
    try:
        if handle:
            handle.close()
    except Exception:
        pass


# ----------------------------------------------------------------- Growth OS ----

def claim(worker: str, capabilities) -> tuple[dict | None, dict]:
    """Ask for one job. (the job or None, the call's result)"""
    body = {"worker": worker, "capabilities": list(capabilities)}
    info = worker_info()
    if info:
        body["worker_info"] = info
    res = client.post_json(CLAIM, body)
    job = res["data"] if res["ok"] else None
    if isinstance(job, dict) and "job_id" not in job and "job" in job:
        job = job["job"]                                   # {"job": {...}} or {"job": null}
    return (job if isinstance(job, dict) and job else None), res


def report(job_id: str, worker: str, status: str, message: str | None = None, code: str | None = None,
           record: dict | None = None) -> dict:
    """Tell Growth OS how a job stands. The video itself is never sent: only the record and the
    file's place under the output folder."""
    body = {"schema": SCHEMA, "worker": worker, "status": status, "message": scrub(message) if message else None,
            "code": code}
    info = worker_info()
    if info:
        body["worker_info"] = info
    if status == "succeeded":
        outputs = (record or {}).get("outputs") or []
        body["production"] = record
        body["local_path"] = outputs[0].get("path") if outputs and isinstance(outputs[0], dict) else None
    return client.post_json(f"/api/v1/render-jobs/{urllib.parse.quote(job_id, safe='')}/status", body)


def _report_kept(job_id: str, entry: dict, worker: str) -> bool:
    """Report an outcome that is already in the ledger (a job handed out again, or a report that
    did not get through)."""
    record = None
    if entry.get("status") == "succeeded" and entry.get("sidecar"):
        try:
            import common
            record = json.loads((common.runs_dir() / entry["sidecar"]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            record = entry.get("record")
    elif entry.get("status") == "succeeded":
        record = entry.get("record")
    res = report(job_id, worker, entry["status"], entry.get("message"), entry.get("code"), record)
    if res["ok"] or (res["status"] is not None and 400 <= res["status"] < 500):
        remember(job_id, reported=True if res["ok"] else "rejected")
    if not res["ok"]:
        warn(f"job {job_id}: the report was not accepted: {res['error']}")
    return res["ok"]


class Heartbeat:
    """Says "running" again every HEARTBEAT seconds while a video is being made, so a long
    render keeps its lease. A beat that fails is ignored."""

    def __init__(self, job_id: str, worker: str):
        self.job_id, self.worker = job_id, worker
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self.stop.wait(HEARTBEAT):
            try:
                report(self.job_id, self.worker, "running", f"still rendering ({stamp()})")
            except Exception:
                pass

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join(timeout=2)


# ------------------------------------------------------------------- one pass ----

def describe(check: dict) -> None:
    log(f"job {check['job_id'] or '(no id)'}" + (f" ({check['kind']})" if check["kind"] else ""))
    if check["call"]:
        log(f"  would run: {check['call']}")
    for line in check["plan"]:
        log(f"  {line}")
    if check["ok"]:
        log("  would report: running, then succeeded with the creative metadata record (the video stays here)")
    else:
        for r in check["reasons"]:
            log(f"  refused ({check['code']}): {r}")


def dry_run(worker: str, capabilities, job_file: Path | None = None) -> int:
    log(f"dry run: nothing is claimed for real and nothing is made (set {ENABLED_VAR}=1 to work)")
    if job_file is not None:
        try:
            job = json.loads(job_file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            print(f"error: could not read {job_file.name}: {e.__class__.__name__}", file=sys.stderr)
            return 1
        if isinstance(job, dict) and "job_id" not in job and "spec" not in job:
            job = {"job_id": "local-check", "kind": "ugc", "spec": job}       # a bare UGC spec
        check = check_job(job, capabilities)
        describe(check)
        return 0 if check["ok"] else 1
    conf = client.settings()
    if conf is None:
        log(f"would ask Growth OS for a job as {worker} ({', '.join(capabilities)}); "
            f"{client.URL_VAR} and {client.TOKEN_VAR} are not both set")
        return 0
    host = urllib.parse.urlsplit(conf["url"]).netloc
    if not client.is_loopback(conf["url"]):
        log(f"would ask {host}{CLAIM} for a job as {worker} ({', '.join(capabilities)}); a dry run does not claim")
        return 0
    job, res = claim(worker, capabilities)                 # a test server on this computer
    if not res["ok"]:
        warn(f"could not ask {host} for a job: {res['error']}")
        return 2
    if job is None:
        log("no job is waiting")
        return 0
    check = check_job(job, capabilities)
    describe(check)
    return 0 if check["ok"] else 1


def work_once(worker: str, capabilities) -> int:
    if not client.configured():
        print(f"error: set {client.URL_VAR} and {client.TOKEN_VAR} to work for Growth OS", file=sys.stderr)
        return 2
    for job_id, entry in ledger().items():                 # reports that did not get through last time
        if isinstance(entry, dict) and entry.get("status") in ("succeeded", "failed") and entry.get("reported") is False:
            _report_kept(job_id, entry, worker)
    job, res = claim(worker, capabilities)
    if not res["ok"]:
        warn(f"could not ask Growth OS for a job: {res['error']}")
        return 2
    if job is None:
        log("no job is waiting")
        return 0
    check = check_job(job, capabilities)
    job_id = check["job_id"]
    if job_id is None:
        warn("Growth OS sent a job without a usable job_id; it was left alone")
        return 1
    known = ledger().get(job_id)
    if isinstance(known, dict) and known.get("status"):
        # Handed out again: answer from what is kept, never make it twice.
        if known["status"] == "running":
            known = remember(job_id, status="failed", code="interrupted", reported=False,
                             message="the worker stopped while this job was being made; it was not made again")
        log(f"job {job_id} was already handled here ({known['status']}); reporting that again")
        sent = _report_kept(job_id, known, worker)
        return (0 if known["status"] == "succeeded" else 1) if sent else 2
    if not check["ok"]:
        message = "refused: " + "; ".join(check["reasons"])
        log(f"job {job_id}: {message}")
        entry = remember(job_id, status="failed", kind=check["kind"], code=check["code"], message=message, reported=False)
        _report_kept(job_id, entry, worker)
        return 1
    started = report(job_id, worker, "running", f"rendering on this computer ({stamp()})")
    if not started["ok"]:
        warn(f"job {job_id}: Growth OS did not take the start ({started['error']}); it was not started")
        return 2
    remember(job_id, status="running", kind=check["kind"], reported=True)
    log(f"job {job_id} ({check['kind']}): making it")
    try:
        with Heartbeat(job_id, worker):
            final, native_id = MAKERS[check["kind"]](check["spec"])
    except KeyboardInterrupt:
        entry = remember(job_id, status="failed", code="interrupted", message="stopped by hand", reported=False)
        _report_kept(job_id, entry, worker)
        raise
    except (Exception, SystemExit) as e:
        message = f"{e.__class__.__name__}: {e}" if not e.__class__.__name__ == "StepError" else str(e)
        log(f"job {job_id}: failed: {scrub(message)}")
        entry = remember(job_id, status="failed", code="render_failed", message=scrub(message), reported=False)
        _report_kept(job_id, entry, worker)
        return 1
    record = record_for(check["kind"], final, native_id)
    from growth_os import creative_meta
    sidecar = creative_meta.sidecar_for(final)
    import common
    try:
        kept = str(sidecar.relative_to(common.runs_dir()).as_posix()) if sidecar.is_file() else None
    except ValueError:
        kept = None
    entry = remember(job_id, status="succeeded", native_id=native_id, sidecar=kept,
                     production_id=(record or {}).get("production_id"), message="made", code=None, reported=False,
                     **({} if kept else {"record": record}))
    log(f"job {job_id}: made {creative_meta.rel(final)}")
    return 0 if _report_kept(job_id, entry, worker) else 2


# ------------------------------------------------------------- the self-check ----

def _writable(folder: Path) -> tuple[bool, str]:
    """Can the output folder be written to? Nothing is created: when the folder is not there
    yet, the nearest folder above it is asked."""
    here = Path(folder)
    while not here.exists() and here.parent != here:
        here = here.parent
    ok = here.is_dir() and os.access(here, os.W_OK)
    return ok, "writable" if ok and here == Path(folder) else f"will be made in {here.name or here}" if ok else "cannot be written to"


def self_check(capabilities=CAPABILITIES) -> int:
    """`--check`: which code is this, and can this computer render with it? Offline: it asks
    Growth OS nothing, claims nothing and makes nothing. 0 when nothing is wrong, else 1."""
    rows: list[tuple[str, str, str]] = []

    def add(state, item: str, detail: str) -> None:
        rows.append(("PASS" if state is True else "FAIL" if state is False else "WARN", item, detail))

    info = version_info(fresh=True)
    log(version_line(info))
    wanted = {"ugc": ("common", "media", "ugc", "ugc_text", "volumereel", "growth_os.creative_meta"),
              "story": ("commands", "music", "format_loader", "caption_styles")}
    broken = 0
    for kind in capabilities:
        for name in wanted.get(kind, ()):
            try:
                importlib.import_module(name)
            except Exception as e:                           # a missing package, a syntax error after an update
                broken += 1
                add(False, f"import {name}", f"{e.__class__.__name__}: {scrub(e)} (needed for {kind} jobs)")
    if not broken:
        add(True, "imports", f"the modules {' and '.join(capabilities)} jobs use load")
    try:
        import media
        ffmpeg, ffprobe = media.tool_path("ffmpeg"), media.tool_path("ffprobe")
        add(bool(ffmpeg), "ffmpeg", "found" if ffmpeg else "not found (install it, or put it on PATH)")
        add(bool(ffprobe), "ffprobe", "found" if ffprobe else "not found (it ships next to ffmpeg)")
        if ffmpeg:
            try:
                listed = subprocess.run([ffmpeg, "-hide_banner", "-encoders"], capture_output=True, text=True,
                                        encoding="utf-8", errors="replace", timeout=30).stdout
            except (OSError, subprocess.SubprocessError):
                listed = ""
            add("libx264" in listed, "ffmpeg H.264 encoder", "libx264" if "libx264" in listed else "libx264 missing in this ffmpeg")
    except Exception as e:
        add(False, "ffmpeg", f"could not be checked: {e.__class__.__name__}")
    try:
        import PIL  # noqa: F401
        add(True, "Pillow", "installed")
    except ImportError:
        add(False, "Pillow", "missing; pip install -r requirements.txt")
    try:
        import common
        import ugc
        add(ugc.FONT_FILE.is_file(), "text font", ugc.FONT_FILE.name + (" found" if ugc.FONT_FILE.is_file() else " missing"))
        ok, detail = _writable(common.runs_dir())
        add(ok, "output folder", detail)
    except Exception as e:
        add(False, "output folder", f"could not be checked: {e.__class__.__name__}")
    # The refusals that must hold whatever a job says. An update that broke one must not pass.
    asks = check_job({"job_id": "self-check-post", "kind": "ugc", "spec": {"name": "x", "schedule": "now"}}, CAPABILITIES)
    add(asks["ok"] is False and asks["code"] == "asks_to_post", "a job that asks to post", "refused" if not asks["ok"] else "NOT refused")
    story = check_job({"job_id": "self-check-story", "kind": "story", "spec": {"premise": "x"}}, CAPABILITIES)
    add(story["ok"] is False, "a story job without approval", "refused" if not story["ok"] else "NOT refused")
    try:
        have = _tool("media_sync").status(ROOT)
        for key, g in have["groups"].items():
            if g["missing"]:
                add(None, f"media: {g['title']}", f"{g['missing']} of {g['listed']} files are not here (used by: {g['used_by']}); "
                                                  f"see python tools/media_sync.py --check")
        if have["listed"] and not have["missing"]:
            add(True, "media", f"all {have['listed']} listed files are here")
        elif not have["listed"]:
            add(None, "media", "tools/media_manifest.json could not be read")
    except Exception as e:
        add(None, "media", f"could not be checked: {e.__class__.__name__}")
    conf = client.settings()
    add(True if conf else None, "Growth OS address and token",
        f"both set ({urllib.parse.urlsplit(conf['url']).hostname})" if conf else f"{client.URL_VAR} and {client.TOKEN_VAR} are not both set")
    add(True, "switches", f"{ENABLED_VAR} is {'on' if enabled() else 'off (dry runs only)'}; "
                          f"{AUTO_VAR} is {auto_update_mode() or 'off'}")
    width = max(len(r[1]) for r in rows)
    for state, item, detail in rows:
        log(f"  {state}  {item:<{width}}  {detail}")
    fails = sum(1 for r in rows if r[0] == "FAIL")
    log("check passed" + (f" with {sum(1 for r in rows if r[0] == 'WARN')} note(s)" if any(r[0] == "WARN" for r in rows) else "")
        if not fails else f"check FAILED: {fails} problem(s)")
    return 1 if fails else 0


# ------------------------------------------------------- updates, between jobs ----

def auto_update_mode() -> str:
    value = os.environ.get(AUTO_VAR, "").strip().lower()
    return value if value in ("notify", "apply") else ""


def between_jobs(capabilities=CAPABILITIES) -> str | None:
    """Called by the worker that keeps asking, after each pass, while no video is being made.
    Off unless GROWTH_OS_WORKER_AUTO_UPDATE is notify or apply, and then at most once every
    GROWTH_OS_WORKER_UPDATE_MINUTES. One `git ls-remote` says whether the checkout is behind.
    Returns "restart" when the code was updated and passed its check, "stop" when it was updated
    and failed it, else None."""
    mode = auto_update_mode()
    if not mode:
        return None
    every = max(AUTO_EVERY_LEAST, _int_env(AUTO_EVERY_VAR, AUTO_EVERY_DEFAULT)) * 60
    now = time.monotonic()
    if _UPDATE["at"] is not None and now - _UPDATE["at"] < every:
        return None
    _UPDATE["at"] = now
    try:
        tool = _tool("growth_os_worker_update")
        seen = tool.look(ROOT)
    except Exception as e:
        warn(f"the update check did not run: {e.__class__.__name__}")
        return None
    if seen["state"] not in ("behind", "differs"):
        if seen["state"] == "unknown" and _UPDATE["told"] != seen["reason"]:
            _UPDATE["told"] = seen["reason"]
            warn(f"the update check could not tell: {seen['reason']}")
        _UPDATE["notice"] = None
        return None
    first = _UPDATE["told"] != seen["theirs"]
    _UPDATE["told"] = seen["theirs"]
    _UPDATE["notice"] = f"update available: {seen['theirs'][:7]}"
    follows = f"{seen['remote']}/{seen['ref']}"
    if not first:
        return None                                          # said, or tried, for this commit already
    if seen["state"] == "differs":
        log(f"update: {follows} is at {seen['theirs'][:7]} and this checkout has commits of its own, so it cannot simply "
            f"follow. Stop the worker and run: python tools/growth_os_worker_update.py (it says what to do)")
        return None
    if mode == "notify":
        log(f"update available: {follows} is at {seen['theirs'][:7]}, this checkout is at {(seen['local'] or '?')[:7]}. "
            f"Stop the worker and run: python tools/growth_os_worker_update.py")
        return None
    log(f"update available: {follows} is at {seen['theirs'][:7]}; updating now, between jobs")
    try:
        result = tool.update(ROOT, have_lock=True, capabilities=capabilities, worker=sys.modules.get(__name__))
    except Exception as e:
        warn(f"the update did not run: {e.__class__.__name__}: {scrub(e)}")
        return None
    if result["code"] == tool.CHECK_FAILED:
        return "stop"
    if result["updated"]:
        return "restart"
    if result["code"] != tool.OK:
        warn("the update was refused (see above); this worker keeps running the code it has")
    return None


def restart(argv: list[str]) -> int:
    """Start this worker again as a new process, so the code that was just put in place runs."""
    log("starting again on the new code")
    command = [sys.executable, str(Path(__file__).resolve()), *argv]
    sys.stdout.flush()
    sys.stderr.flush()
    if os.name == "nt":                                      # no exec that keeps the console there
        return subprocess.call(command)
    os.execv(sys.executable, command)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="A local render worker for Growth OS (off unless "
                                             f"{ENABLED_VAR}=1; a dry run otherwise)")
    ap.add_argument("--once", action="store_true", help="ask for one job, do it, stop")
    ap.add_argument("--dry-run", action="store_true",
                    help=f"claim nothing and make nothing; print what would run (the default unless {ENABLED_VAR}=1)")
    ap.add_argument("--worker-name", default=DEFAULT_NAME, help=f"how this worker names itself (default {DEFAULT_NAME})")
    ap.add_argument("--job", type=Path, metavar="FILE", help="check a job (or a bare UGC spec) from a file; never makes it")
    ap.add_argument("--capabilities", default=",".join(CAPABILITIES),
                    help="what this worker takes, comma-separated (default ugc,story)")
    ap.add_argument("--interval", type=float, default=60.0, help="seconds between asks when not --once (default 60)")
    ap.add_argument("--check", action="store_true",
                    help="say which code this is and check this computer can render; asks Growth OS nothing, makes nothing")
    ap.add_argument("--version", action="store_true", help="print which code this is, and stop")
    argv = list(sys.argv[1:] if argv is None else argv)
    a = ap.parse_args(argv)
    if not NAME_RE.match(a.worker_name):
        ap.error("--worker-name: letters, digits, dot, dash and underscore only")
    capabilities = tuple(c for c in dict.fromkeys(x.strip() for x in a.capabilities.split(",")) if c)
    if not capabilities or any(c not in CAPABILITIES for c in capabilities):
        ap.error(f"--capabilities: any of {', '.join(CAPABILITIES)}")
    load_env()
    import common
    common.use_env_output_dir()                # VIDGEN_OUTPUT_DIR, as main.py and the editor read it
    if a.version:
        print(version_line(version_info(fresh=True)))
        return 0
    if a.check:
        return self_check(capabilities)
    log(version_line(version_info(fresh=True)))
    if a.dry_run or a.job is not None or not enabled():
        return dry_run(a.worker_name, capabilities, a.job)
    lock = hold_lock()
    if lock is False:
        print("error: another worker is already working in this output folder; this one did nothing",
              file=sys.stderr)
        return 3
    try:
        if a.once:
            try:
                return work_once(a.worker_name, capabilities)
            except KeyboardInterrupt:
                return 130
        log(f"working as {a.worker_name} ({', '.join(capabilities)}); Ctrl-C stops it"
            + (f"; looking for updates between jobs ({auto_update_mode()})" if auto_update_mode() else ""))
        rc = 0
        try:
            while True:
                rc = work_once(a.worker_name, capabilities)
                step = between_jobs(capabilities)
                if step == "stop":
                    print("error: the new code failed its self-check; this worker stopped. The lines above say how to go back.",
                          file=sys.stderr)
                    return 4
                if step == "restart":
                    release_lock(lock)                       # the new process takes it again
                    lock = None
                    return restart(argv)
                time.sleep(max(5.0, a.interval))
        except KeyboardInterrupt:
            log("stopped")
        return rc
    finally:
        release_lock(lock)


if __name__ == "__main__":
    sys.exit(main())
