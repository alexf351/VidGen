"""UGC videos: a real-looking reaction hook, then the app, made without a model.

A UGC video is a timeline of pieces cut together at 1080x1920, in any order and as many as you
like (up to 16):

  - a reaction: a short clip of one AI persona from VolumeReel (volumereel.py), usually first,
    as the hook ("when you realise your coworker does your job in 5 minutes"), and often again
    at the end;
  - a demo clip: a stretch of an Iro demo video, from a start point for a few seconds. The
    approved Iro 4.0 clips (assets/iro-4.0/demo-library/, described in its catalog.json) come
    first, then your own (assets/demos/), then the older app screen recordings
    (assets/screens/, Iro 3.x, marked legacy). Several in a row mix app clips into one demo.

Any piece can also carry a spoken line ("say": the words and an ElevenLabs voice), heard from
the piece's start, and the video can have a music bed ("music": a track of yours from
assets/music/ and how loud it plays). The voice is made once per line and voice and cached in
_ugc/_voices/.

Every piece can be trimmed and carries its own text overlays (ugc_text.py: Snapchat Classic,
TikTok Classic, TikTok Background or VidGen's own styles), each placed, sized and timed on its
own. The editor's preview draws them with the same code as the export. The music is picked from
the VidGen music library (tools/music_library: catalog.json, pick.py, sync.py): any of its tracks,
by hand or chosen for you by mood, category, hook, pace and account (pick_tracks); the licence is
reported, never a limit, and music_rights() flags it before posting. Templates keep a
video's settings to reuse (assets/ugc-templates/, _ugc/_templates/), and make() builds a whole
video from one spec, for scripts and Claude (tools/ugc_make.py).

Nothing is generated: the clips are downloaded once and cached, the text is burned in with
ffmpeg. With no spoken line, no clip sound and no music the video comes out with a silent sound
track, ready for music in the app you post from. Videos live in <output>/_ugc/<id>/ (meta.json, final.mp4, cover.jpg); the persona you
always use is remembered in _ugc/settings.json.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
import time
from pathlib import Path

import ugc_text
from common import AUDIO_RATE, KEYFRAME_ARGS, ROOT, StepError, read_json, runs_dir, write_json

DEMO_DIR = ROOT / "assets" / "demos"
APP_DIR = ROOT / "assets" / "screens"          # Iro 3.x screen recordings: legacy
LIB_DIR = ROOT / "assets" / "iro-4.0" / "demo-library"
LIB_CLIPS = LIB_DIR / "clips"                  # the approved Iro 4.0 clips, one flat folder
LIB_CATALOG = LIB_DIR / "catalog.json"
FONT_FILE = ROOT / "assets" / "fonts" / "Inter-SemiBold.otf"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,80}$")
DEMO_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}\.(mp4|mov|m4v)$")
VIDEO_EXT = (".mp4", ".mov", ".m4v")
W, H, FPS = 1080, 1920, 30
TEXT_MAX = 120               # characters in one line of text
PIECES_MAX = 16              # pieces in one video
PIECE_MAX_SECONDS = 30.0
DEMO_DEFAULT_SECONDS = 4.0
TOTAL_MAX_SECONDS = 90.0
DEMO_UPLOAD_MAX_SECONDS = 120.0
REACTION_Y, DEMO_Y = 0.2, 0.72    # where the text sits, as a share of the height: high over a face,
                                  # low over the app (its own words are at the top)
RENDER_VERSION = 5            # 2: TikTok-native text; 3: the timeline; 4: spoken lines and music; 5: overlays, full mix
SAY_MAX = 300                 # characters in one spoken line
VOICE_ID_RE = re.compile(r"^[A-Za-z0-9]{8,40}$")
MUSIC_DEFAULT_LEVEL = 0.18    # the music under a UGC video (1 = as loud as the file)
MUSIC_WITH_VOICE = 0.45       # the music while a line is spoken, a share of its level (ducking)
MUSIC_FADE_IN = 0.3           # seconds
MUSIC_FADE_OUT = 0.8          # seconds
ACTOR_LEVEL = 0.8             # a clip's own sound, when it is kept
LOUDNESS = -16                # LUFS: the finished mix, as loud as the apps play videos
VOICE_LEVEL = 1.0             # the spoken lines
OVERLAYS_MAX = 6              # text overlays on one piece
# A demo clip "full" fills the frame; "header" keeps it full width and full size, pushed down so
# a band in the app's own background colour sits above it for text (the slice it loses at the
# bottom is where the apps put their caption anyway); "framed" sets it lower and smaller.
LAYOUTS = ("full", "header", "framed")
HEADER = 0.18                 # the header band's height, share of the frame
FRAME_SCALE, FRAME_Y = 0.72, 0.25   # the framed clip's width (share of the frame) and its top (share of the height)
TEMPLATE_DIR = ROOT / "assets" / "ugc-templates"   # templates shipped with VidGen (yours go in _ugc/_templates/)
# A video's format. "hook_demo" (every video made before formats, and the default): a reaction
# hook with short text, then the app. "wall_of_text": a long story in one text block over a
# reaction or lifestyle clip for the whole video, no app footage by default ("wall": the text, a
# ugc_text overlay with the wall_of_text preset; "duration": the video's length).
FORMATS = ("hook_demo", "wall_of_text")
WALL_SECONDS = 9.0            # a Wall of Text video's default length
WALL_SECONDS_RANGE = (3.0, 60.0)
# A background clip shorter than its piece can repeat: "loop" plays it again from the start,
# "pingpong" plays it forwards then backwards (no jump at the seam, good for a person on camera).
LOOPS = ("off", "loop", "pingpong")
SPEED_RANGE = (0.5, 4.0)      # a piece's playback speed: 2 = twice as fast, half as long
SPEEDS = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0)   # the editor's presets; any value in the range works
WALL_RENDER_VERSION = 1


# ------------------------------------------------------------------ store ----

def root() -> Path:
    return runs_dir() / "_ugc"


def video_dir(video_id: str, must_exist: bool = True) -> Path:
    if not isinstance(video_id, str) or not ID_RE.match(video_id):
        raise StepError(f"{video_id!r} is not a UGC video id")
    d = root() / video_id
    if must_exist and not (d / "meta.json").is_file():
        raise StepError(f"no UGC video called {video_id}")
    return d


def settings() -> dict:
    try:
        data = read_json(root() / "settings.json")
    except (OSError, ValueError):
        data = {}
    return {"persona": str(data.get("persona") or "")}


def set_persona(persona: str) -> dict:
    import volumereel
    if persona and not volumereel.PERSONA_RE.match(persona):
        raise StepError(f"{persona!r} is not a persona name")
    root().mkdir(parents=True, exist_ok=True)
    data = {**settings(), "persona": persona}
    write_json(root() / "settings.json", data)
    return data


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40].strip("-")
    return s or "ugc"


def load(video_id: str) -> dict:
    return read_json(video_dir(video_id) / "meta.json")


def new(name: str = "", persona: str = "", fmt: str = "hook_demo") -> dict:
    if fmt not in FORMATS:
        raise StepError(f"the format must be one of {', '.join(FORMATS)}")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    vid = f"{stamp}-{_slug(name or 'ugc video')}"
    d = video_dir(vid, must_exist=False)
    d.mkdir(parents=True, exist_ok=False)
    data = {"id": vid, "name": " ".join((name or "").split())[:80] or "UGC video", "created": stamp,
            "persona": persona or settings()["persona"],
            # a hook reaction then a demo clip to start from; add, move and remove pieces freely
            "timeline": [blank("reaction"), blank("demo")]}
    if fmt == "wall_of_text":
        # one background clip for the whole video, repeating forwards and backwards, and the text
        data.update({"format": fmt, "duration": WALL_SECONDS, "wall": {"text": "", "preset": ugc_text.WALL_PRESET},
                     "timeline": [{**blank("reaction"), "loop": "pingpong"}]})
    write_json(d / "meta.json", data)
    return data


def blank(kind: str) -> dict:
    """A new piece of the timeline: a reaction (a VolumeReel clip) or a demo clip."""
    if kind == "reaction":
        return {"type": "reaction", "clip": "", "start": 0.0, "seconds": None, "overlays": [], "actor_audio": False}
    return {"type": "demo", "file": "", "start": 0.0, "seconds": DEMO_DEFAULT_SECONDS, "overlays": [], "actor_audio": False}


def timeline_of(data: dict) -> list:
    """The video's pieces in order. A video made before the timeline (a hook, one demo and maybe a
    second reaction) is read as the same three pieces."""
    if isinstance(data.get("timeline"), list):
        return data["timeline"]
    out = []
    hook, demo, outro = data.get("hook") or {}, data.get("demo") or {}, data.get("outro")
    out.append({**blank("reaction"), "clip": hook.get("clip") or "", "style": hook.get("style") or DEFAULT_STYLE, "y": REACTION_Y,
                "lines": [{"text": hook["text"], "at": 0}] if hook.get("text") else []})
    out.append({**blank("demo"), **{k: demo[k] for k in ("file", "start", "seconds", "lines", "style", "y") if k in demo}})
    if isinstance(outro, dict):
        out.append({**blank("reaction"), "clip": outro.get("clip") or "", "style": outro.get("style") or DEFAULT_STYLE, "y": REACTION_Y,
                    "lines": [{"text": outro["text"], "at": 0}] if outro.get("text") else []})
    return out


def _clean_clip(value, where: str, problems: list[str]) -> str:
    import volumereel
    if value in (None, ""):
        return ""
    if not isinstance(value, str) or not volumereel.ID_RE.match(value):
        problems.append(f"{where} is not a VolumeReel clip id")
        return ""
    return value


def _num(value, lo: float, hi: float, where: str, problems: list[str], default: float) -> float:
    if value in (None, ""):
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= float(value) <= hi:
        problems.append(f"{where} must be a number from {lo:g} to {hi:g}")
        return default
    return round(float(value), 2)


def clean(data: dict) -> tuple[dict, list[str]]:
    """The video's settings tidied, and what is wrong with them (empty = ready to make)."""
    problems: list[str] = []
    raw = timeline_of(data)
    if not isinstance(raw, list):
        problems.append("the timeline must be a list of pieces")
        raw = []
    if len(raw) > PIECES_MAX:
        problems.append(f"at most {PIECES_MAX} pieces in a video")
    pieces = []
    for k, p in enumerate(raw[:PIECES_MAX]):
        where = f"piece {k + 1}"
        if not isinstance(p, dict) or p.get("type") not in ("reaction", "demo"):
            problems.append(f"{where} must be a reaction or a demo clip")
            continue
        kind = p["type"]
        piece = {"type": kind}
        if kind == "reaction":
            piece["clip"] = _clean_clip(p.get("clip"), f"{where}'s reaction", problems)
        else:
            piece["file"] = str(p.get("file") or "")
            if piece["file"]:
                try:
                    demo_path(piece["file"])
                except StepError as e:
                    problems.append(f"{where}: {e}")
        piece["start"] = _num(p.get("start"), 0, 600, f"{where}'s start", problems, 0.0)
        default = None if kind == "reaction" else DEMO_DEFAULT_SECONDS
        piece["seconds"] = _num(p.get("seconds"), 0.3, PIECE_MAX_SECONDS, f"{where}'s length", problems, default)
        piece["overlays"] = _clean_overlays(p, kind, where, problems)
        layout = p.get("layout") or "full"
        if layout not in LAYOUTS:
            problems.append(f"{where}'s layout must be full or framed")
            layout = "full"
        piece["layout"] = layout
        if layout == "header":
            piece["header"] = _num(p.get("header"), 0.1, 0.3, f"{where}'s header height", problems, HEADER)
        if layout == "framed":
            piece["frame_scale"] = _num(p.get("frame_scale"), 0.5, 0.95, f"{where}'s clip size", problems, FRAME_SCALE)
            piece["frame_y"] = _num(p.get("frame_y"), 0.12, 0.5, f"{where}'s clip top", problems, FRAME_Y)
        piece["actor_audio"] = bool(p.get("actor_audio"))
        loop = p.get("loop") or "off"
        if loop not in LOOPS:
            problems.append(f"{where}'s loop must be one of {', '.join(LOOPS)}")
            loop = "off"
        if loop != "off":                              # kept only when set: older videos stay as they were
            piece["loop"] = loop
        speed = round(_num(p.get("speed"), *SPEED_RANGE, f"{where}'s speed", problems, 1.0), 2)
        if speed != 1.0:                               # kept only when set: 1x videos keep exactly their keys
            piece["speed"] = speed
        say = _clean_say(p.get("say"), where, problems)
        if say:
            piece["say"] = say
        pieces.append(piece)
    out = {"name": " ".join(str(data.get("name") or "").split())[:80] or "UGC video",
           "persona": str(data.get("persona") or ""), "timeline": pieces,
           "music": _clean_music(data.get("music"), problems),
           "mix": _clean_mix(data.get("mix"), problems)}
    fmt = data.get("format") or "hook_demo"
    if fmt not in FORMATS:
        problems.append(f"the format must be one of {', '.join(FORMATS)}")
        fmt = "hook_demo"
    if fmt == "wall_of_text":                          # a Hook + Demo video keeps exactly the keys it had
        out["format"] = fmt
        out["duration"] = _num(data.get("duration"), *WALL_SECONDS_RANGE, "the video's length", problems, WALL_SECONDS)
        wall = data.get("wall") if isinstance(data.get("wall"), dict) else {}
        wall = {**wall, "preset": wall.get("preset") or ugc_text.WALL_PRESET}
        got = ugc_text.clean_overlay(wall, "the wall of text", problems) if str(wall.get("text") or "").strip() else None
        out["wall"] = got or {"text": "", "preset": wall["preset"]}
        out["wall"].pop("start", None)
        out["wall"].pop("end", None)
    return out, problems


