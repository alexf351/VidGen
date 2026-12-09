"""One catalog of the media VidGen already has, for Growth OS (schema growth-os.assets/v1).

    python tools/growth_os_assets.py                       # a summary: counts by kind and by licence
    python tools/growth_os_assets.py --out manifest.json   # write the whole manifest
    python tools/growth_os_assets.py --no-hash             # faster: no sha256
    python tools/growth_os_assets.py --send                # also send it to Growth OS (off by default)

The manifest REFERENCES each file where it is. Nothing is copied, moved, uploaded or changed,
and nothing is written unless --out names a file. It runs offline.

What it lists:

  - the Iro 4.0 demo library (assets/iro-4.0/demo-library/catalog.json and clips/), with the
    catalog's flags (fixture AI output, simulated score, sample names, seeded progress);
  - the Iro 4.0 App Store screenshots and raw captures, the app screen library (assets/screens/)
    and the archived Iro 3.20 screens (assets/archive/);
  - your own demo videos (assets/demos/) and the handheld pilot's plates, when they are here;
  - the creators (Mei, Ari, Official Iro) and their voices, by id only;
  - the UGC templates, the story formats and their ready-made scripts, the starter sets;
  - the text overlay presets and the caption styles;
  - the mascot, the icons, the logos and the fonts;
  - the music library: tools/music_library/catalog.json's metadata and licensing for all 103
    tracks. The audio is referenced by where it lives (the private repository), never opened,
    never copied, and it does not have to be downloaded.

Licence and source facts come only from what this repository records (the catalogs, the
READMEs, CLAUDE.md, the licence files beside the fonts). What is not recorded is "unknown":
nothing is assumed to be owned.

A file that is here and under 200 MB gets its sha256; the music keeps the sha256 the catalog
records. The assets are in a fixed order, so two runs on the same checkout give the same
manifest apart from generated_at.

--send posts it to {GROWTH_OS_URL}/api/v1/assets/import with the GROWTH_OS_TOKEN bearer token,
200 assets at a time. A failure is a warning, never an error.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SCHEMA = "growth-os.assets/v1"
SOURCE = "vidgen"
KINDS = ("gameplay_footage", "handheld_footage", "app_clip", "actor", "voice", "audio", "template", "brand",
         "overlay_preset", "other")
STORAGES = ("git", "local_only", "private_repo", "external")
LICENCES = ("owned", "cc_by", "licensed", "not_cleared", "tiktok_native", "unknown")
ASSET_KEYS = ("asset_id", "kind", "title", "path", "storage", "locator", "mime", "bytes", "sha256",
              "duration_seconds", "width", "height", "tags", "flags", "source", "licence", "tool_data")
HASH_MAX_BYTES = 200 * 1024 * 1024
# the media folders .gitignore keeps out of git (used only when git itself cannot be asked)
LOCAL_ONLY = ("assets/music/", "assets/demos/", "assets/screens/mine/", "assets/handheld/", "runs/", "library/", "cache/")
BATCH = 200
MIMES = {".otf": "font/otf", ".ttf": "font/ttf", ".yaml": "application/yaml", ".json": "application/json",
         ".mp4": "video/mp4", ".mov": "video/quicktime", ".m4v": "video/x-m4v", ".mp3": "audio/mpeg",
         ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".webm")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".oga", ".opus", ".flac")

# The creators and their voices exactly as CLAUDE.md records them ("A UGC video"): Mei is
# VolumeReel persona `mina` (voice Mia), Ari is `terrence` (voice Liam), Official Iro has no
# persona. Ids only: no picture, clip or sound of a creator is in this repository.
CREATORS = (
    {"id": "mei", "title": "Mei", "persona": "mina", "voice_id": "NCXuWNJQQvNzPsNoESwl", "voice_name": "Mia"},
    {"id": "ari", "title": "Ari", "persona": "terrence", "voice_id": "TX3LPaxmHKxFdv7VOQHJ", "voice_name": "Liam"},
    {"id": "official", "title": "Official Iro", "persona": None, "voice_id": "UgBBYS2sOqTuMpoF3BR0", "voice_name": None},
)


# ------------------------------------------------------------------ basics ----

def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def tool_version() -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, timeout=5)
        sha = out.stdout.strip()
        return sha if out.returncode == 0 and re.fullmatch(r"[0-9a-f]{4,40}", sha) else None
    except Exception:
        return None


def tracked_files() -> set[str] | None:
    """Every path git tracks (repo-relative, forward slashes), or None when git cannot say."""
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, timeout=20)
        if out.returncode != 0:
            return None
        return {p for p in out.stdout.decode("utf-8", "replace").split("\0") if p}
    except Exception:
        return None


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def flag(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")


def read_json(rel: str):
    try:
        return json.loads((ROOT / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def read_yaml(rel: str):
    try:
        import yaml
        return yaml.safe_load((ROOT / rel).read_text(encoding="utf-8"))
    except Exception:
        return None


def mime_of(name: str) -> str | None:
    ext = Path(name).suffix.lower()
    return MIMES.get(ext) or mimetypes.guess_type(name)[0]


class Builder:
    """Collects the assets. `hashing` and `probing` switch the slow reads off."""

    def __init__(self, hashing: bool = True, probing: bool = True):
        self.hashing, self.probing = hashing, probing
        self.tracked = tracked_files()
        self.assets: list[dict] = []

    # -- file facts --
    def in_git(self, rel: str) -> bool:
        if self.tracked is not None:
            return rel in self.tracked
        # git cannot say (a copy without its history): go by the folders .gitignore keeps out
        return (ROOT / rel).is_file() and not rel.startswith(LOCAL_ONLY)

    def sha256(self, path: Path) -> str | None:
        if not self.hashing:
            return None
        try:
            if path.stat().st_size > HASH_MAX_BYTES:
                return None
            h = hashlib.sha256()
            with open(path, "rb") as f:
                for block in iter(lambda: f.read(1024 * 1024), b""):
                    h.update(block)
            return h.hexdigest()
        except OSError:
            return None

    def shape(self, path: Path) -> tuple[float | None, int | None, int | None]:
        """(seconds, width, height) read from the file itself; None for what cannot be read."""
        if not self.probing:
            return None, None, None
        ext = path.suffix.lower()
        try:
            if ext in IMAGE_EXT:
                from PIL import Image
                with Image.open(path) as im:
                    return None, int(im.size[0]), int(im.size[1])
            if ext in VIDEO_EXT:
                out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                      "stream=width,height:format=duration", "-of", "json", str(path)],
                                     capture_output=True, text=True, timeout=30)
                data = json.loads(out.stdout or "{}")
                stream = (data.get("streams") or [{}])[0]
                seconds = data.get("format", {}).get("duration")
                return (round(float(seconds), 2) if seconds else None,
                        int(stream["width"]) if stream.get("width") else None,
                        int(stream["height"]) if stream.get("height") else None)
        except Exception:
            pass
        return None, None, None

    # -- adding --
    def add(self, asset_id: str, kind: str, title: str | None, *, path: str | None = None, storage: str = "git",
            locator: str | None = None, mime: str | None = None, size: int | None = None, sha256: str | None = None,
            seconds: float | None = None, width: int | None = None, height: int | None = None, tags=(), flags=(),
            origin: str = "unknown", url: str | None = None, creator: str | None = None, licence: str = "unknown",
            licence_name: str | None = None, attribution: str | None = None, notes: str | None = None,
            tool_data: dict | None = None) -> dict:
        asset = {
            "asset_id": f"{SOURCE}:{asset_id}", "kind": kind, "title": title, "path": path, "storage": storage,
            "locator": locator, "mime": mime, "bytes": size, "sha256": sha256, "duration_seconds": seconds,
            "width": width, "height": height,
            "tags": [t for t in dict.fromkeys(str(t) for t in tags if t)],
            "flags": [f for f in dict.fromkeys(str(f) for f in flags if f)],
            "source": {"origin": origin, "url": url or None, "creator": creator or None},
            "licence": {"status": licence, "name": licence_name or None, "attribution": attribution or None,
                        "notes": notes or None},
            "tool_data": tool_data or {},
        }
        self.assets.append(asset)
        return asset

    def add_file(self, asset_id: str, kind: str, title: str | None, rel: str, *, seconds=None, width=None,
                 height=None, probe: bool = True, **more) -> dict | None:
        """A file of this checkout: in git ("git", path set) or only on this computer
        ("local_only", path null and the place kept in the locator). Skipped when it is not here."""
        path = ROOT / rel
        if not path.is_file():
            return None
        tracked = self.in_git(rel)
        if probe and (seconds is None or width is None or height is None):
            s, w, h = self.shape(path)
            seconds, width, height = seconds if seconds is not None else s, width or w, height or h
        return self.add(asset_id, kind, title, path=rel if tracked else None,
                        storage="git" if tracked else "local_only", locator=rel if tracked else f"local:{rel}",
                        mime=mime_of(rel), size=path.stat().st_size, sha256=self.sha256(path),
                        seconds=seconds, width=width, height=height, **more)


# ------------------------------------------------- the Iro 4.0 demo library ----

DEMO_DIR = "assets/iro-4.0/demo-library"


def demo_library(b: Builder) -> None:
    cat = read_json(f"{DEMO_DIR}/catalog.json")
    if not isinstance(cat, dict):
        return
    for c in cat.get("clips") or []:
        if not isinstance(c, dict) or not isinstance(c.get("id"), str) or not isinstance(c.get("file"), str):
            continue
        rel = f"{DEMO_DIR}/{c['file']}"
        w = h = None
        m = re.fullmatch(r"(\d+)x(\d+)", str(c.get("resolution") or ""))
        if m:
            w, h = int(m.group(1)), int(m.group(2))
        seconds = float(c["duration"]) if isinstance(c.get("duration"), (int, float)) else None
        b.add_file(
            f"iro4-demo/{c['id']}", "app_clip", c.get("title") or None, rel, seconds=seconds, width=w, height=h,
            probe=False,
            tags=["iro-4.0", "demo-library", c.get("category"), c.get("feature"), c.get("theme"), c.get("length")],
            flags=[flag(f) for f in c.get("flags") or []] + (["legacy"] if c.get("legacy") else []),
            origin="own_recording",                # catalog "source": the Iro Content Capture Lab's capture of the released app
            notes="Recorded as approved footage of the released app (catalog.json \"approved\"); the repository states no licence for it.",
            tool_data={"library": cat.get("library"), "library_id": c["id"], "ugc_id": f"lib/{Path(c['file']).name}",
                       "category": c.get("category"), "feature": c.get("feature"), "theme": c.get("theme"),
                       "length": c.get("length"), "fps": c.get("fps"), "app_version": c.get("app_version"),
                       "app_commit": cat.get("app_commit"), "approved": c.get("approved"), "legacy": c.get("legacy"),
                       "uses": c.get("uses") or [], "accounts": c.get("accounts") or [],
                       "catalog_flags": c.get("flags") or [], "text_zone": c.get("text_zone"),
                       "recorded_source": c.get("source"),
                       "thumbnail": f"{DEMO_DIR}/{c['thumbnail']}" if isinstance(c.get("thumbnail"), str) else None})


def _readme_rows(rel: str) -> dict[str, tuple[str, str]]:
    """The "| `file` | headline | what it shows |" rows of a README table, by file name."""
    try:
        text = (ROOT / rel).read_text(encoding="utf-8")
    except OSError:
        return {}
    rows = {}
    for line in text.splitlines():
        m = re.match(r"^\|\s*`([^`]+)`\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*$", line)
        if m:
            rows[m.group(1)] = (m.group(2), m.group(3))
    return rows


def app_store(b: Builder) -> None:
    base = ROOT / "assets" / "iro-4.0"
    rows = _readme_rows("assets/iro-4.0/README.md")
    for folder, kind, label, origin in (("app-store", "brand", "App Store screenshot", "app_store_listing"),
                                        ("raw", "other", "raw app capture", "own_recording")):
        for lang in sorted(p.name for p in (base / folder).iterdir() if p.is_dir()) if (base / folder).is_dir() else []:
            for f in sorted((base / folder / lang).iterdir()):
                if f.suffix.lower() not in IMAGE_EXT:
                    continue
                headline, shows = rows.get(f.name, (None, None))
                b.add_file(f"iro4-{folder}/{lang}/{f.stem}", kind, f"{headline} ({label})" if headline else None,
                           f"assets/iro-4.0/{folder}/{lang}/{f.name}",
                           tags=["iro-4.0", "app-store-screenshot" if folder == "app-store" else "app-screenshot", lang],
                           origin=origin,
                           notes="assets/iro-4.0/README.md: the approved Iro 4.0 App Store set; the repository states no licence for it.",
                           tool_data={"language": lang, "headline": headline, "shows": shows,
                                      "set": "promotional" if folder == "app-store" else "raw"})


# ------------------------------------------------- app screens, old and new ----

def _screen_library(rel: str) -> dict[str, dict]:
    data = read_yaml(rel)
    out = {}
    for e in (data or {}).get("screens") or [] if isinstance(data, dict) else []:
        if isinstance(e, dict) and isinstance(e.get("file"), str):
            out[Path(e["file"]).stem] = e
    return out


def _screens(b: Builder, folder: str, prefix: str, tags: list[str], flags: list[str], notes: str, extra: dict) -> None:
    base = ROOT / folder
    if not base.is_dir():
        return
    lib = _screen_library(f"{folder}/library.yaml")
    for f in sorted(base.iterdir()):
        ext = f.suffix.lower()
        if not f.is_file() or f.name.startswith(".") or ext not in IMAGE_EXT + VIDEO_EXT:
            continue
        e = lib.get(f.stem, {})
        moving = ext in VIDEO_EXT
        b.add_file(f"{prefix}/{f.name}", "app_clip" if moving else "other", e.get("title") or None, f"{folder}/{f.name}",
                   tags=[*tags, "app-screen-recording" if moving else "app-screen", e.get("group")],
                   flags=flags, origin="own_recording" if extra.get("generated_from") else "unknown", notes=notes,
                   tool_data={**extra, "screen": f.stem, "group": e.get("group"), "shows": e.get("shows"),
                              "clip_from": e.get("clip_from") if moving else None,
                              **({"ugc_id": f"app/{f.name}"} if moving and prefix == "app-screens" else {})})


def screens(b: Builder) -> None:
    _screens(b, "assets/screens", "app-screens", ["app-screen-library"],
             ["ugc_editor_lists_as_legacy"],          # ugc.py lists assets/screens/ recordings as legacy
             "assets/screens/library.yaml: generated from the Iro 4.0 footage library by tools/iro_footage/import_footage.py; "
             "the repository states no licence for it. ugc.py and the demo library's README still call this folder legacy.",
             {"generated_from": "Iro 4.0 footage library (assets/screens/library.yaml)"})
    _screens(b, "assets/archive/iro-3.20/screens", "iro-3.20-screens", ["iro-3.20", "archive"], ["legacy"],
             "assets/archive/iro-3.20/README.md: the app screen library VidGen shipped before the Iro 4.0 refresh; "
             "nothing reads this folder. The repository states no licence or origin for it.",
             {"app_version": "3.20"})
    mine = ROOT / "assets" / "screens" / "mine"
    for f in sorted(mine.iterdir()) if mine.is_dir() else []:
        if f.is_file() and not f.name.startswith(".") and f.suffix.lower() in IMAGE_EXT + VIDEO_EXT:
            b.add_file(f"my-screens/{f.name}", "app_clip" if f.suffix.lower() in VIDEO_EXT else "other", None,
                       f"assets/screens/mine/{f.name}", tags=["app-screen", "added-by-hand"],
                       notes="Added on this computer (the UI's App screens, or dropped in by hand); not in git.")


def own_demos(b: Builder) -> None:
    folder = ROOT / "assets" / "demos"
    for f in sorted(folder.iterdir()) if folder.is_dir() else []:
        if f.is_file() and not f.name.startswith(".") and f.suffix.lower() in VIDEO_EXT:
            b.add_file(f"my-demos/{f.name}", "app_clip", None, f"assets/demos/{f.name}", tags=["demo-video", "added-by-hand"],
                       notes="An Iro demo video added on this computer (the UI, or tools/iro_footage/import_footage.py); not in git.",
                       tool_data={"ugc_id": f"mine/{f.name}"})


# ------------------------------------------------------------- handheld pilot ----

def handheld(b: Builder) -> None:
    data = read_json("tools/handheld/plates.json")
    for name, p in sorted(((data or {}).get("plates") or {}).items()) if isinstance(data, dict) else []:
        if not isinstance(p, dict):
            continue
        rel = str(p.get("file") or "")
        here = bool(rel) and (ROOT / rel).is_file()
        local = ROOT / rel if here else None
        seconds, w, h = b.shape(local) if local else (None, None, None)
        licence = str(p.get("license") or "")
        track = f"tools/handheld/tracks/{name}.json"
        b.add(f"handheld-plate/{name}", "handheld_footage", p.get("setting") or None, path=None, storage="external",
              locator=p.get("asset") or p.get("source") or None, mime=mime_of(rel) if rel else None,
              size=local.stat().st_size if local else None, sha256=b.sha256(local) if local else None,
              seconds=seconds, width=w, height=h, tags=["handheld-pilot", "green-screen-plate"],
              origin="stock", url=p.get("source") or None,
              licence="licensed" if licence else "unknown", licence_name=licence.split(" (")[0] or None,
              notes=licence or None,
              tool_data={"plate": name, "fetched_to": rel or None, "fetched": here,
                         "fetch_with": "tools/handheld/fetch_plates.py",
                         "tracking": track if (ROOT / track).is_file() else None,
                         "screens": [s.get("name") for s in p.get("screens") or [] if isinstance(s, dict)]})


# ------------------------------------------------------- creators and voices ----

def creators(b: Builder) -> None:
    try:
        import ugc
        accounts = dict(ugc.PERSONA_ACCOUNT)
    except Exception:
        accounts = {}
    for c in CREATORS:
        persona = c["persona"]
        b.add(f"actor/{c['id']}", "actor", c["title"], path=None, storage="external",
              locator=f"volumereel:persona/{persona}" if persona else None, tags=["creator", "ugc"],
              origin="ai_generated" if persona else "unknown", url="https://volumereel.com/docs" if persona else None,
              licence="licensed" if persona else "unknown", licence_name="VolumeReel licence" if persona else None,
              notes=("volumereel.py: reaction clips of an AI persona from VolumeReel; the key comes with the licence. "
                     "Its terms are not recorded in the repository." if persona
                     else "CLAUDE.md: Official Iro has no persona."),
              tool_data={"creator": c["id"], "volumereel_persona": persona, "account": accounts.get(persona or ""),
                         "voice_asset": f"{SOURCE}:voice/elevenlabs-{c['voice_id']}", "recorded_in": "CLAUDE.md"})
        b.add(f"voice/elevenlabs-{c['voice_id']}", "voice", c["voice_name"], path=None, storage="external",
              locator=f"elevenlabs:voice/{c['voice_id']}", tags=["voice", "ugc"], origin="elevenlabs",
              notes="An ElevenLabs voice id, as CLAUDE.md records it. The repository states no licence for it.",
              tool_data={"provider": "elevenlabs", "voice_id": c["voice_id"], "creator": c["id"], "recorded_in": "CLAUDE.md"})
    cfg = read_yaml("config.yaml")
    default = str((cfg or {}).get("voice_id") or "") if isinstance(cfg, dict) else ""
    if re.fullmatch(r"[A-Za-z0-9]{8,40}", default) and default not in {c["voice_id"] for c in CREATORS}:
        b.add(f"voice/elevenlabs-{default}", "voice", None, path=None, storage="external",
              locator=f"elevenlabs:voice/{default}", tags=["voice", "story", "default"], origin="elevenlabs",
              notes="config.yaml voice_id: the voice a story's speaker gets when none is set for them.",
              tool_data={"provider": "elevenlabs", "voice_id": default, "recorded_in": "config.yaml"})


# ------------------------------------------- templates, formats and starters ----

def templates(b: Builder) -> None:
    folder = ROOT / "assets" / "ugc-templates"
    for f in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        t = read_json(f"assets/ugc-templates/{f.name}")
        if not isinstance(t, dict):
            continue
        pieces = [p for p in t.get("timeline") or [] if isinstance(p, dict)]
        presets = list(dict.fromkeys(ov.get("preset") for p in pieces for ov in p.get("overlays") or []
                                     if isinstance(ov, dict) and ov.get("preset")))
        music = t.get("music") if isinstance(t.get("music"), dict) else {}
        b.add_file(f"ugc-template/{f.stem}", "template", t.get("name") or None, f"assets/ugc-templates/{f.name}",
                   tags=["ugc-template", *presets],
                   notes="A UGC video's settings (ugc.py); the repository states no licence for its own files.",
                   tool_data={"template_id": f.stem, "description": t.get("description") or None,
                              # "hook_demo" or "wall_of_text" (ugc.FORMATS); a wall template also says how
                              # long its own text is, so a form can show what an empty text box keeps
                              "format": t.get("format") if isinstance(t.get("format"), str) else "hook_demo",
                              "wall_characters": len(str((t.get("wall") or {}).get("text") or "")) or None
                              if isinstance(t.get("wall"), dict) else None,
                              "volumereel_persona": t.get("persona") or None, "pieces": len(pieces),
                              "reactions": [p["clip"] for p in pieces if p.get("type") == "reaction" and p.get("clip")],
                              "app_clips": list(dict.fromkeys(p["file"] for p in pieces if p.get("type") == "demo" and p.get("file"))),
                              "text_presets": presets, "music_track": music.get("track") or None,
                              "spoken_lines": sum(1 for p in pieces if p.get("say")),
                              "make_with": f"python tools/ugc_make.py --template {f.stem}"})
    for d in sorted(p for p in (ROOT / "formats").iterdir() if p.is_dir()) if (ROOT / "formats").is_dir() else []:
        rel = f"formats/{d.name}/format.yaml"
        fmt = read_yaml(rel)
        if not isinstance(fmt, dict):
            continue
        res = fmt.get("resolution") if isinstance(fmt.get("resolution"), list) and len(fmt.get("resolution")) == 2 else [None, None]
        b.add_file(f"story-format/{d.name}", "template", fmt.get("title") or None, rel, probe=False,
                   width=res[0] if isinstance(res[0], int) else None, height=res[1] if isinstance(res[1], int) else None,
                   tags=["story-format", fmt.get("aspect")],
                   notes="A video format (formats/<name>/); the repository states no licence for its own files.",
                   tool_data={"format": d.name, "description": " ".join(str(fmt.get("description") or "").split()) or None,
                              "duration_target": fmt.get("duration_target"), "aspect": fmt.get("aspect"),
                              "cast": fmt.get("cast"), "make_with": f"python main.py new \"<premise>\" --format {d.name}"})
        for s in sorted((d / "scripts").glob("*.json")) if (d / "scripts").is_dir() else []:
            script = read_json(f"formats/{d.name}/scripts/{s.name}")
            if not isinstance(script, dict):
                continue
            b.add_file(f"ready-script/{d.name}/{s.stem}", "template", script.get("title") or None,
                       f"formats/{d.name}/scripts/{s.name}", tags=["ready-script", d.name],
                       notes="A ready-made script (ready_scripts.py); the repository states no licence for its own files.",
                       tool_data={"format": d.name, "ready_script": s.stem, "premise": script.get("premise"),
                                  "shots": len(script.get("shots") or []),
                                  "make_with": f"python main.py new --format {d.name} --ready {s.stem}"})
    for rel, what in (("assets/story_starters.json", "choice-story starters"), ("assets/lesson_starters.json", "lesson starters"),
                      ("assets/contrast_scenes.json", "Contrast starter scenes")):
        if (ROOT / rel).is_file():
            data = read_json(rel)
            b.add_file(f"starters/{Path(rel).stem}", "template", what[:1].upper() + what[1:], rel, tags=["starter-set"],
                       notes="A starter set that ships with VidGen; the repository states no licence for its own files.",
                       tool_data={"about": (data or {}).get("about") if isinstance(data, dict) else None})
    folder = ROOT / "assets" / "penguin_videos"
    for f in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        v = read_json(f"assets/penguin_videos/{f.name}")
        if isinstance(v, dict):
            b.add_file(f"penguin-video/{f.stem}", "template", v.get("name") or None, f"assets/penguin_videos/{f.name}",
                       tags=["penguin-video"],
                       notes="An Iro teaches script (penguin.py); the repository states no licence for its own files.",
                       tool_data={"video": f.stem, "voice_id": v.get("voice_id"), "scenes": len(v.get("scenes") or []),
                                  "make_with": f"python main.py penguin render {f.stem}"})


# ------------------------------------------------------------ overlay presets ----

def overlay_presets(b: Builder) -> None:
    try:
        import ugc_text
        for pid, p in ugc_text.PRESETS.items():
            files = ugc_text.FONT_FILES.get(p.get("family"), {})
            b.add(f"text-preset/{pid}", "overlay_preset", p.get("label") or None, path="ugc_text.py", storage="git",
                  locator=f"ugc_text.py#PRESETS[{pid}]", tags=["ugc-text-preset", p.get("family")],
                  notes="A text look drawn by VidGen's own code with a bundled OFL font (ugc_text.py); the code states no licence.",
                  tool_data={"preset": pid, "default": pid == ugc_text.DEFAULT_PRESET,
                             "fonts": sorted(f"assets/fonts/{name}" for name in files.values()),
                             "settings": {k: v for k, v in p.items() if k != "label"}})
    except Exception as e:
        print(f"note: the text presets were left out ({e})", file=sys.stderr)
    try:
        import caption_styles
        for s in caption_styles.STYLES:
            font = (s.get("set") or {}).get("caption_font_file")
            b.add(f"caption-style/{s['id']}", "overlay_preset", s.get("title") or None, path="caption_styles.py",
                  storage="git", locator=f"caption_styles.py#STYLES[{s['id']}]", tags=["story-caption-style"],
                  notes="A word-by-word caption look for story videos (caption_styles.py); the code states no licence.",
                  tool_data={"style": s["id"], "note": s.get("note"), "size": s.get("size"), "fonts": [font] if font else []})
    except Exception as e:
        print(f"note: the caption styles were left out ({e})", file=sys.stderr)


# ---------------------------------------------------------------------- brand ----

def brand(b: Builder) -> None:
    for rel, title in (("assets/iro.png", "Iro"), ("assets/app_icon.png", "Iro app icon")):
        b.add_file(f"brand/{Path(rel).stem}", "brand", title, rel, tags=["iro", "brand-image"],
                   notes="Checked by python main.py doctor (assets/iro.png, assets/app_icon.png); the repository states no licence or origin for it.")
    for folder, prefix, tags, notes in (
            ("assets/mascot-4.0", "mascot-4.0", ["iro", "mascot", "iro-4.0"],
             "The Iro 4.0 penguin's poses (penguin.py draws its videos from them); the repository states no licence or origin for them."),
            ("assets/logos", "logo", ["logo", "ai-tool"],
             "A logo of an AI tool, shown in the penguin videos' props; another company's mark. The repository states no licence for it.")):
        for f in sorted((ROOT / folder).iterdir()) if (ROOT / folder).is_dir() else []:
            if f.is_file() and f.suffix.lower() in IMAGE_EXT:
                b.add_file(f"{prefix}/{f.stem}", "brand", None, f"{folder}/{f.name}", tags=tags, notes=notes)
    fonts = ROOT / "assets" / "fonts"
    licences = {p.stem.split("-", 1)[1].lower(): p.name for p in fonts.glob("OFL-*.txt")} if fonts.is_dir() else {}
    for f in sorted(fonts.iterdir()) if fonts.is_dir() else []:
        if f.suffix.lower() not in (".ttf", ".otf"):
            continue
        family = re.split(r"[-.]", f.name)[0].lower()
        text = licences.get(family)
        b.add_file(f"font/{f.stem}", "other", None, f"assets/fonts/{f.name}", tags=["font"], probe=False,
                   licence="licensed" if text else "unknown", licence_name="SIL Open Font License 1.1" if text else None,
                   notes=f"The licence text is assets/fonts/{text}." if text else "No licence file beside this font.",
                   tool_data={"licence_file": f"assets/fonts/{text}" if text else None})


# ---------------------------------------------------------------------- music ----

LICENCE_OF = {"cleared_with_attribution": "cc_by", "tiktok_native_only": "tiktok_native", "not_cleared": "not_cleared"}


def music(b: Builder) -> None:
    """The library's catalog: metadata and licensing only. The audio is never opened: every
    fact (size, sha256, length) is the catalog's own, and the files do not have to be here."""
    cat = read_json("tools/music_library/catalog.json")
    listed: set[str] = set()
    if isinstance(cat, dict):
        release = cat.get("release") if isinstance(cat.get("release"), dict) else {}
        repo = release.get("repo") or None
        for t in cat.get("tracks") or []:
            if not isinstance(t, dict) or not isinstance(t.get("id"), str):
                continue
            files = [f for f in t.get("files") or [] if isinstance(f, dict) and isinstance(f.get("name"), str)]
            listed.update(f["name"] for f in files)
            seg = t.get("recommended_segment") if isinstance(t.get("recommended_segment"), dict) else {}
            main = next((f for f in files if f["name"] == seg.get("file")), files[0] if files else None)
            lic = t.get("licensing") if isinstance(t.get("licensing"), dict) else {}
            src = t.get("source") if isinstance(t.get("source"), dict) else {}
            got = str(src.get("acquisition_source") or "")
            origin = "tiktok" if got.startswith("TikTok") else "youtube" if got.startswith("YouTube") else "unknown"
            artist = t.get("artist") if isinstance(t.get("artist"), str) and not t["artist"].lower().startswith("unknown") else None
            use = lic.get("commercial_use")
            where = (lambda name: f"{repo}:{name}" if repo else f"local:assets/music/{name}")
            b.add(f"music/{t['id']}", "audio", t.get("title") or None, path=None,
                  storage="private_repo" if repo else "local_only", locator=where(main["name"]) if main else None,
                  mime=mime_of(main["name"]) if main else None,
                  size=main.get("bytes") if main and isinstance(main.get("bytes"), int) else None,
                  sha256=main.get("sha256") if main and re.fullmatch(r"[0-9a-f]{64}", str(main.get("sha256") or "")) else None,
                  seconds=main.get("seconds") if main and isinstance(main.get("seconds"), (int, float)) else None,
                  tags=["music", t.get("category_key"), t.get("bucket"), *(t.get("mood") or [])],
                  flags=(["attribution_required"] if lic.get("attribution_required") else [])
                  + (["not_redistributable"] if lic.get("redistributable") is False else []),
                  origin=origin, url=src.get("original_source_url") or src.get("tiktok_sound_url") or None, creator=artist,
                  licence=LICENCE_OF.get(use, "unknown"), licence_name=lic.get("status") or None,
                  attribution=lic.get("attribution") or None,
                  notes=" ".join(x for x in (lic.get("commercial_usage"), lic.get("platform_restrictions")) if x) or None,
                  tool_data={"track_id": t["id"], "rank": t.get("rank"), "artist": t.get("artist"),
                             "category": t.get("category"), "category_key": t.get("category_key"),
                             "bucket": t.get("bucket"), "mood": t.get("mood") or [],
                             "under_dialogue": t.get("under_dialogue"), "track_seconds": t.get("duration_seconds"),
                             "recommended_formats": t.get("recommended_formats") or None,
                             "best_accounts": t.get("best_accounts") or None,
                             "recommended_segment": {k: seg.get(k) for k in ("file", "start", "seconds", "speed")},
                             "release": release or None, "licensing": lic, "source": src,
                             "ugc_music": t.get("ugc_music"), "run_json_music": t.get("run_json_music"),
                             "files": [{"variant": f.get("variant"), "name": f["name"], "seconds": f.get("seconds"),
                                        "bytes": f.get("bytes"), "sha256": f.get("sha256"), "locator": where(f["name"]),
                                        "synced_to": f.get("local_path")} for f in files]})
    # A track added on this computer that the catalog does not know: listed by name and size only.
    folder = ROOT / "assets" / "music"
    index = read_json("assets/music/index.json")
    titles = index.get("tracks") if isinstance(index, dict) and isinstance(index.get("tracks"), dict) else {}
    for f in sorted(folder.iterdir()) if folder.is_dir() else []:
        if f.is_file() and not f.name.startswith(".") and f.suffix.lower() in AUDIO_EXT + VIDEO_EXT and f.name not in listed:
            meta = titles.get(f.name) if isinstance(titles.get(f.name), dict) else {}
            b.add(f"music-local/{slug(f.name)}", "audio", meta.get("title") or None, path=None, storage="local_only",
                  locator=f"local:assets/music/{f.name}", mime=mime_of(f.name), size=f.stat().st_size, sha256=None,
                  seconds=meta.get("seconds") if isinstance(meta.get("seconds"), (int, float)) else None,
                  tags=["music", "added-by-hand"],
                  notes="A track added on this computer; it is not in the library catalog, so nothing is recorded about its rights.")


