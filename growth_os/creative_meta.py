"""The creative metadata record for a finished video (contract growth-os.creative/v1).

One small JSON file written next to the video as <output file name>.growthos.json. It says
which creative choices went into the piece (hook text, template, persona, app clips, music and
its licence, measured length, what the tool spent), so Growth OS can connect research, concept,
production, published post and performance. Slideshow Studio writes the same record.

The rules this module keeps:

  - Unknown stays unknown: a field VidGen does not know for certain is null. Nothing is guessed
    from a file name and no default is filled in that looks like a real value.
  - Additive only: the video, its other files, the CLI's output and its exit codes are exactly
    what they were. The three entry points the pipelines call (ugc_finished, story_finished,
    ugc_posted) never raise: a failure is one warning line on stderr.
  - A stable id: production_id is made once for a piece (from the UGC video's or the run's own
    id, or given in the spec) and kept; making the same piece again raises `revision`.
  - No secrets and no personal data: paths are relative to the repository, never absolute.
  - Nothing is published by this. Sending the record to Growth OS is optional (client.py) and
    off unless GROWTH_OS_URL and GROWTH_OS_TOKEN are both set.

Switch all of it off with GROWTH_OS_META=0.

Facts a pipeline does not keep are carried in a small note beside the video,
growthos.spec.json: the template a UGC video was started from, and the spec's optional
"growth_os" block:

    "growth_os": {"production_id": "vidgen-...", "finding_id": "...", "concept_id": "...",
                  "reference_urls": ["https://..."], "hook_type": "...", "platform": "tiktok",
                  "account": "...", "agent": "...", "caption": "...", "language": "en"}

Every key is optional and is copied as stated, never inferred.
"""
from __future__ import annotations

import hashlib
import json
import math
import mimetypes
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from common import ROOT, runs_dir

from . import client

SCHEMA = "growth-os.creative/v1"
TOOL = "vidgen"
SUFFIX = ".growthos.json"
NOTE_NAME = "growthos.spec.json"          # beside the video: template id and the spec's growth_os block
REGISTRY = ("_growth_os", "productions.json")   # under the output folder: the last revision of each id
ID_RE = re.compile(r"^[a-z0-9-]{8,120}$")
OFF = ("0", "false", "no", "off")
NOTE_KEYS = ("production_id", "finding_id", "concept_id", "reference_urls", "hook_type", "platform",
             "account", "agent", "caption", "language")

# Creator personas and voices as CLAUDE.md records them ("A UGC video"): Mei is VolumeReel persona
# `mina`, Ari is `terrence`, Official Iro has no persona. ugc.PERSONA_ACCOUNT holds the same three.
WALL_HOOK_CHARS = 160                        # a Wall of Text's hook_text is its opening; the rest is in tool_data
PERSONAS = {"mina": "mei", "terrence": "ari", "": "official"}
VOICE_NAMES = {"NCXuWNJQQvNzPsNoESwl": "Mia", "TX3LPaxmHKxFdv7VOQHJ": "Liam"}


# ------------------------------------------------------------------ basics ----

def enabled() -> bool:
    return os.environ.get("GROWTH_OS_META", "1").strip().lower() not in OFF


def warn(message: str) -> None:
    """One line on stderr. stdout stays what it was (tools/ugc_make.py --json prints JSON alone)."""
    try:
        print("[growth-os] warning: " + " ".join(str(message).split())[:400], file=sys.stderr)
    except Exception:
        pass


_VERSION: list = []


def tool_version() -> str | None:
    """The short git commit of this checkout, or None when it cannot be read quickly."""
    if not _VERSION:
        sha = None
        try:
            out = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                                 capture_output=True, text=True, timeout=3)
            if out.returncode == 0 and re.fullmatch(r"[0-9a-f]{4,40}", out.stdout.strip()):
                sha = out.stdout.strip()
        except Exception:
            sha = None
        _VERSION.append(sha)
    return _VERSION[0]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rel(path) -> str:
    """A path as the record may carry it: relative to the repository; under an output folder
    that sits outside the repository, relative to that folder behind "runs/"; else the bare
    file name. Never an absolute path."""
    p = Path(path)
    try:
        p = p.resolve()
    except OSError:
        pass
    for base, prefix in ((ROOT, ""), (runs_dir(), "runs/")):
        try:
            return prefix + p.relative_to(Path(base).resolve()).as_posix()
        except (ValueError, OSError):
            continue
    return p.name


def sidecar_for(output) -> Path:
    output = Path(output)
    return output.with_name(output.name + SUFFIX)