def is_wall(data: dict) -> bool:
    return data.get("format") == "wall_of_text"


def _legacy_overlays(p: dict, kind: str) -> list[dict]:
    """A piece made before overlays: its lines, one after another, in its old style and height."""
    lines = [x for x in (p.get("lines") or []) if isinstance(x, dict) and str(x.get("text") or "").strip()]
    preset = ugc_text.LEGACY_STYLES.get(p.get("style") or DEFAULT_STYLE, "vidgen_white")
    y = p.get("y") if isinstance(p.get("y"), (int, float)) else (REACTION_Y if kind == "reaction" else DEMO_Y)
    out = []
    for k, line in enumerate(lines):
        at = line.get("at") if isinstance(line.get("at"), (int, float)) else 0.0
        nxt = lines[k + 1].get("at") if k + 1 < len(lines) else None
        out.append({"text": line["text"], "preset": preset, "y": y, "start": at,
                    "end": nxt if isinstance(nxt, (int, float)) and nxt > at else None})
    return out


def _clean_overlays(p: dict, kind: str, where: str, problems: list[str]) -> list[dict]:
    raw = p.get("overlays")
    if raw is None:
        raw = _legacy_overlays(p, kind)
    if not isinstance(raw, list):
        problems.append(f"{where}'s overlays must be a list")
        return []
    if len(raw) > OVERLAYS_MAX:
        problems.append(f"at most {OVERLAYS_MAX} text overlays on {where}")
    out = []
    for j, ov in enumerate(raw[:OVERLAYS_MAX]):
        got = ugc_text.clean_overlay(ov, f"{where}, text {j + 1}", problems)
        if got:
            out.append(got)
    return out


def _clean_mix(value, problems: list[str]) -> dict:
    """How loud the spoken lines and the clips' own sound play: {"voice", "actor"} (1 = as recorded)."""
    value = value if isinstance(value, dict) else {}
    return {"voice": _num(value.get("voice"), 0.0, 2.0, "the voice level", problems, VOICE_LEVEL),
            "actor": _num(value.get("actor"), 0.0, 2.0, "the clips' own sound level", problems, ACTOR_LEVEL)}


def _clean_say(value, where: str, problems: list[str]) -> dict | None:
    """A spoken line on a piece: {"text", "voice"} (an ElevenLabs voice id), or None."""
    if value in (None, "", {}):
        return None
    if not isinstance(value, dict):
        problems.append(f"{where}'s spoken line must have a text and a voice")
        return None
    text = " ".join(str(value.get("text") or "").split())
    if not text:
        return None
    if len(text) > SAY_MAX:
        problems.append(f"{where}'s spoken line is longer than {SAY_MAX} characters")
        text = text[:SAY_MAX]
    voice = str(value.get("voice") or "").strip()
    if not VOICE_ID_RE.match(voice):
        problems.append(f"{where}'s spoken line needs an ElevenLabs voice id")
    at = _num(value.get("at"), 0.0, PIECE_MAX_SECONDS, f"{where}'s spoken line's time", problems, 0.0)
    return {"text": text, "voice": voice, "at": at}


def _clean_music(value, problems: list[str]) -> dict:
    """The music bed. "track" is a file in assets/music/ (or a library id like vgal-002-monkeys,
    which becomes its recommended file), or "" for no music. A track chosen for you comes from
    the whole library: see pick_tracks()."""
    import music
    out = {"track": "", "level": MUSIC_DEFAULT_LEVEL, "start": 0.0, "loop": True, "fade_in": MUSIC_FADE_IN,
           "fade_out": MUSIC_FADE_OUT, "duck": True, "duck_level": MUSIC_WITH_VOICE}
    if not isinstance(value, dict):
        return out
    track = str(value.get("track") or "")
    if track.startswith("vgal-"):
        t = library_track(track)
        if t is None:
            problems.append(f"there is no library track {track}")
            track = ""
        else:
            track = t["recommended_segment"]["file"]
    if track and music.file_for(track) is None:
        problems.append(f"there is no music track named {track} (run tools/music_library/sync.py --clips)")
        track = ""
    out["track"] = track
    out["level"] = _num(value.get("level"), 0.0, 1.0, "the music level", problems, MUSIC_DEFAULT_LEVEL)
    out["start"] = _num(value.get("start"), 0.0, 600.0, "the music start", problems, 0.0)
    out["fade_in"] = _num(value.get("fade_in"), 0.0, 5.0, "the music fade-in", problems, MUSIC_FADE_IN)
    out["fade_out"] = _num(value.get("fade_out"), 0.0, 5.0, "the music fade-out", problems, MUSIC_FADE_OUT)
    out["duck_level"] = _num(value.get("duck_level"), 0.0, 1.0, "the music level under speech", problems, MUSIC_WITH_VOICE)
    for f in ("loop", "duck"):
        if f in value:
            out[f] = bool(value[f])
    return out