# ----------------------------------------------------------------- the manifest ----

COLLECTORS = (demo_library, app_store, screens, own_demos, handheld, creators, templates, overlay_presets, brand, music)


def build(hashing: bool = True, probing: bool = True) -> dict:
    b = Builder(hashing, probing)
    for collect in COLLECTORS:
        try:
            collect(b)
        except Exception as e:                   # one broken catalog does not lose the rest
            print(f"note: {collect.__name__} was left out ({e.__class__.__name__}: {e})", file=sys.stderr)
    assets = sorted(b.assets, key=lambda a: a["asset_id"])
    return {"schema": SCHEMA, "source": SOURCE, "generated_at": _now(), "tool_version": tool_version(), "assets": assets}


def _absolute(value) -> bool:
    return isinstance(value, str) and (value.startswith(("/", "~", "\\")) or re.match(r"^[A-Za-z]:[\\/]", value) is not None
                                       or value.startswith("file:"))


def validate(manifest) -> list[str]:
    """What is wrong with a manifest ([] = it is valid growth-os.assets/v1)."""
    problems: list[str] = []
    if not isinstance(manifest, dict):
        return ["the manifest must be an object"]
    if manifest.get("schema") != SCHEMA:
        problems.append(f"schema must be {SCHEMA}")
    if manifest.get("source") != SOURCE:
        problems.append(f"source must be {SOURCE}")
    if not isinstance(manifest.get("generated_at"), str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", manifest["generated_at"]):
        problems.append("generated_at must be an ISO 8601 UTC time")
    if manifest.get("tool_version") is not None and not isinstance(manifest.get("tool_version"), str):
        problems.append("tool_version must be text or null")
    assets = manifest.get("assets")
    if not isinstance(assets, list):
        return problems + ["assets must be a list"]
    seen: set[str] = set()

    def text_or_null(a, key, where):
        if a.get(key) is not None and not isinstance(a.get(key), str):
            problems.append(f"{where}: {key} must be text or null")

    for i, a in enumerate(assets):
        where = f"asset {i}"
        if not isinstance(a, dict):
            problems.append(f"{where} must be an object")
            continue
        where = str(a.get("asset_id") or where)
        if tuple(a) != ASSET_KEYS:
            problems.append(f"{where}: keys must be exactly {', '.join(ASSET_KEYS)}")
            continue
        if not isinstance(a["asset_id"], str) or not re.fullmatch(rf"{SOURCE}:[A-Za-z0-9][A-Za-z0-9._/-]*", a["asset_id"]):
            problems.append(f"{where}: asset_id must be {SOURCE}:<stable id>")
        elif a["asset_id"] in seen:
            problems.append(f"{where}: asset_id is listed twice")
        seen.add(a["asset_id"])
        if a["kind"] not in KINDS:
            problems.append(f"{where}: kind {a['kind']!r} is not one of {', '.join(KINDS)}")
        if a["storage"] not in STORAGES:
            problems.append(f"{where}: storage {a['storage']!r} is not one of {', '.join(STORAGES)}")
        for key in ("title", "path", "locator", "mime", "sha256"):
            text_or_null(a, key, where)
        if a["path"] is not None and (_absolute(a["path"]) or ".." in Path(str(a["path"])).parts):
            problems.append(f"{where}: path must be relative to the repository")
        if (a["storage"] == "git") != (a["path"] is not None):
            problems.append(f"{where}: path is set for what is in git, and only for that")
        if _absolute(a["locator"]):
            problems.append(f"{where}: locator must not be an absolute path")
        if a["sha256"] is not None and not re.fullmatch(r"[0-9a-f]{64}", str(a["sha256"])):
            problems.append(f"{where}: sha256 must be 64 hex characters or null")
        if a["bytes"] is not None and (isinstance(a["bytes"], bool) or not isinstance(a["bytes"], int) or a["bytes"] < 0):
            problems.append(f"{where}: bytes must be a whole number or null")
        for key in ("width", "height"):
            if a[key] is not None and (isinstance(a[key], bool) or not isinstance(a[key], int) or a[key] <= 0):
                problems.append(f"{where}: {key} must be a whole number or null")
        if a["duration_seconds"] is not None and (isinstance(a["duration_seconds"], bool)
                                                  or not isinstance(a["duration_seconds"], (int, float))):
            problems.append(f"{where}: duration_seconds must be a number or null")
        for key in ("tags", "flags"):
            if not isinstance(a[key], list) or not all(isinstance(x, str) and x for x in a[key]):
                problems.append(f"{where}: {key} must be a list of text")
        src, lic = a["source"], a["licence"]
        if not isinstance(src, dict) or tuple(src) != ("origin", "url", "creator") or not isinstance(src.get("origin"), str) \
                or not src.get("origin"):
            problems.append(f"{where}: source must be {{origin, url, creator}} with an origin")
        elif src["url"] is not None and not re.match(r"^https?://", str(src["url"])):
            problems.append(f"{where}: source.url must be an http(s) address or null")
        if not isinstance(lic, dict) or tuple(lic) != ("status", "name", "attribution", "notes"):
            problems.append(f"{where}: licence must be {{status, name, attribution, notes}}")
        elif lic["status"] not in LICENCES:
            problems.append(f"{where}: licence.status {lic['status']!r} is not one of {', '.join(LICENCES)}")
        if not isinstance(a["tool_data"], dict):
            problems.append(f"{where}: tool_data must be an object")
    return problems


def summary(manifest: dict) -> str:
    assets = manifest["assets"]

    def count(key) -> list[tuple[str, int]]:
        out: dict[str, int] = {}
        for a in assets:
            out[key(a)] = out.get(key(a), 0) + 1
        return sorted(out.items(), key=lambda kv: (-kv[1], kv[0]))
    here = sum(a["bytes"] or 0 for a in assets if a["storage"] in ("git", "local_only"))
    hashed = sum(1 for a in assets if a["sha256"])
    lines = [f"{SCHEMA}  source {SOURCE}  version {manifest['tool_version'] or 'unknown'}  {len(assets)} assets",
             "by kind:"]
    lines += [f"  {k:18} {n:4}" for k, n in count(lambda a: a["kind"])]
    lines.append("by licence status:")
    lines += [f"  {k:18} {n:4}" for k, n in count(lambda a: a["licence"]["status"])]
    lines.append("by storage:")
    lines += [f"  {k:18} {n:4}" for k, n in count(lambda a: a["storage"])]
    lines.append(f"files on this computer: {here / 1e6:.1f} MB referenced, nothing copied; {hashed} assets carry a sha256")
    return "\n".join(lines)


def send(manifest: dict) -> bool:
    """POST the manifest to Growth OS, 200 assets at a time. Never raises; False if any batch failed."""
    from growth_os import client
    if not client.configured():
        print("[growth-os] warning: not sent: set GROWTH_OS_URL and GROWTH_OS_TOKEN first", file=sys.stderr)
        return False
    assets, ok = manifest["assets"], True
    for start in range(0, len(assets), BATCH):
        batch = assets[start:start + BATCH]
        result = client.post_json("/api/v1/assets/import", {"schema": SCHEMA, "source": SOURCE, "assets": batch})
        if not result["ok"]:
            print(f"[growth-os] warning: assets {start + 1}-{start + len(batch)} were not sent: {result['error']}", file=sys.stderr)
            ok = False
    return ok


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="The catalog of VidGen's media for Growth OS (growth-os.assets/v1)")
    ap.add_argument("--out", type=Path, help="write the manifest to this file (default: print a summary, write nothing)")
    ap.add_argument("--no-hash", action="store_true", help="skip the sha256 of the files (faster)")
    ap.add_argument("--no-probe", action="store_true", help="skip reading sizes and lengths from the files themselves")
    ap.add_argument("--send", action="store_true",
                    help="also POST it to Growth OS in batches of 200 (needs GROWTH_OS_URL and GROWTH_OS_TOKEN)")
    a = ap.parse_args(argv)
    manifest = build(hashing=not a.no_hash, probing=not a.no_probe)
    problems = validate(manifest)
    for p in problems[:20]:
        print(f"invalid: {p}", file=sys.stderr)
    print(summary(manifest))
    if a.out is not None:
        try:
            a.out.parent.mkdir(parents=True, exist_ok=True)
            text = json.dumps(manifest, indent=1, ensure_ascii=False) + "\n"
            a.out.write_text(text, encoding="utf-8")
            print(f"wrote {a.out} ({len(text.encode('utf-8')) / 1024:.0f} KB)")
        except OSError as e:
            print(f"error: could not write {a.out}: {e}", file=sys.stderr)
            return 1
    if a.send:
        if send(manifest):
            print(f"sent {len(manifest['assets'])} assets to Growth OS")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