def _read_json(path: Path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _write_json(path: Path, data) -> None:
    """Written whole or not at all: a temporary file beside it, then one rename."""
    path = Path(path)
    part = path.with_name(path.name + ".part")
    try:
        with open(part, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(part, path)
    except BaseException:
        try:
            part.unlink()
        except OSError:
            pass
        raise


def read_sidecar(output) -> dict | None:
    """The record already beside a video, or None (missing, unreadable, or another schema)."""
    try:
        data = _read_json(sidecar_for(output))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("schema") == SCHEMA else None


def file_entry(path) -> dict:
    path = Path(path)
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    mime = mimetypes.guess_type(path.name)[0]
    return {"path": rel(path), "sha256": h.hexdigest(), "bytes": path.stat().st_size, "mime": mime}


def _slug(text: str, limit: int = 60) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")[:limit].strip("-")


def flag_slug(text: str) -> str:
    """A catalog caution as a flag: "simulated score" -> "simulated_score"."""
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")


def derive_id(kind: str, native_id: str) -> str:
    """The production id of a piece, made from the id VidGen already gave it (a UGC video id or
    a run id, both "<yyyymmdd>-<hhmmss>-<name>"). The same piece always gives the same id."""
    native_id = str(native_id)
    m = re.match(r"^(\d{4})(\d{2})(\d{2})-\d{6}-(.*)$", native_id)
    date, name = (f"{m.group(1)}-{m.group(2)}-{m.group(3)}", m.group(4)) if m else ("", native_id)
    digest = hashlib.sha1(f"{kind}:{native_id}".encode("utf-8")).hexdigest()[:6]
    parts = [TOOL, date, _slug(kind, 16), _slug(name), digest]
    return "-".join(p for p in parts if p)


def _text(value, limit: int = 2000) -> str | None:
    """A stated value as text, or None for anything that is not a non-empty string."""
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()[:limit]


# ------------------------------------------------- the note beside a video ----

def note_path(folder) -> Path:
    return Path(folder) / NOTE_NAME


def read_note(folder) -> dict:
    try:
        data = _read_json(note_path(folder))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def clean_block(raw) -> dict:
    """A spec's "growth_os" block, keeping only the keys the record uses and only stated values."""
    if not isinstance(raw, dict):
        return {}
    out: dict = {}
    for key in NOTE_KEYS:
        value = raw.get(key)
        if key == "reference_urls":
            urls = [u.strip() for u in value if isinstance(u, str) and re.match(r"^https?://\S+$", u.strip())] \
                if isinstance(value, list) else []
            if urls:
                out[key] = urls[:50]
        elif key == "production_id":
            if isinstance(value, str) and ID_RE.match(value):
                out[key] = value
        elif _text(value) is not None:
            out[key] = _text(value)
    return out


def write_note(folder, changes: dict) -> dict:
    """Merge `changes` ({"template_id": ..., "growth_os": {...}}) into the note beside a video."""
    folder = Path(folder)
    note = read_note(folder)
    if "template_id" in changes:
        note["template_id"] = changes["template_id"]
    block = clean_block(changes.get("growth_os"))
    if block:
        note["growth_os"] = {**(note.get("growth_os") if isinstance(note.get("growth_os"), dict) else {}), **block}
    if note:
        _write_json(note_path(folder), note)
    return note


def note_ugc_spec(video_id: str, spec: dict) -> None:
    """ugc.make(): keep the spec's "growth_os" block beside the new video. Never raises."""
    if not enabled():
        return
    try:
        block = clean_block((spec or {}).get("growth_os")) if isinstance(spec, dict) else {}
        if block:
            import ugc
            write_note(ugc.video_dir(video_id), {"growth_os": block})
    except Exception as e:
        warn(f"the growth_os block of {video_id} was not kept: {e}")


def note_ugc_template(video_id: str, template_id: str, part: str = "all") -> None:
    """ugc.apply_template(): remember which template a video was laid out from. Never raises."""
    if not enabled() or part != "all":
        return
    try:
        import ugc
        write_note(ugc.video_dir(video_id), {"template_id": str(template_id)})
    except Exception as e:
        warn(f"the template of {video_id} was not noted: {e}")


# -------------------------------------------------------------- revisions ----

def _registry_path() -> Path:
    return runs_dir().joinpath(*REGISTRY)


def _registry() -> dict:
    try:
        data = _read_json(_registry_path())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _remember(record: dict, output: Path) -> None:
    """Keep each id's last revision under the output folder, so a piece made again in a new
    folder under the same production_id still counts up. Losing this file loses nothing else."""
    try:
        path = _registry_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        data = _registry()
        data[record["production_id"]] = {"revision": record["revision"], "output": rel(output),
                                         "updated_at": record["created_at"]}
        _write_json(path, data)
    except Exception:
        pass


def _identity(kind: str, native_id: str, output: Path, block: dict) -> tuple[str, dict | None, int]:
    """(production_id, the record already beside the output, the highest revision known)."""
    before = read_sidecar(output)
    before_id = before.get("production_id") if before else None
    pid = block.get("production_id") or (before_id if isinstance(before_id, str) and ID_RE.match(before_id) else None) \
        or derive_id(kind, native_id)
    known = 0
    if before and before_id == pid and isinstance(before.get("revision"), int) and not isinstance(before.get("revision"), bool):
        known = max(known, before["revision"])
    seen = _registry().get(pid)
    if isinstance(seen, dict) and isinstance(seen.get("revision"), int) and not isinstance(seen.get("revision"), bool):
        known = max(known, seen["revision"])
    return pid, (before if before and before_id == pid else None), max(0, known)


# ------------------------------------------------------------- the record ----

def _variables(**known) -> dict:
    out = {"hook_text": None, "hook_type": None, "format": None, "template_id": None, "persona": None,
           "voice": None, "gameplay_footage": None, "app_clips": None, "audio": None, "caption_style": None,
           "caption": None, "duration_seconds": None, "slide_count": None, "aspect_ratio": None, "language": None}
    unknown = set(known) - set(out)
    if unknown:
        raise KeyError(f"not a variable of the contract: {sorted(unknown)}")
    out.update(known)
    return out


def _cost(items: list[dict]) -> dict:
    amounts = [i.get("amount_usd") for i in items]
    total = round(sum(amounts), 4) if items and all(isinstance(a, (int, float)) and not isinstance(a, bool) for a in amounts) else None
    return {"estimated_usd": total, "items": items}


def _record(production_id: str, revision: int, created_at: str, title, block: dict, variables: dict,
            cost_items: list[dict], outputs: list[dict], flags: list[str], tool_data: dict) -> dict:
    """The record, keys in the contract's order."""
    return {
        "schema": SCHEMA,
        "production_id": production_id,
        "revision": revision,
        "tool": TOOL,
        "tool_version": tool_version(),
        "kind": "video",
        "workspace": os.environ.get("GROWTH_OS_WORKSPACE", "").strip() or "iro",
        "created_at": created_at,
        "title": _text(title, 200),
        "agent": _text(os.environ.get("GROWTH_OS_AGENT"), 80) or block.get("agent"),
        "variables": variables,
        "cost": _cost(cost_items),
        "source": {"finding_id": block.get("finding_id"), "concept_id": block.get("concept_id"),
                   "reference_urls": list(block.get("reference_urls") or [])},
        "intended": {"platform": block.get("platform"), "account": block.get("account")},
        "outputs": outputs,
        "flags": list(dict.fromkeys(flags)),
        "tool_data": tool_data,
    }


def _video_facts(path: Path) -> tuple[float | None, int | None, int | None]:
    """(seconds, width, height) measured from the file; None for what could not be read."""
    seconds = width = height = None
    try:
        from media import _probe, probe_duration
        try:
            seconds = round(float(probe_duration(path)), 2)
        except Exception:
            seconds = None
        try:
            w, h = (int(x) for x in _probe(path, "stream=width,height", stream="v:0").splitlines()[0].split(",")[:2])
            width, height = w, h
        except Exception:
            width = height = None
    except Exception:
        pass
    return seconds, width, height


def _aspect(width, height) -> str | None:
    if not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0:
        return None
    g = math.gcd(width, height)
    return f"{width // g}:{height // g}"


# ------------------------------------------------------------------- music ----

def _music_catalog() -> dict:
    """The library catalog by file name (tools/music_library/catalog.json: metadata only; the
    audio itself is never opened here)."""
    try:
        data = _read_json(ROOT / "tools" / "music_library" / "catalog.json")
    except (OSError, ValueError):
        return {}
    out = {}
    for t in data.get("tracks") or []:
        if isinstance(t, dict):
            for f in t.get("files") or []:
                if isinstance(f, dict) and isinstance(f.get("name"), str):
                    out[f["name"]] = t
    return out


def licence_label(track: dict | None) -> str | None:
    """The catalog's licensing as one word for the record; None for a track not in the catalog."""
    if not track:
        return None
    lic = track.get("licensing") or {}
    use = lic.get("commercial_use")
    if use == "cleared_with_attribution":
        return "CC BY" if str(lic.get("status") or "").upper().startswith("CC BY") else "cleared_with_attribution"
    return {"tiktok_native_only": "tiktok_native", "not_cleared": "not_cleared"}.get(use, "unknown")


def _audio(file_name: str, level, explicit_none: bool) -> tuple[dict | None, list[str], dict | None]:
    """(variables.audio, the music's flags, its catalog licensing) for a track file."""
    if not file_name:
        return ({"track_id": ""} if explicit_none else None), [], None
    track = _music_catalog().get(file_name)
    artist = track.get("artist") if track else None
    if isinstance(artist, str) and artist.lower().startswith("unknown"):
        artist = None                            # the catalog itself says it does not know
    licence = licence_label(track)
    audio = {"track_id": track.get("id") if track else None, "title": track.get("title") if track else None,
             "artist": artist, "licence": licence,
             "level": level if isinstance(level, (int, float)) and not isinstance(level, bool) else None}
    flags = {"CC BY": ["music_credit_required"], "cleared_with_attribution": ["music_credit_required"],
             "tiktok_native": ["music_tiktok_native"], "not_cleared": ["music_not_cleared"],
             "unknown": ["music_rights_unknown"], None: ["music_not_in_catalog"]}[licence]
    return audio, flags, ((track.get("licensing") or None) if track else None)


def _elevenlabs_price() -> float | None:
    """USD per 1000 characters as config.yaml already states it (elevenlabs.cost_per_1k_chars,
    config.local.yaml wins). Read directly: loading the whole config here would have side effects."""
    try:
        import yaml
        price = None
        for name in ("config.yaml", "config.local.yaml"):
            p = ROOT / name
            if p.is_file():
                data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
                value = (data.get("elevenlabs") or {}).get("cost_per_1k_chars") if isinstance(data, dict) else None
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    price = float(value)
        return price
    except Exception:
        return None


# --------------------------------------------------------------- UGC video ----

def _publications(posts) -> list[dict]:
    """The posts VidGen's own Post made of this video (ugc.add_post), one row per account."""
    out = []
    for p in posts or []:
        if not isinstance(p, dict) or not p.get("id"):
            continue
        accounts = [a for a in (p.get("accounts") or []) if isinstance(a, dict)] or [{}]
        for a in accounts:
            out.append({"provider": "postbridge", "provider_post_id": str(p["id"]),
                        "platform": _text(a.get("platform"), 40), "account": _text(a.get("username"), 80),
                        "status": _text(p.get("status"), 40), "scheduled_at": p.get("scheduled_at") or None,
                        "tiktok_draft": p.get("tiktok_draft") if isinstance(p.get("tiktok_draft"), bool) else None,
                        "posted_at_local": _text(p.get("at"), 40)})
    return out


def _spoken_lines(timeline: list, before: dict | None, revision: int, started: float | None) -> list[dict]:
    """Each spoken line once: its voice, its length, and whether this piece paid for it. A line
    is spoken once and cached (ugc._voice), so it was paid for by this render only when its
    cached file was written after the render began; a line already there before is "cached"
    (paid for earlier, by this piece or another: not known), unless an earlier revision of this
    record saw it being made."""
    import ugc
    earlier = {}
    for row in ((before or {}).get("tool_data") or {}).get("spoken_lines") or []:
        if isinstance(row, dict) and row.get("key") and isinstance(row.get("paid_in_revision"), int):
            earlier[row["key"]] = row["paid_in_revision"]
    out, seen = [], set()
    for k, p in enumerate(timeline):
        say = p.get("say")
        if not isinstance(say, dict) or not say.get("text"):
            continue
        key = hashlib.sha1(f"{say['voice']}|{say['text']}".encode()).hexdigest()[:16]
        if key in seen:
            continue
        seen.add(key)
        paid = earlier.get(key)
        if paid is None and started is not None:
            try:
                made = (ugc.root() / "_voices" / f"{key}.mp3").stat().st_mtime
                paid = revision if made >= started - 1.0 else None
            except OSError:
                paid = None
        out.append({"key": key, "piece": k + 1, "voice_id": say.get("voice") or None, "text": say["text"],
                    "characters": len(say["text"]), "paid_in_revision": paid})
    return out


def _piece_speed(piece: dict) -> float:
    """A piece's playback speed (ugc.py "speed"). ugc.py leaves the key out at 1x, so a piece
    without it played at 1x: that is known, not a guess."""
    value = piece.get("speed")
    return round(float(value), 2) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else 1.0


def _plays_seconds(piece: dict) -> float | None:
    """How long the piece lasts in the video: the stretch of the clip it uses ("seconds") divided
    by its speed. None when the piece has no "seconds" (it plays its clip whole, and the clip's
    length is not in the state)."""
    seconds = piece.get("seconds")
    if not isinstance(seconds, (int, float)) or isinstance(seconds, bool):
        return None
    return round(float(seconds) / _piece_speed(piece), 3)


def ugc_record(video_id: str, state: dict | None = None, started: float | None = None,
               rerender: bool = True) -> tuple[dict, Path]:
    """The record of one made UGC video and the file it describes. `state` is ugc.state() when
    the caller has it; `started` is when this render began (time.time()). `rerender` False is for
    a video that already exists (tools/growth_os_meta.py): the revision moves only when the file
    is not the one the last record described."""
    import ugc
    state = state or ugc.state(video_id)
    folder = ugc.video_dir(video_id)
    output = folder / "final.mp4"
    if not output.is_file():
        raise FileNotFoundError(f"{video_id} has no final.mp4")
    try:
        raw = ugc.load(video_id)
    except Exception:
        raw = {}
    note = read_note(folder)
    block = clean_block(note.get("growth_os"))
    pid, before, known = _identity("ugc", video_id, output, block)
    entry = file_entry(output)
    if rerender:
        revision, created_at = known + 1, _now()
    else:
        same = bool(before) and any(isinstance(o, dict) and o.get("sha256") == entry["sha256"] for o in before.get("outputs") or [])
        revision = max(1, known) if same or not known else known + 1
        created_at = before["created_at"] if same and isinstance(before.get("created_at"), str) else _iso(output.stat().st_mtime)

    timeline = state.get("timeline") or []
    try:
        catalog = {c["path"].name: c for c in ugc.library()}
    except Exception:
        catalog = {}
    app_clips, reactions, clips, flags, presets = [], [], [], [], []
    for p in timeline:
        for ov in p.get("overlays") or []:
            if ov.get("preset") and ov["preset"] not in presets:
                presets.append(ov["preset"])
        if p.get("type") == "reaction":
            if p.get("clip"):
                reactions.append(p["clip"])
            continue
        file = p.get("file") or ""
        if not file or file in app_clips:
            continue
        app_clips.append(file)
        kind, _, name = file.partition("/")
        c = catalog.get(name) if kind == "lib" else None
        clips.append({"id": file, "library_id": c.get("id") if c else None, "title": c.get("title") if c else None,
                      "category": c.get("category") if c else None, "feature": c.get("feature") if c else None,
                      "theme": c.get("theme") if c else None, "app_version": c.get("app_version") if c else None,
                      "flags": list(c.get("flags") or []) if c else None})
        flags += [flag_slug(f) for f in (c.get("flags") or [])] if c else []
        if kind == "app":
            flags.append("legacy_app_screen")           # ugc.demos() marks assets/screens/ recordings legacy

    first = timeline[0] if timeline else {}
    opening = sorted((ov for ov in first.get("overlays") or [] if ov.get("text")),
                     key=lambda ov: float(ov.get("start") or 0.0))
    first_say = first.get("say") if isinstance(first.get("say"), dict) else None
    hook_text = opening[0]["text"] if opening else (first_say or {}).get("text") or None
    hook_preset = opening[0].get("preset") if opening else (presets[0] if presets else None)

    # A Wall of Text video (ugc.py "format": "wall_of_text") is one long text over one looping
    # clip. Its text is the whole message: the hook field takes its opening (the hook fields
    # are short), the full text stays in tool_data.wall. A Hook + Demo state has no "format"
    # key, so it keeps the labels it always had.
    is_wall = state.get("format") == "wall_of_text"
    wall = state.get("wall") if is_wall and isinstance(state.get("wall"), dict) else {}
    wall_text = wall.get("text") if isinstance(wall.get("text"), str) and wall.get("text").strip() else None
    wall_info = state.get("wall_info") if is_wall and isinstance(state.get("wall_info"), dict) else {}
    if is_wall:
        hook_text = wall_text.strip()[:WALL_HOOK_CHARS] if wall_text else None
        hook_preset = wall.get("preset") or "wall_of_text"
        if wall.get("preset") and wall["preset"] not in presets:
            presets.append(wall["preset"])

    spoken = _spoken_lines(timeline, before, revision, started)
    voice = None
    if spoken:
        vid = spoken[0]["voice_id"]
        voice = {"provider": "elevenlabs", "voice_id": vid, "name": VOICE_NAMES.get(vid)}
    paid = sum(row["characters"] for row in spoken if row["paid_in_revision"] is not None)
    cost_items = []
    if paid:
        price = _elevenlabs_price()
        cost_items.append({"service": "elevenlabs", "units": paid, "unit": "characters",
                           "amount_usd": round(paid / 1000 * price, 4) if price is not None else None})

    bed = state.get("music") or {}
    audio, music_flags, licensing = _audio(bed.get("track") or "", bed.get("level"), explicit_none=True)
    flags += music_flags
    rights = state.get("music_rights") or {}
    if rights.get("review"):
        flags.append("music_rights_review")
    if state.get("stale"):
        flags.append("spec_changed_since_render")

    seconds, width, height = _video_facts(output)
    made_seconds = state.get("seconds") if state.get("made") else None
    persona = str(state.get("persona") or "")
    variables = _variables(
        hook_text=hook_text,
        hook_type=block.get("hook_type"),
        format="ugc_wall_of_text" if is_wall else "ugc_reaction" if first.get("type") == "reaction" else "ugc",
        template_id=_text(note.get("template_id"), 100),
        persona=PERSONAS.get(persona, persona),
        voice=voice,
        gameplay_footage=None,                  # VidGen keeps no gameplay/app split: every demo piece is in app_clips
        app_clips=app_clips,
        audio=audio,
        caption_style=hook_preset,
        caption=block.get("caption"),
        duration_seconds=made_seconds if isinstance(made_seconds, (int, float)) else seconds,
        aspect_ratio=_aspect(width, height),
        language=block.get("language"),
    )
    tool_data = {
        "pipeline": "ugc",
        "video_id": video_id,
        "render_version": ugc.RENDER_VERSION,
        "volumereel_persona": persona or None,
        "reactions": reactions,
        "clips": clips,
        "text_presets": presets,
        "ugc_format": state.get("format") if isinstance(state.get("format"), str) else None,
        "wall": {"text": wall_text, "characters": len(wall_text) if wall_text else None,
                 "preset": wall.get("preset"), "size": wall_info.get("size"),
                 "auto_size": wall_info.get("auto_size"), "lines": wall_info.get("lines"),
                 "reading_seconds": wall_info.get("reading_seconds"), "duration": state.get("duration"),
                 "loop": first.get("loop"), "warnings": list(wall_info.get("warnings") or [])} if is_wall else None,
        "pieces": [{"type": p.get("type"), "clip": p.get("clip") if p.get("type") == "reaction" else None,
                    "file": p.get("file") if p.get("type") == "demo" else None,
                    "start": p.get("start"), "seconds": p.get("seconds"), "layout": p.get("layout"),
                    "speed": _piece_speed(p), "plays_seconds": _plays_seconds(p),
                    "actor_audio": bool(p.get("actor_audio")),
                    "overlays": [{"text": ov.get("text"), "preset": ov.get("preset"), "y": ov.get("y"),
                                  "start": ov.get("start"), "end": ov.get("end")} for ov in p.get("overlays") or []],
                    "say": bool(p.get("say"))} for p in timeline],
        "spoken_lines": spoken,
        "music": {**{k: bed.get(k) for k in ("track", "level", "start", "loop", "fade_in", "fade_out", "duck", "duck_level")},
                  "licensing": licensing} if bed else None,
        "music_pick": state.get("music_pick"),
        "music_rights": {k: rights.get(k) for k in ("class", "label", "credit", "issues", "review")} if rights else None,
        "warnings": list(state.get("warnings") or []),
        "publications": _publications(raw.get("posts")),
    }
    record = _record(pid, revision, created_at, state.get("name"), block, variables, cost_items, [entry], flags, tool_data)
    return record, output


# ------------------------------------------------------------- story video ----

def _cost_items_from_rows(rows, config: dict) -> list[dict]:
    """steps/assemble.cost_report()'s rows (the estimate the assemble step already prints, from
    the prices in config.yaml) as cost items. Units are read from the row's own label; a label
    this does not recognise keeps its amount and has no units."""
    providers = (config.get("providers") or {}) if isinstance(config, dict) else {}
    out = []
    for label, usd in rows:
        label = str(label)
        service, units, unit = label.split(" (")[0], None, None
        m = re.match(r"^images \((\d+) keyframes \+ (\d+) sheets\)", label)
        if m:
            service, units, unit = str(providers.get("images") or "images"), int(m.group(1)) + int(m.group(2)), "images"
        m = re.match(r"^video \((\d+) clips x (\d+)s\)", label)
        if m:
            service, units, unit = str(providers.get("video") or "video"), int(m.group(1)) * int(m.group(2)), "seconds"
        m = re.match(r"^video \(\d+ clips, ([\d.]+)s\)", label)
        if m:
            service, units, unit = str(providers.get("video") or "video"), float(m.group(1)), "seconds"
        m = re.match(r"^talking \(\d+ clips, ([\d.]+)s\)", label)
        if m:
            service, units, unit = "fal", float(m.group(1)), "seconds"
        m = re.match(r"^song \(([\d.]+)s\)", label)
        if m:
            service, units, unit = "elevenlabs", float(m.group(1)), "seconds"
        m = re.match(r"^voice \((\d+) chars\)", label)
        if m:
            service, units, unit = "elevenlabs", int(m.group(1)), "characters"
        if label.startswith("review"):
            service = "anthropic"
        if units == 0 and not usd:
            continue                             # nothing of this kind was made
        out.append({"service": service, "units": units, "unit": unit,
                    "amount_usd": round(float(usd), 4) if isinstance(usd, (int, float)) and not isinstance(usd, bool) else None})
    return out


def story_record(run_dir, config: dict | None = None, rerender: bool = True) -> tuple[dict, Path]:
    """The record of a run's final.mp4 (the run.json pipeline: script, images, video, voice,
    assemble, or the Claude Code engine). `config` is the loaded config when the caller has it;
    without it, what only the config knows (caption style, cost estimate) stays null."""
    run_dir = Path(run_dir)
    output = run_dir / "final.mp4"
    if not output.is_file():
        raise FileNotFoundError(f"{run_dir.name} has no final.mp4")
    try:
        meta = _read_json(run_dir / "run.json")
        meta = meta if isinstance(meta, dict) else {}
    except (OSError, ValueError):
        meta = {}
    try:
        script = _read_json(run_dir / "script.json")
        script = script if isinstance(script, dict) and isinstance(script.get("shots"), list) else None
    except (OSError, ValueError):
        script = None
    note = read_note(run_dir)
    block = clean_block(note.get("growth_os"))
    pid, before, known = _identity("story", run_dir.name, output, block)
    entry = file_entry(output)
    if rerender:
        revision, created_at = known + 1, _now()
    else:
        same = bool(before) and any(isinstance(o, dict) and o.get("sha256") == entry["sha256"] for o in before.get("outputs") or [])
        revision = max(1, known) if same or not known else known + 1
        created_at = before["created_at"] if same and isinstance(before.get("created_at"), str) else _iso(output.stat().st_mtime)

    engine = str(meta.get("engine") or "ai")
    shots = [s for s in (script or {}).get("shots") or [] if isinstance(s, dict)]
    first = shots[0] if shots else {}
    hook_text = _text(first.get("vo_line")) or _text(first.get("card")) or _text(first.get("label"))

    app_clips = None
    if script is not None:
        app_clips = []
        for s in shots:
            screen = str(s.get("app_screen") or "").strip()
            if screen:
                screen = rel(screen) if Path(screen).is_absolute() else Path(screen).as_posix()
                if screen not in app_clips:
                    app_clips.append(screen)

    # The voices that were really spoken: each shot's timing file names the voice it used.
    voices, characters = {}, 0
    for f in sorted((run_dir / "audio").glob("*.json")) if (run_dir / "audio").is_dir() else []:
        try:
            t = _read_json(f)
        except (OSError, ValueError):
            continue
        if isinstance(t, dict) and t.get("voice_id") and int(t.get("characters") or 0) > 0:
            voices.setdefault(str(t.get("speaker") or ""), str(t["voice_id"]))
            characters += int(t.get("characters") or 0)
    distinct = sorted(set(voices.values()))
    voice = {"provider": "elevenlabs", "voice_id": distinct[0], "name": VOICE_NAMES.get(distinct[0])} if len(distinct) == 1 else None

    audio, music_flags, licensing, bed, song = None, [], None, None, None
    caption_style, cost_items, cost_rows = None, [], None
    fmt = (config.get("format") or {}) if isinstance(config, dict) else {}
    if isinstance(config, dict):
        try:
            import caption_styles
            caption_style = caption_styles.for_run(run_dir, config)
        except Exception:
            caption_style = None
        try:
            from steps.song import is_song
            song = bool(is_song(config))
        except Exception:
            song = None
        try:
            import music
            bed = music.for_run(run_dir, config)
            if not song:
                if bed.get("own"):
                    audio, music_flags, licensing = _audio(bed.get("track") or "", bed.get("level"), explicit_none=True)
                elif bed.get("file") is not None:        # the config's music bed: a file, not a library pick
                    audio, music_flags, licensing = _audio(Path(bed["file"]).name, bed.get("level"), explicit_none=False)
        except Exception:
            audio, music_flags, licensing, bed = None, [], None, None
        if engine == "ai" and script is not None:
            try:
                from steps import assemble
                rows = assemble.cost_report(run_dir, script, config)
                cost_rows = [{"label": str(a), "usd": round(float(b), 4)} for a, b in rows]
                cost_items = _cost_items_from_rows(rows, config)
            except Exception:
                cost_items, cost_rows = [], None

    seconds, width, height = _video_facts(output)
    variables = _variables(
        hook_text=hook_text,
        hook_type=block.get("hook_type"),
        format=_text(meta.get("format"), 80) or _text(fmt.get("name"), 80),
        template_id=_text(meta.get("ready_script"), 100),
        persona=None,                           # a story has a cast, not a creator persona
        voice=voice,
        gameplay_footage=None,
        app_clips=app_clips,
        audio=audio,
        caption_style=caption_style,
        caption=block.get("caption"),
        duration_seconds=seconds,
        aspect_ratio=_aspect(width, height),
        language=block.get("language"),
    )
    tool_data = {
        "pipeline": "story",
        "run_id": run_dir.name,
        "engine": engine,
        "premise": _text(meta.get("premise")),
        "length": _text(meta.get("length"), 40),
        "cast": meta.get("cast") if isinstance(meta.get("cast"), list) else [],
        "screens": [rel(s) if Path(s).is_absolute() else Path(s).as_posix()
                    for s in (meta.get("screens") or []) if isinstance(s, str)],
        "shots": len(shots) if script is not None else None,
        "spoken_shots": sum(1 for s in shots if str(s.get("vo_line") or "").strip()) if script is not None else None,
        "first_shot": {k: first.get(k) for k in ("vo_line", "speaker", "card", "label") if first.get(k)} if first else None,
        "voices": voices,
        "voice_characters": characters,
        "song": song,
        "music": ({**{k: bed.get(k) for k in ("track", "title", "level", "loud", "voices", "speed", "start", "own")},
                   "licensing": licensing} if isinstance(bed, dict) else None),
        "cost_rows": cost_rows,
    }
    title = (script or {}).get("title") if isinstance((script or {}).get("title"), str) else None
    record = _record(pid, revision, created_at, title or meta.get("premise"), block, variables, cost_items,
                     [entry], list(music_flags), tool_data)
    return record, output


# ------------------------------------------------- any other finished video ----

def generic_record(output, rerender: bool = False) -> tuple[dict, Path]:
    """A video VidGen made in a pipeline that keeps no state this module reads (a lesson, a
    Contrast video, a penguin video): the file and what can be measured from it. Every creative
    field is null."""
    output = Path(output)
    if not output.is_file():
        raise FileNotFoundError(f"{output.name} is not a file")
    block = clean_block(read_note(output.parent).get("growth_os"))
    try:
        where = str(output.resolve())
    except OSError:
        where = str(output)
    if not block.get("production_id") and not read_sidecar(output):
        # no id of VidGen's own to build on: the folder and file name, and a digest of where it is
        digest = hashlib.sha1(where.encode("utf-8")).hexdigest()[:6]
        block = {**block, "production_id": "-".join(x for x in (TOOL, "video", _slug(output.parent.name, 40),
                                                                 _slug(output.stem, 40), digest) if x)}
    pid, before, known = _identity("video", rel(output), output, block)
    entry = file_entry(output)
    same = bool(before) and any(isinstance(o, dict) and o.get("sha256") == entry["sha256"] for o in before.get("outputs") or [])
    if rerender:
        revision, created_at = known + 1, _now()
    else:
        revision = max(1, known) if same or not known else known + 1
        created_at = before["created_at"] if same and isinstance(before.get("created_at"), str) else _iso(output.stat().st_mtime)
    seconds, width, height = _video_facts(output)
    variables = _variables(duration_seconds=seconds, aspect_ratio=_aspect(width, height),
                           hook_type=block.get("hook_type"), caption=block.get("caption"), language=block.get("language"))
    record = _record(pid, revision, created_at, None, block, variables, [], [entry], [], {"pipeline": None})
    return record, output


# ------------------------------------------------------- writing and sending ----

def write(record: dict, output) -> Path:
    """Write the record beside its video and remember its revision. Raises on failure."""
    path = sidecar_for(output)
    _write_json(path, record)
    _remember(record, Path(output))
    return path


def send(record: dict) -> dict | None:
    """POST the record to Growth OS when it is configured (both variables set). Never raises;
    a failure is one warning line. Returns the call's result, or None when nothing was sent."""
    try:
        if not client.configured():
            return None
        result = client.post_json("/api/v1/productions", record)
        if not result["ok"]:
            warn(f"the record {record.get('production_id')} was not sent: {result['error']}")
        return result
    except Exception as e:
        warn(f"the record was not sent: {e}")
        return None


def send_publication(production_id: str, row: dict) -> dict | None:
    """Tell Growth OS which scheduler post a production became (it records a link; it posts
    nothing). Never raises."""
    try:
        if not client.configured():
            return None
        body = {"provider": row.get("provider"), "provider_post_id": row.get("provider_post_id"),
                "platform": row.get("platform"), "account": row.get("account")}
        result = client.post_json(f"/api/v1/productions/{production_id}/publications", body)
        if not result["ok"]:
            warn(f"the post {body['provider_post_id']} was not linked to {production_id}: {result['error']}")
        return result
    except Exception as e:
        warn(f"the post was not linked: {e}")
        return None


# ------------------------------------- the entry points the pipelines call ----
# Each is safe to call from a render: it never raises and prints nothing when all is well.

def ugc_finished(video_id: str, state: dict | None = None, started: float | None = None) -> dict | None:
    """End of ugc.produce(): write final.mp4.growthos.json, then send it if configured."""
    if not enabled():
        return None
    try:
        record, output = ugc_record(video_id, state, started)
        write(record, output)
    except Exception as e:
        warn(f"no creative metadata for {video_id}: {e.__class__.__name__}: {e}")
        return None
    send(record)
    return record


def story_finished(run_dir, config: dict | None = None) -> dict | None:
    """End of the assemble step (and of the Claude Code engine's render): the same for a run."""
    if not enabled():
        return None
    try:
        record, output = story_record(run_dir, config)
        write(record, output)
    except Exception as e:
        warn(f"no creative metadata for {Path(run_dir).name}: {e.__class__.__name__}: {e}")
        return None
    send(record)
    return record


def ugc_posted(video_id: str, post: dict) -> dict | None:
    """After VidGen's own Post has succeeded (server.py, ugc.add_post): note the Post Bridge
    post in the record's tool_data.publications and, if Growth OS is configured, link it there.
    It changes nothing about what was posted or when, and it never raises."""
    if not enabled():
        return None
    try:
        import ugc
        output = ugc.video_dir(video_id) / "final.mp4"
        record = read_sidecar(output)
        posts = ugc.load(video_id).get("posts")
        if record is None:
            record, output = ugc_record(video_id, rerender=False)
        else:
            record.setdefault("tool_data", {})["publications"] = _publications(posts)
        write(record, output)
    except Exception as e:
        warn(f"the post of {video_id} was not noted: {e.__class__.__name__}: {e}")
        return None
    try:
        if client.configured():
            send(record)                        # so the production exists before it is linked
            mine = [r for r in record["tool_data"].get("publications") or []
                    if r.get("provider_post_id") == str((post or {}).get("id"))]
            for row in mine:
                send_publication(record["production_id"], row)
    except Exception as e:
        warn(f"the post of {video_id} was not linked: {e}")
    return record