# ------------------------------------------------------------ music library ----
# The track catalog and picker are tools/music_library (catalog.json + pick.py); nothing here
# chooses tracks another way.

def _pick():
    import importlib.util
    spec = importlib.util.spec_from_file_location("vidgen_music_pick", ROOT / "tools" / "music_library" / "pick.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def library_track(track_id: str) -> dict | None:
    for t in _pick().catalog():
        if t["id"] == track_id:
            return t
    return None


def track_info(name: str) -> dict | None:
    """The catalog entry for a file in assets/music/, with its licence; None if not in the catalog."""
    if not name:
        return None
    pick = _pick()
    for t in pick.catalog():
        if any(f["name"] == name for f in t["files"]):
            return {"id": t["id"], "title": t["title"], "artist": t["artist"], "category": t["category_key"],
                    "mood": t["mood"], "under_dialogue": t["under_dialogue"], "licence": pick.licence(t)}
    return None


def music_library(text: str = "", category: str = "", mood: str = "", talking: bool = False,
                  cleared: bool = False) -> list[dict]:
    """The downloaded library tracks for the editor's picker, through pick.search()."""
    pick = _pick()
    hits = pick.search([category] if category else (), [mood] if mood else (), talking, None, text, cleared_only=cleared)
    return [{"id": t["id"], "file": t["recommended_segment"]["file"], "title": t["title"], "artist": t["artist"],
             "category": t["category_key"], "mood": t["mood"], "under_dialogue": t["under_dialogue"],
             "seconds": t["recommended_segment"]["seconds"], "level": (t.get("ugc_music") or {}).get("level", MUSIC_DEFAULT_LEVEL),
             "licence": pick.licence(t)} for t in hits]


# Picking a track for you (make()'s "music": {"pick": ...}) searches the WHOLE library (Alex
# approved it for his videos, Dec 7-8 2026; tools/music_library). Licensing never limits the
# choice: it is scored and reported, and music_rights() flags it before anything is posted.
# TikTok-native sounds rank below embeddable tracks (they are better added in the TikTok app),
# unless "native": true asks for them; "cleared_only": true keeps to the CC BY tracks.
PACE_MOODS = {
    "fast": {"energetic", "hype", "punchy", "upbeat", "aggressive", "sped-up", "epic", "festive"},
    "medium": {"playful", "feel-good", "quirky", "funny", "inspiring", "uplifting", "focused", "clean"},
    "slow": {"calm", "chill", "dreamy", "aesthetic", "emotional", "heartfelt", "nostalgic", "slowed", "piano", "melancholic"},
}
PERSONA_ACCOUNT = {"mina": "mei learns ai", "terrence": "ai with ari", "": "official iro"}
_PICK_SKIP = {"the", "and", "for", "with", "that", "this", "you", "your", "are", "was", "but", "not", "its", "it's",
              "how", "what", "when", "why", "who", "into", "from", "just", "like", "about", "have", "has"}


def _words(text: str) -> list[str]:
    import re
    return [w for w in re.findall(r"[a-z0-9']+", (text or "").lower()) if len(w) > 2 and w not in _PICK_SKIP]


def pick_tracks(category=(), mood=(), talking: bool = False, text: str = "", hook: str = "", pace: str = "",
                persona: str | None = None, seconds: float = 0.0, native: bool = False,
                cleared_only: bool = False, n: int = 5) -> list[dict]:
    """The downloaded library tracks ranked for a video, best first, each with its score, why it
    was chosen and its licence. Category, "talking" and cleared_only filter; everything else
    (mood, the hook's words, pace, the persona's account, length, licence) is scored."""
    pick = _pick()
    hits = pick.search(tuple(category), (), talking, None, "", cleared_only=cleared_only)
    moods = {m.lower() for m in mood}
    pace_moods = PACE_MOODS.get((pace or "").lower(), set())
    words = _words(f"{text} {hook}")
    account = PERSONA_ACCOUNT.get(persona) if persona is not None else None
    out = []
    for t in hits:
        score, why = 0.0, []
        tm = set(t["mood"])
        if moods & tm:
            score += 3 * len(moods & tm); why.append("mood " + ", ".join(sorted(moods & tm)))
        if pace_moods & tm:
            score += 2; why.append(f"{pace} pace")
        blob = " ".join([t["title"], t["artist"], t["recommended_formats"], t["category"], " ".join(tm)]).lower()
        hit = [w for w in words if w in blob]
        if hit:
            score += 1.5 * len(hit); why.append("fits " + ", ".join(dict.fromkeys(hit)))
        if text and text.lower() in f"{t['title']} {t['artist']}".lower():
            score += 8; why.append("named")
        if account and account in t["best_accounts"].lower():
            score += 2; why.append("suits the account")
        if talking:
            score += {"yes": 2, "partly": 1}.get(t["under_dialogue"], 0)
        lic = pick.licence(t)
        if lic["class"] == "platform":
            if native:
                score += 1
            else:
                score -= 4; why.append("TikTok-native, ranked lower")
        seg = float(t["recommended_segment"].get("seconds") or 0)
        if seconds and seg and seg < seconds:
            score -= 1; why.append("loops")
        out.append({"id": t["id"], "file": t["recommended_segment"]["file"], "title": t["title"], "artist": t["artist"],
                    "category": t["category_key"], "mood": t["mood"], "score": round(score, 2), "why": why,
                    "level": (t.get("ugc_music") or {}).get("level", MUSIC_DEFAULT_LEVEL), "licence": lic, "rank": t["rank"]})
    out.sort(key=lambda r: (-r["score"], r["rank"]))
    return out[:max(1, n)]


def pick_track(category=(), mood=(), talking: bool = False, text: str = "", **query) -> dict:
    """The best track for a video as a music block {track, level}, from the whole library
    (pick_tracks). Raises only when nothing matches the filters."""
    hits = pick_tracks(category, mood, talking, text, n=1, **query)
    if not hits:
        raise StepError("no downloaded library track matches; loosen the category or use no music")
    return {"track": hits[0]["file"], "level": hits[0]["level"]}


def music_rights(data: dict, platforms=(), caption: str | None = None, tiktok_draft: bool = True) -> dict:
    """The music's rights, for posting: {track, title, class, label, credit, issues, review}.
    "review" is True when a person should confirm before the video goes out: an uncleared or
    unknown track, a TikTok-native sound embedded in the video, or a credit missing from the
    caption. This never blocks making the video; posting asks for a confirmation (music_ok)."""
    track = (data.get("music") or {}).get("track") or ""
    if not track:
        return {"track": "", "title": "", "class": "none", "label": "No music", "credit": "", "issues": [], "review": False}
    info = track_info(track)
    platforms = {str(p).lower() for p in platforms}
    issues = []
    if info is None:
        issues.append("the music is not in the library catalog, so its rights are unknown")
        return {"track": track, "title": track, "class": "unknown", "label": "Not in the catalog", "credit": "",
                "issues": issues, "review": True}
    lic = info["licence"]
    if lic["class"] == "unverified":
        issues.append(f"{info['title']} is {lic['label'].lower()}: a platform can mute it, block it in some countries"
                      " or, on YouTube, claim its ad revenue")
    elif lic["class"] == "platform":
        issues.append(f"{info['title']} is a TikTok-native sound: rendered into the video it can be muted, and other platforms"
                      " have no licence for it" + ("; for TikTok, post without music and add the sound in the app" if "tiktok" in platforms or not platforms else ""))
    if lic["credit"] and caption is not None and lic["credit"].split(" by ")[0].strip('"').lower() not in (caption or "").lower():
        issues.append(f"the caption needs the credit line: {lic['credit']}")
    return {"track": track, "title": info["title"], "class": lic["class"], "label": lic["label"], "credit": lic["credit"],
            "issues": issues, "review": bool(issues)}


def update(video_id: str, changes: dict) -> dict:
    data = load(video_id)
    merged = {**data, "timeline": timeline_of(data), **{k: v for k, v in changes.items()
                                                          if k in ("name", "persona", "timeline", "music", "mix", "format", "wall", "duration")}}
    if "persona" in changes and changes["persona"] != data.get("persona"):
        # The reactions belong to the old face: pick them again.
        import volumereel
        if changes["persona"] and not volumereel.PERSONA_RE.match(str(changes["persona"])):
            raise StepError(f"{changes['persona']!r} is not a persona name")
        merged["timeline"] = [{**p, "clip": ""} if isinstance(p, dict) and p.get("type") == "reaction" else p
                              for p in merged["timeline"]]
    tidy, problems = clean(merged)
    hard = [p for p in problems if "must" in p or "is not" in p or "keep it" in p or "at most" in p or "there is no" in p]
    if hard:
        raise StepError("; ".join(hard))
    for old in ("hook", "demo", "outro"):
        data.pop(old, None)
    if "music" in changes and (changes.get("music") or {}).get("track") != (data.get("music") or {}).get("track"):
        data.pop("music_pick", None)                   # chosen by hand now
    if not is_wall(tidy):
        for k in ("format", "wall", "duration"):       # switched back to Hook + Demo
            data.pop(k, None)
    data.update(tidy)
    write_json(video_dir(video_id) / "meta.json", data)
    return data


def delete(video_id: str) -> None:
    shutil.rmtree(video_dir(video_id))


def missing(data: dict) -> list[str]:
    """What still has to be picked before the video can be made."""
    out = []
    if is_wall(data) and not (data.get("wall") or {}).get("text"):
        out.append("write the text")
    if not data["timeline"]:
        out.append("add a piece")
    for k, p in enumerate(data["timeline"]):
        if p["type"] == "reaction" and not p["clip"]:
            out.append(f"pick the reaction for piece {k + 1}")
        elif p["type"] == "demo" and not p["file"]:
            out.append(f"pick the demo clip for piece {k + 1}")
    return out


def _key(data: dict) -> str:
    keep = {"timeline": data.get("timeline"), "music": data.get("music"), "mix": data.get("mix"), "v": RENDER_VERSION, "mtimes": []}
    if is_wall(data):
        keep.update({"format": data["format"], "wall": data.get("wall"), "duration": data.get("duration"), "wv": WALL_RENDER_VERSION})
    for p in data.get("timeline") or []:
        if p.get("type") == "demo" and p.get("file"):
            try:
                keep["mtimes"].append(int(demo_path(p["file"]).stat().st_mtime))
            except StepError:
                keep["mtimes"].append(0)
    track = (data.get("music") or {}).get("track")
    if track:
        import music
        f = music.file_for(track)
        keep["mtimes"].append(int(f.stat().st_mtime) if f else 0)
    return hashlib.sha1(json.dumps(keep, sort_keys=True).encode()).hexdigest()[:16]


def state(video_id: str, data: dict | None = None) -> dict:
    data = data or load(video_id)
    tidy, problems = clean(data)
    d = video_dir(video_id)
    try:
        made = read_json(d / "made.json")
    except (OSError, ValueError):
        made = {}
    has = (d / "final.mp4").is_file()
    fresh = has and made.get("key") == _key(tidy)
    wall = wall_info(tidy)
    if wall:
        problems = problems + [f"the text {p}" for p in wall["problems"]]
    return {"id": video_id, "name": tidy["name"], "created": data.get("created", ""), "persona": tidy["persona"],
            "format": tidy.get("format", "hook_demo"), "wall": tidy.get("wall"), "duration": tidy.get("duration"), "wall_info": wall,
            "timeline": tidy["timeline"], "music": tidy["music"], "mix": tidy["mix"], "music_info": track_info(tidy["music"]["track"]),
            "warnings": warnings(tidy), "problems": problems, "missing": missing(tidy), "made": fresh, "stale": has and not fresh,
            "music_rights": music_rights(tidy), "music_pick": data.get("music_pick"), "seconds": made.get("seconds"), "error": data.get("error"), "posts": data.get("posts") or [],
            "post_error": data.get("post_error"), "folder": str(d)}


def all_videos() -> list[dict]:
    if not root().is_dir():
        return []
    out = []
    for d in sorted(root().iterdir(), reverse=True):
        if d.is_dir() and (d / "meta.json").is_file() and ID_RE.match(d.name):
            try:
                out.append(state(d.name))
            except (StepError, OSError, ValueError):
                continue
    return out


# ------------------------------------------------------------------ demos ----

def library() -> list[dict]:
    """The approved Iro 4.0 demo clips, from the library's catalog.json, each with its file on
    disk. A catalog entry whose file is missing is left out."""
    try:
        data = read_json(LIB_CATALOG)
    except (OSError, ValueError):
        return []
    out = []
    for c in data.get("clips") or []:
        if not isinstance(c, dict) or not isinstance(c.get("file"), str):
            continue
        p = LIB_CLIPS / Path(c["file"]).name
        if p.is_file():
            out.append({**c, "path": p})
    return out


def demos() -> list[dict]:
    """Every demo video to pick from: the approved Iro 4.0 library first, then yours
    (assets/demos/), then the Iro 3.x app screen recordings (assets/screens/*.mp4, legacy).
    id is "lib/<file>", "mine/<file>" or "app/<file>"."""
    from media import probe_duration
    out = []
    for c in library():
        out.append({"id": f"lib/{c['path'].name}", "title": c.get("title") or c["path"].stem, "kind": "lib",
                    "seconds": float(c.get("duration") or 0), "path": str(c["path"]), "clip": c.get("id"),
                    "category": c.get("category") or "", "feature": c.get("feature") or "",
                    "theme": c.get("theme") or "", "length": c.get("length") or "",
                    "accounts": c.get("accounts") or [], "uses": c.get("uses") or [],
                    "thumb": Path(c.get("thumbnail") or "").name, "version": c.get("app_version") or "",
                    "text_zone": c.get("text_zone"), "flags": c.get("flags") or []})
    for kind, folder in (("mine", DEMO_DIR), ("app", APP_DIR)):
        if not folder.is_dir():
            continue
        for p in sorted(folder.iterdir()):
            if p.is_file() and p.suffix.lower() in VIDEO_EXT and not p.name.startswith("."):
                try:
                    seconds = round(probe_duration(p), 2)
                except StepError:
                    continue
                out.append({"id": f"{kind}/{p.name}", "title": p.stem.replace("_", " ").replace("-", " ").strip().capitalize(),
                            "kind": kind, "seconds": seconds, "path": str(p), "legacy": kind == "app"})
    return out


def demo_path(demo_id: str) -> Path:
    kind, _, name = str(demo_id or "").partition("/")
    folder = {"mine": DEMO_DIR, "app": APP_DIR, "lib": LIB_CLIPS}.get(kind)
    if folder is None or not name or "/" in name or "\\" in name or name.startswith(".") or Path(name).suffix.lower() not in VIDEO_EXT:
        raise StepError(f"{demo_id!r} is not a demo video")
    p = folder / name
    if not p.is_file():
        raise StepError(f"the demo video {demo_id} is not there any more")
    return p


def save_demo(filename: str, data: bytes) -> dict:
    """Keep an uploaded demo video in assets/demos/, as a plain H.264 mp4 (at most two minutes)."""
    from media import has_video_stream, probe_duration, require_ffmpeg, run_ffmpeg
    require_ffmpeg()
    stem = re.sub(r"[^A-Za-z0-9 ._-]+", "", Path(str(filename or "demo")).stem).strip(" ._-")[:60] or "demo"
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    dest = DEMO_DIR / f"{stem}.mp4"
    k = 2
    while dest.exists():
        dest = DEMO_DIR / f"{stem}-{k}.mp4"
        k += 1
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "upload"
        src.write_bytes(data)
        try:
            ok = has_video_stream(src)
        except StepError:
            ok = False
        if not ok:
            raise StepError("that file is not a video VidGen can read (use an MP4 or MOV)")
        part = Path(tmp) / "demo.mp4"
        run_ffmpeg(["-i", str(src), "-t", f"{DEMO_UPLOAD_MAX_SECONDS:g}", "-map", "0:v:0", "-map", "0:a:0?",
                    "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "18", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(part)], "your demo video")
        shutil.move(str(part), dest)
    return {"id": f"mine/{dest.name}", "seconds": round(probe_duration(dest), 2)}


def delete_demo(demo_id: str) -> None:
    if not str(demo_id).startswith("mine/"):
        raise StepError("only your own demo videos can be deleted here")
    demo_path(demo_id).unlink()


# -------------------------------------------------------------- Growth OS ----

def _growth_os(fn: str, *args) -> None:
    """Growth OS creative metadata (growth_os/creative_meta.py; GROWTH_OS_META=0 switches it
    off). It only adds a small JSON file beside the video and can never stop one being made:
    whatever goes wrong in it is one warning line."""
    try:
        from growth_os import creative_meta
        getattr(creative_meta, fn)(*args)
    except Exception as e:
        import sys
        print(f"[growth-os] warning: {fn} was skipped: {e}", file=sys.stderr)


# ----------------------------------------------------------------- render ----
# Text is drawn by ugc_text.render, the same function the editor's preview uses, and burned in
# where it says. It pops in and out with no fade, the way the apps show their own text.

DEFAULT_STYLE = "white"          # the old per-piece style, read when a piece has no overlays yet


def text_zone(demo_id: str, piece: dict | None = None) -> dict | None:
    """Where text can sit on a demo piece without covering the app's buttons, questions or
    rewards, as shares of the height {"y0", "y1"}: above the clip in the framed layout, or a
    library clip's empty band (catalog.json "text_zone"). None when the clip has no such band."""
    if piece and piece.get("layout") == "framed":
        return {"y0": ugc_text.safe_area()["top"], "y1": round(piece.get("frame_y", FRAME_Y) - 0.01, 3), "framed": True}
    if piece and piece.get("layout") == "header":
        return {"y0": ugc_text.safe_area()["top"], "y1": round(piece.get("header", HEADER), 3), "header": True}
    if not demo_id.startswith("lib/"):
        return None
    name = demo_id.split("/", 1)[1]
    for c in library():
        if c["path"].name == name:
            z = c.get("text_zone")
            return z if isinstance(z, dict) and "y0" in z and "y1" in z else None
    return None


def clear_band_known(demo_id: str) -> bool:
    """A library clip measured for an empty band (whether or not it has one)."""
    if not demo_id.startswith("lib/"):
        return False
    name = demo_id.split("/", 1)[1]
    return any(c["path"].name == name and "text_zone" in c for c in library())


def _fit(path: Path, piece: dict | None = None) -> str:
    """The filter that makes a video fill 1080x1920: a tall one is scaled to cover; anything
    else sits whole in the middle over a blurred, darkened copy of itself. In the framed layout
    the clip is set smaller and lower over a blurred copy, leaving room for text above it."""
    if piece and piece.get("layout") == "header":
        top = int(round(H * piece.get("header", HEADER)))
        # the band is the clip's own top edge stretched up and softened, so it meets the clip
        # without a seam on flat and gradient backgrounds alike
        return (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},split[ha][hb];"
                f"[ha]crop={W}:{H - top}:0:0[hm];[hb]crop={W}:6:0:0,scale={W}:{top},boxblur=12:1[hh];[hh][hm]vstack")
    if piece and piece.get("layout") == "framed":
        fw = int(W * piece.get("frame_scale", FRAME_SCALE)) // 2 * 2
        y = int(round(H * piece.get("frame_y", FRAME_Y)))
        return (f"split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,"
                f"eq=brightness=-0.12[bg];[b]scale={fw}:-2[fg];[bg][fg]overlay=(W-w)/2:{y}")
    from media import _probe
    try:
        w, h = (int(x) for x in _probe(path, "stream=width,height", stream="v:0").splitlines()[0].split(",")[:2])
    except (ValueError, IndexError, StepError):
        w, h = W, H
    if h and 0.5 <= w / h <= 0.6:
        return f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    return (f"split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,"
            f"eq=brightness=-0.12[bg];[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")


_TOP_COLORS: dict = {}


def top_color(path: Path) -> str:
    """The clip's background colour at its top edge (RRGGBB), for the header band."""
    key = (str(path), path.stat().st_mtime if path.exists() else 0)
    if key not in _TOP_COLORS:
        import subprocess
        out = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", "0.5", "-i", str(path), "-frames:v", "1",
                              "-vf", "crop=iw:ih*0.015:0:0,scale=1:1,format=rgb24", "-f", "rawvideo", "-"],
                             capture_output=True)
        b = out.stdout[:3]
        _TOP_COLORS[key] = b.hex().upper() if len(b) == 3 else "000000"
    return _TOP_COLORS[key]


def loop_source(path: Path, mode: str) -> Path:
    """The file a repeating piece plays from: the clip itself ("loop"), or the clip forwards then
    backwards ("pingpong"), made once with ffmpeg and kept in _ugc/_loops/. The turn frames are
    not doubled, so it repeats without a stutter. Silent: a clip's own sound does not reverse well."""
    if mode != "pingpong":
        return path
    from media import run_ffmpeg
    folder = root() / "_loops"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = int(path.stat().st_mtime)
    out = folder / f"{hashlib.sha1(f'{path}|{stamp}'.encode()).hexdigest()[:12]}-pingpong.mp4"
    if not out.is_file():
        part = out.with_name(out.stem + ".part.mp4")
        # the backwards half drops its first frame (the forward half's last) and its last (the
        # forward half's first, which the next repeat begins with)
        run_ffmpeg(["-i", str(path), "-filter_complex",
                    "[0:v]split[a][b];[b]reverse,trim=start_frame=1,setpts=PTS-STARTPTS[r0];"
                    "[r0]reverse,trim=start_frame=1,reverse,setpts=PTS-STARTPTS[r];[a][r]concat=n=2:v=1:a=0,format=yuv420p[v]",
                    "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-movflags", "+faststart",
                    str(part)], "repeating background")
        part.replace(out)
    return out


def plan(data: dict) -> tuple[list[dict], float]:
    """The pieces in order, each {kind, path, start, seconds, at, overlays, say, actor_audio,
    speed, src}, and the total length. A reaction plays whole unless it is trimmed; a piece never
    runs past its clip, unless it repeats ("loop"). A Wall of Text video lasts its "duration":
    pieces without a length share what is left, and the last one is trimmed, or stretched when it
    repeats, to end there.

    Speed is applied after the trim: a piece's own "seconds" is the stretch of the clip it uses
    (src); it plays for src / speed ("seconds" here, the time it takes in the video). Text, spoken
    lines and the clip's own sound follow the played time; the music is never sped up."""
    import volumereel
    from media import probe_duration
    parts = []
    for p in data["timeline"]:
        clip_path = volumereel.clip(p["clip"]) if p["type"] == "reaction" else demo_path(p["file"])
        length = probe_duration(clip_path)
        loop = p.get("loop") or "off"
        path = loop_source(clip_path, loop) if loop != "off" else clip_path
        cycle = probe_duration(path) if loop != "off" else length
        start = min(float(p["start"]), max(0.0, length - 0.3))
        speed = float(p.get("speed") or 1.0)
        if loop != "off":
            want = float(p["seconds"]) if p["seconds"] else None       # filled below
            seconds = None if want is None else want / speed
        else:
            want = float(p["seconds"]) if p["seconds"] else length - start
            seconds = max(0.3, min(want, length - start)) / speed
        parts.append({"kind": p["type"], "path": path, "clip_path": clip_path, "start": round(start, 3),
                      "seconds": None if seconds is None else round(seconds, 3), "file": p.get("file", ""),
                      "loop": loop, "cycle": round(cycle, 3), "speed": speed,
                      "overlays": p["overlays"], "say": p.get("say"), "actor_audio": p.get("actor_audio", False),
                      "layout": p.get("layout", "full"), "frame_scale": p.get("frame_scale", FRAME_SCALE),
                      "header": p.get("header", HEADER),
                      "frame_y": p.get("frame_y", FRAME_Y)})
    if is_wall(data):
        target = float(data.get("duration") or WALL_SECONDS)
        open_ = [q for q in parts if q["seconds"] is None]
        known = sum(q["seconds"] for q in parts if q["seconds"] is not None)
        for q in open_:
            q["seconds"] = round(max(0.3, (target - known) / len(open_)), 3)
        # end exactly at the target: trim from the end, or let a repeating last piece run longer
        t, keep = 0.0, []
        for q in parts:
            if t >= target - 0.05:
                break
            q["seconds"] = round(min(q["seconds"], target - t), 3)
            keep.append(q)
            t += q["seconds"]
        parts = keep
        if parts and t < target - 0.01 and parts[-1]["loop"] != "off":
            parts[-1]["seconds"] = round(parts[-1]["seconds"] + target - t, 3)
    else:
        for q in parts:
            if q["seconds"] is None:                     # a repeating piece with no length: one pass
                q["seconds"] = round(max(0.3, q["cycle"] - q["start"]) / q["speed"], 3)
    t = 0.0
    for p in parts:
        # the stretch of the clip it plays: at 1x exactly its length in the video
        p["src"] = p["seconds"] if p["speed"] == 1.0 else round(p["seconds"] * p["speed"], 3)
        p["at"] = round(t, 3)
        t += p["seconds"]
    if t > TOTAL_MAX_SECONDS:
        raise StepError(f"the video would be {t:.0f} seconds; keep it under {TOTAL_MAX_SECONDS:.0f}")
    return parts, round(t, 3)


def texts(parts: list[dict], data: dict | None = None) -> list[dict]:
    """Every overlay on the video: {start, end (seconds into the video), overlay}. A Wall of Text
    is on screen from the first frame to the last, over every piece."""
    out = []
    for p in parts:
        for ov in p["overlays"]:
            start = min(float(ov.get("start") or 0.0), p["seconds"])
            end = min(float(ov["end"]) if ov.get("end") is not None else p["seconds"], p["seconds"])
            if end - start > 0.02:
                out.append({"start": p["at"] + start, "end": p["at"] + end, "overlay": ov})
    if data is not None and is_wall(data) and (data.get("wall") or {}).get("text") and parts:
        total = parts[-1]["at"] + parts[-1]["seconds"]
        out.append({"start": 0.0, "end": total, "overlay": data["wall"]})
    return out


def wall_info(data: dict) -> dict | None:
    """The Wall of Text's report (ugc_text.wall_report): the size it is drawn at, its lines,
    characters, words, reading time, and what is wrong with it. None for a Hook + Demo video."""
    if not is_wall(data):
        return None
    ov = data.get("wall") or {}
    if not ov.get("text"):
        return {"size": None, "auto_size": True, "lines": 0, "chars": 0, "words": 0, "reading_seconds": 0.0,
                "seconds": data.get("duration"), "fits": True, "problems": [], "warnings": [], "box": None}
    return ugc_text.wall_report(ov, data.get("duration"))


def _draw_texts(items: list[dict], build: Path, prefix: str) -> list[tuple]:
    for old in build.glob(f"{prefix}_*.png"):
        old.unlink()
    places = []
    for k, it in enumerate(items):
        r = ugc_text.render(it["overlay"])
        r["image"].save(build / f"{prefix}_{k}.png")
        places.append((it["start"], it["end"], r["left"], r["top"]))
    return places


def produce(video_id: str, log=print) -> dict:
    """Make final.mp4 (and cover.jpg) for one UGC video. Downloads the reaction clips it uses
    the first time and speaks each spoken line once (ElevenLabs, cached); nothing else is made
    with a model."""
    from media import probe_duration, require_ffmpeg, run_ffmpeg
    require_ffmpeg()
    started = time.time()
    d = video_dir(video_id)
    raw = load(video_id)
    data, problems = clean(raw)
    todo = missing(data)
    wall = wall_info(data)
    if wall:
        problems = problems + [f"the text {p}" for p in wall["problems"]]
    if problems or todo:
        raise StepError("this video is not ready: " + "; ".join(problems + todo))
    log("[ugc] getting the reaction clips...")
    parts, total = plan(data)
    build = d / "build"
    build.mkdir(exist_ok=True)
    places = _draw_texts(texts(parts, data), build, "text")
    args, chains = [], []
    for k, p in enumerate(parts):
        if p.get("loop", "off") != "off":
            args += ["-stream_loop", "-1"]
        if p["start"] > 0:
            args += ["-ss", f"{p['start']:.3f}"]
        args += ["-t", f"{p['src']:.3f}", "-i", str(p["path"])]
        fast = f"setpts=(PTS-STARTPTS)/{p['speed']:g}," if p["speed"] != 1.0 else ""
        chains.append(f"[{k}:v]{fast}{_fit(p['path'], p)},fps={FPS},setsar=1,format=yuv420p,"
                      f"tpad=stop_mode=clone:stop_duration=1,trim=0:{p['seconds']:.3f},setpts=PTS-STARTPTS[v{k}]")
    n = len(parts)
    for k in range(len(places)):
        args += ["-i", f"text_{k}.png"]
    graph = ";".join(chains) + ";" + "".join(f"[v{k}]" for k in range(n)) + f"concat=n={n}:v=1:a=0[c0]"
    for k, (start, end, x, y) in enumerate(places):
        graph += (f";[c{k}][{n + k}:v]overlay=x={x}:y={y}:enable='between(t,{start:.3f},{end - 0.001:.3f})'"
                  f"[c{k + 1}]")
    graph += f";[c{len(places)}]format=yuv420p[v]"
    sound = _sound_graph(args, parts, n + len(places), data, total, log)
    if sound:
        gain = _loudness_gain(args, sound, build)
        # one fixed gain to the loudness the apps play at, and a limiter for the peaks: the balance
        # and the dips under speech stay as they are (a dynamic normaliser would undo the dips)
        graph += f";{sound};[mix]volume={gain:.2f}dB,alimiter=limit=0.89:level=false[a]"
        audio_map = "[a]"
    else:
        args += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", f"anullsrc=r={AUDIO_RATE}:cl=stereo"]
        audio_map = f"{n + len(places)}:a"
    log(f"[ugc] cutting {n} pieces, {total:.1f} s...")
    part = build / "final.part.mp4"
    run_ffmpeg([*args, "-filter_complex", graph, "-map", "[v]", "-map", audio_map, "-t", f"{total:.3f}",
                "-r", str(FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", *KEYFRAME_ARGS,
                "-c:a", "aac", "-b:a", "160k", "-ar", AUDIO_RATE, "-movflags", "+faststart", part.name], "UGC video", cwd=build)
    part.replace(d / "final.mp4")
    run_ffmpeg(["-ss", f"{min(0.6, total / 2):.2f}", "-i", "final.mp4", "-frames:v", "1", "-update", "1",
                "-q:v", "3", "cover.jpg"], "cover", cwd=d)
    seconds = round(probe_duration(d / "final.mp4"), 2)
    write_json(d / "made.json", {"key": _key(data), "seconds": seconds, "at": time.strftime("%Y-%m-%d %H:%M:%S")})
    if raw.get("error"):
        raw.pop("error")
        write_json(d / "meta.json", raw)
    log(f"[ugc] done: {seconds:.1f} s -> {d / 'final.mp4'}")
    st = state(video_id)
    _growth_os("ugc_finished", video_id, st, started)
    return st


def frame(video_id: str, at: float, piece: int | None = None) -> Path:
    """One frame of the video at a time, made exactly as the export makes it (the same clip
    fitting and the same text pictures at the same places), for checking the preview. Needs no
    spoken lines or music. `at` is seconds into the video, or into piece `piece` (0-based) when
    given. Returns a JPEG in the video's build folder."""
    from media import require_ffmpeg, run_ffmpeg
    require_ffmpeg()
    d = video_dir(video_id)
    data, _ = clean(load(video_id))
    if missing(data):
        raise StepError("pick every clip first: " + "; ".join(missing(data)))
    parts, total = plan(data)
    if piece is not None:
        if not 0 <= piece < len(parts):
            raise StepError(f"there is no piece {piece + 1}")
        at = parts[piece]["at"] + max(0.0, min(float(at), parts[piece]["seconds"] - 0.04))
    at = max(0.0, min(float(at), total - 0.04))
    p = next((x for x in parts if x["at"] <= at < x["at"] + x["seconds"]), parts[-1])
    build = d / "build"
    build.mkdir(exist_ok=True)
    live = [it for it in texts(parts, data) if it["start"] <= at < it["end"]]
    places = _draw_texts(live, build, "still")
    into = p["start"] + (at - p["at"]) * p.get("speed", 1.0)
    if p.get("loop", "off") != "off" and p.get("cycle"):
        into = into % max(0.05, p["cycle"] - 0.04)
    args = ["-ss", f"{into:.3f}", "-i", str(p["path"])]
    for k in range(len(places)):
        args += ["-i", f"still_{k}.png"]
    graph = f"[0:v]{_fit(p['path'], p)},setsar=1,format=yuva420p[c0]"
    for k, (_, _, x, y) in enumerate(places):
        graph += f";[c{k}][{k + 1}:v]overlay=x={x}:y={y}[c{k + 1}]"
    graph += f";[c{len(places)}]format=yuvj420p[v]"
    out = build / "frame.jpg"
    run_ffmpeg([*args, "-filter_complex", graph, "-map", "[v]", "-frames:v", "1", "-update", "1", "-q:v", "2",
                out.name], "preview frame", cwd=build)
    return out


def warnings(data: dict) -> list[str]:
    """Things worth a look that do not stop the video being made: text where an app's buttons,
    the app's own UI or a face would be, and music that is not cleared for commercial use."""
    out = []
    for k, p in enumerate(data["timeline"]):
        zone = text_zone(p.get("file") or "", p) if p["type"] == "demo" else None
        for j, ov in enumerate(p["overlays"]):
            box = ugc_text.render(ov)["box"]
            found = ugc_text.where_problems(box, p["type"], zone)
            out += [f"piece {k + 1}, text {j + 1} {w}" for w in found]
    wall = wall_info(data)
    if wall:
        out += [f"the text {w}" for w in wall["warnings"]]
    info = track_info(data["music"]["track"])
    if data["music"]["track"]:
        if info is None:
            out.append("the music is not in the library catalog: its licence is unknown, so keep it to your own accounts")
        elif info["licence"]["class"] != "cleared":
            out.append(f"the music ({info['title']}) is {info['licence']['label'].lower()}: fine to make; it is confirmed before posting")
        elif info["licence"]["credit"]:
            out.append(f"credit the music in the caption: {info['licence']['credit']}")
    return out


def _voice(say: dict, log=print) -> Path:
    """The spoken line as an mp3, made once per text and voice (ElevenLabs) and cached."""
    import base64
    from common import load_config
    from steps.voice import tts_with_timestamps
    key = hashlib.sha1(f"{say['voice']}|{say['text']}".encode()).hexdigest()[:16]
    cache = root() / "_voices"
    out = cache / f"{key}.mp3"
    if out.is_file() and out.stat().st_size > 1000:
        return out
    cache.mkdir(parents=True, exist_ok=True)
    log(f"[ugc] speaking: {say['text'][:60]}")
    data = tts_with_timestamps(say["text"], say["voice"], load_config(), "UGC spoken line")
    tmp = out.with_suffix(".part")
    tmp.write_bytes(base64.b64decode(data["audio_base64"]))
    tmp.replace(out)
    return out


def _loudness_gain(args: list, sound: str, build: Path) -> float:
    """The gain (dB) that brings the mix to LOUDNESS: the sound is mixed once on its own and measured."""
    import re
    import subprocess
    out = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *args, "-filter_complex", sound + ";[mix]ebur128=framelog=quiet[o]",
                          "-map", "[o]", "-f", "null", "-"], cwd=build, capture_output=True, text=True)
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", out.stderr)
    if out.returncode != 0 or not found:
        raise StepError("could not measure the sound: " + out.stderr.strip()[-300:])
    return max(-20.0, min(20.0, LOUDNESS - float(found[-1])))


def _has_audio(path: Path) -> bool:
    from media import _probe
    try:
        return bool(_probe(path, "stream=index", stream="a").strip())
    except StepError:
        return False


def _duck_expr(windows: list[tuple[float, float]], depth: float) -> str:
    """A volume factor that eases down to `depth` over each spoken window (0.2 s in, 0.35 s out)."""
    if not windows:
        return "1"
    ramps = [f"clip(min((t-{a - 0.2:.3f})/0.2,({b + 0.35:.3f}-t)/0.35),0,1)" for a, b in windows]
    w = ramps[0]
    for r in ramps[1:]:
        w = f"max({w},{r})"
    return f"(1-{1 - depth:.3f}*{w})"


def _tempo(speed: float) -> str:
    """The clip's own sound at the piece's speed, pitch kept (atempo, chained: each step 0.5-2)."""
    if speed == 1.0:
        return ""
    steps, left = [], speed
    while left > 2.0:
        steps.append(2.0)
        left /= 2.0
    while left < 0.5:
        steps.append(0.5)
        left /= 0.5
    steps.append(left)
    return "asetpts=PTS-STARTPTS," + "".join(f"atempo={x:.6g}," for x in steps)


def _sound_graph(args: list, parts: list[dict], first: int, data: dict, total: float, log=print) -> str:
    """Adds the sound to the ffmpeg inputs and returns the filters that mix it into [a] (or ""
    for a silent video): each clip's own sound where kept, each spoken line from its time, and the
    music from its start, looped or not, faded in and out and ducked under every voice."""
    import music
    from media import probe_duration
    mix, bed = data["mix"], data["music"]
    chains, labels, windows = [], [], []
    k = first
    for i, p in enumerate(parts):
        if p["actor_audio"] and _has_audio(p["path"]):
            ms = int(round(p["at"] * 1000))
            chains.append(f"[{i}:a]aresample={AUDIO_RATE},aformat=channel_layouts=stereo,{_tempo(p['speed'])}atrim=0:{p['seconds']:.3f},"
                          f"asetpts=N/SR/TB,volume={mix['actor']:.3f},adelay={ms}:all=1[x{i}]")
            labels.append(f"[x{i}]")
            windows.append((p["at"], p["at"] + p["seconds"]))
    for p in parts:
        if not p.get("say"):
            continue
        path = _voice(p["say"], log)
        at = p["at"] + min(float(p["say"].get("at") or 0.0), p["seconds"])
        args += ["-i", str(path)]
        windows.append((at, at + probe_duration(path)))
        chains.append(f"[{k}:a]aresample={AUDIO_RATE},aformat=channel_layouts=stereo,volume={mix['voice']:.3f},"
                      f"adelay={int(round(at * 1000))}:all=1[s{k}]")
        labels.append(f"[s{k}]")
        k += 1
    track = music.file_for(bed["track"]) if bed["track"] else None
    if track is not None:
        if bed["loop"]:
            args += ["-stream_loop", "-1"]
        if bed["start"] > 0:
            args += ["-ss", f"{bed['start']:.3f}"]
        args += ["-i", str(track)]
        duck = _duck_expr(windows, bed["duck_level"]) if bed["duck"] else "1"
        fade_out = min(bed["fade_out"], total / 3)
        chain = (f"[{k}:a]aresample={AUDIO_RATE},aformat=channel_layouts=stereo,atrim=0:{total:.3f},asetpts=N/SR/TB,"
                 f"volume='{bed['level']:.4f}*{duck}':eval=frame")
        if bed["fade_in"] > 0:
            chain += f",afade=t=in:st=0:d={min(bed['fade_in'], total / 3):.3f}"
        if fade_out > 0:
            chain += f",afade=t=out:st={max(0.0, total - fade_out):.3f}:d={fade_out:.3f}"
        chains.append(chain + "[m]")
        labels.append("[m]")
    if not labels:
        return ""
    joined = (f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:dropout_transition=0" if len(labels) > 1
              else f"{labels[0]}anull")
    chains.append(f"{joined},apad,atrim=0:{total:.3f}[mix]")
    return ";".join(chains)


# -------------------------------------------------------------- templates ----
# A template is a video's settings without its id: the timeline (clips, trims, text, spoken
# lines), the music and the mix. Shipped ones are in assets/ugc-templates/, yours in
# _ugc/_templates/. Start a video from one, or lay just its sound or its text onto a video.

TEMPLATE_PARTS = ("all", "sound", "text")


def _template_dirs() -> list[Path]:
    return [root() / "_templates", TEMPLATE_DIR]


def templates() -> list[dict]:
    out, seen = [], set()
    for folder in _template_dirs():
        if not folder.is_dir():
            continue
        for f in sorted(folder.glob("*.json")):
            if f.stem in seen:
                continue
            try:
                t = read_json(f)
            except (OSError, ValueError):
                continue
            seen.add(f.stem)
            out.append({"id": f.stem, "name": t.get("name") or f.stem, "description": t.get("description") or "",
                        "shipped": folder == TEMPLATE_DIR, "pieces": len(t.get("timeline") or [])})
    return out


def template(template_id: str) -> dict:
    if not ID_RE.match(template_id or ""):
        raise StepError(f"{template_id!r} is not a template name")
    for folder in _template_dirs():
        f = folder / f"{template_id}.json"
        if f.is_file():
            return read_json(f)
    raise StepError(f"no template named {template_id}")


def save_template(video_id: str, name: str, description: str = "") -> dict:
    data, _ = clean(load(video_id))
    tid = _slug(name)
    if not ID_RE.match(tid):
        raise StepError("give the template a name of at least 3 letters")
    folder = root() / "_templates"
    folder.mkdir(parents=True, exist_ok=True)
    body = {"name": " ".join(name.split())[:80], "description": " ".join(description.split())[:300],
            "persona": data["persona"], "timeline": data["timeline"], "music": data["music"], "mix": data["mix"]}
    if is_wall(data):
        body.update({k: data[k] for k in ("format", "wall", "duration")})
    write_json(folder / f"{tid}.json", body)
    return {"id": tid, **body}


def apply_template(video_id: str, template_id: str, part: str = "all") -> dict:
    """Lays a template onto a video: "all" (everything), "sound" (music and mix) or "text" (the
    template's text, piece by piece, onto the video's pieces in order)."""
    if part not in TEMPLATE_PARTS:
        raise StepError(f"part must be one of {', '.join(TEMPLATE_PARTS)}")
    t = template(template_id)
    data = load(video_id)
    if part == "all":
        changes = {k: t[k] for k in ("timeline", "music", "mix", "format", "wall", "duration") if k in t}
        if t.get("persona"):
            changes["persona"] = t["persona"]
    elif part == "sound":
        changes = {k: t[k] for k in ("music", "mix") if k in t}
    else:
        mine = timeline_of(data)
        theirs = t.get("timeline") or []
        changes = {"timeline": [{**p, "overlays": theirs[i].get("overlays", [])} if i < len(theirs) else p
                                for i, p in enumerate(mine)]}
        if t.get("wall"):
            changes["wall"] = t["wall"]
    if isinstance(changes.get("timeline"), list):
        changes["timeline"] = _auto_place(changes["timeline"])
    if "persona" in changes and changes["persona"] == data.get("persona"):
        changes.pop("persona")
    if "persona" in changes:
        # change the persona first (it clears the old reactions), then lay the template's clips on
        update(video_id, {"persona": changes.pop("persona")})
    out = update(video_id, changes)
    _growth_os("note_ugc_template", video_id, template_id, part)
    return out


def clear_spot(path: Path, start: float, seconds: float, ov: dict, kind: str = "demo",
               layout: str = "full", header: float = HEADER) -> float:
    """The height (share of the frame) where this text covers the least of the clip, over the
    frames the piece shows: the calmest band between the apps' header and caption. On a question
    screen that is usually the gap under the answers; on a reaction, above the face."""
    import subprocess
    import tempfile as _tmp
    from PIL import Image, ImageFilter
    r = ugc_text.render({**ov, "y": 0.5})
    box_h = (r["box"][3] - r["box"][1]) / H
    gap = (r["box"][1] - 0.5 * H) / H                    # from the overlay's y to its visible top
    sa = ugc_text.safe_area()
    if layout == "header":
        # centred in the band between the apps' header and the clip
        return round((sa["top"] + header) / 2 - box_h / 2 - gap, 3)
    lo, hi = sa["top"] + 0.005, 1 - sa["bottom"] - box_h - 0.005
    if kind == "reaction":
        hi = min(hi, 0.3 - box_h)                        # keep it above the face
    else:
        hi = min(hi, 0.62)                               # people put the text in the top part
    x0, x1 = max(0.0, r["box"][0] / W), min(1.0, r["box"][2] / W)
    n = 320
    rows = [0.0] * n
    with _tmp.TemporaryDirectory() as tmp:
        for k in range(6):
            out = Path(tmp) / f"f{k}.png"
            at = start + seconds * (k + 0.5) / 6
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{at:.2f}", "-i", str(path), "-frames:v", "1",
                            "-vf", f"{_fit(path)},scale=180:{n}", str(out)], check=True)
            rows = [max(a, b) for a, b in zip(rows, _busy_rows(Image.open(out).convert("RGB"), x0, x1))]
    band = max(1, int(round(box_h * n)))
    pad = max(1, int(0.015 * n))                         # a little air above and below the text
    best = None
    for y in range(int(lo * n), int(hi * n) + 1):
        win = rows[max(0, y - pad):y + band + pad]
        score = sum(win) / len(win) + 0.08 * (y / n)     # an equally clear spot higher up wins
        if best is None or score < best[0]:
            best = (score, y)
    if best is None:
        return round(max(lo, 0.0), 3)
    return round(best[1] / n - gap, 3)


def _busy_rows(im, x0: float = 0.0, x1: float = 1.0) -> list[float]:
    """How much of each row, across the columns the text will cover, is the app's own content
    rather than its background (read at the row's left and right edges): 1 for a row with any
    real content (a line of text, a card, a button), less for a nearly empty one."""
    w, h = im.size
    px = im.load()
    m = max(2, w // 30)
    c0, c1 = int(x0 * w), max(int(x0 * w) + 1, int(x1 * w))
    out = []
    for y in range(h):
        side = [px[x, y] for x in list(range(m)) + list(range(w - m, w))]
        bg = tuple(sorted(c[i] for c in side)[len(side) // 2] for i in range(3))
        diff = sum(1 for x in range(c0, c1) if max(abs(px[x, y][i] - bg[i]) for i in range(3)) > 12)
        out.append(min(1.0, diff / ((c1 - c0) * 0.03)))
    return out


def _auto_place(timeline: list) -> list:
    """Overlays with "y": "auto" get a measured clear spot (clear_spot)."""
    import volumereel
    out = []
    for p in timeline:
        p = dict(p)
        ovs = p.get("overlays") or []
        if any(isinstance(o, dict) and o.get("y") == "auto" for o in ovs):
            path = volumereel.clip(p["clip"]) if p.get("type") == "reaction" else demo_path(p.get("file") or "")
            from media import probe_duration
            start = float(p.get("start") or 0)
            seconds = float(p.get("seconds") or probe_duration(path) - start)
            p["overlays"] = [{**o, "y": clear_spot(path, start, seconds, o, p.get("type", "demo"),
                                                   p.get("layout", "full"), float(p.get("header") or HEADER))}
                             if isinstance(o, dict) and o.get("y") == "auto" else o for o in ovs]
        out.append(p)
    return out


def _pick_for(video_id: str, q: dict) -> dict:
    """make()'s music pick: the query, filled in from the video itself where it says nothing
    (the hook = the first piece's text and spoken line, talking = any spoken line or clip
    sound, the persona's account, the length). Records what was chosen and why."""
    st = state(video_id)
    tl = st["timeline"]
    first = tl[0] if tl else {}
    hook = q.get("hook") or " ".join([ov.get("text", "") for ov in first.get("overlays", [])]
                                     + [(first.get("say") or {}).get("text", "")])
    talking = bool(q["talking"]) if "talking" in q else any(p.get("say") or p.get("actor_audio") for p in tl)
    seconds = sum(float(p.get("seconds") or 2.9) for p in tl)
    cat = q.get("category") or ()
    mood = q.get("mood") or ()
    hits = pick_tracks([cat] if isinstance(cat, str) else list(cat), [mood] if isinstance(mood, str) else list(mood),
                       talking, q.get("search") or "", hook=hook, pace=q.get("pace") or "",
                       persona=st["persona"], seconds=seconds, native=bool(q.get("native")),
                       cleared_only=bool(q.get("cleared_only")), n=3)
    if not hits:
        raise StepError("no downloaded library track matches the music pick; loosen the category or use no music")
    record = {"query": q, "chosen": hits[0]["id"], "title": hits[0]["title"], "why": hits[0]["why"],
              "licence": hits[0]["licence"]["label"], "runners_up": [h["id"] for h in hits[1:]]}
    return {"track": hits[0]["file"], "level": hits[0]["level"]}, record


def make(spec: dict, render: bool = True, log=print) -> dict:
    """Makes a UGC video from a spec in one call (for scripts and for Claude):

        {"name": ..., "persona": ..., "template": "<id>" (optional, laid first),
         "timeline": [...], "music": {...} or {"pick": {"category", "mood", "talking", "search"}},
         "mix": {...}}

    A Wall of Text video adds "format": "wall_of_text", "wall": {"text": ..., any ugc_text
    setting: "size" (none = fitted), "line_height", "outline", "max_width", "x", "y"} and
    "duration" (seconds, default 9); a piece that should fill the length has "loop": "pingpong".

    A piece's "speed" (0.5-4, default 1) plays it faster or slower after the trim: "seconds" is
    how much of the clip it uses, and it lasts seconds / speed in the video.

    An overlay's "y": "auto" is placed where it covers the least of its clip (clear_spot).

    "music": {"pick": {...}} chooses the best library track (pick_tracks: category, mood,
    talking, search, hook, pace, persona, native, cleared_only); its rights are reported in
    "music_rights" and checked again before posting. Returns the video's state (rendered when render is True)."""
    spec = dict(spec)
    music_spec = spec.get("music")
    query = music_spec.get("pick") if isinstance(music_spec, dict) and isinstance(music_spec.get("pick"), dict) else None
    if query is not None:
        spec.pop("music")
    vid = new(spec.get("name") or "UGC video", spec.get("persona") or "", spec.get("format") or "hook_demo")["id"]
    _growth_os("note_ugc_spec", vid, spec)
    if spec.get("template"):
        apply_template(vid, spec["template"], "all")
        if isinstance(spec.get("wall"), dict):
            # the spec's text and settings on top of the template's (its preset and placement stay)
            spec["wall"] = {**(load(vid).get("wall") or {}), **spec["wall"]}
    if isinstance(spec.get("timeline"), list):
        spec["timeline"] = _auto_place(spec["timeline"])
    changes = {k: spec[k] for k in ("persona", "timeline", "music", "mix", "format", "wall", "duration") if k in spec}
    if "persona" in changes:
        update(vid, {"persona": changes.pop("persona")})
    if changes:
        update(vid, changes)
    if query is not None:
        block, record = _pick_for(vid, query)
        update(vid, {"music": {**{k: v for k, v in music_spec.items() if k != "pick"}, **block}})
        data = load(vid)
        data["music_pick"] = record
        write_json(video_dir(vid) / "meta.json", data)
    st = state(vid)
    if st["problems"] or st["missing"]:
        raise StepError(f"video {vid} is not ready: " + "; ".join(st["problems"] + st["missing"]))
    return produce(vid, log=log) if render else st


def add_post(video_id: str, post: dict) -> None:
    """Remember a post of this video (newest first)."""
    data = load(video_id)
    data["posts"] = [post] + [p for p in (data.get("posts") or []) if p.get("id") != post.get("id")][:19]
    write_json(video_dir(video_id) / "meta.json", data)


def set_post_status(video_id: str, post_id: str, status: dict) -> None:
    data = load(video_id)
    for p in data.get("posts") or []:
        if p.get("id") == post_id:
            p.update({k: status[k] for k in ("status", "results", "dashboard_url") if k in status})
    write_json(video_dir(video_id) / "meta.json", data)


def note_error(video_id: str, error: str | None) -> None:
    data = load(video_id)
    if error:
        data["error"] = str(error)[:500]
    else:
        data.pop("error", None)
    write_json(video_dir(video_id) / "meta.json", data)
