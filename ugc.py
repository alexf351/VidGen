"""UGC videos: a real-looking reaction hook, then the app, made without a model.

A UGC video is a timeline of pieces cut together at 1080x1920, in any order and as many as you
like (up to 16):

  - a reaction: a short clip of one AI persona from VolumeReel (volumereel.py), usually first,
    as the hook ("when you realise your coworker does your job in 5 minutes"), and often again
    at the end;
  - a demo clip: a stretch of one of your Iro demo videos (assets/demos/, or an app screen
    recording from assets/screens/), from a start point for a few seconds. Several in a row mix
    app clips into one demo.

Every piece can be trimmed and carries its own lines of text, which come up one after another.

Nothing is generated: the clips are downloaded once and cached, the text is burned in with
ffmpeg, and the video comes out with a silent sound track, ready for music in the app you post
from. Videos live in <output>/_ugc/<id>/ (meta.json, final.mp4, cover.jpg); the persona you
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

from common import AUDIO_RATE, KEYFRAME_ARGS, ROOT, StepError, read_json, runs_dir, write_json

DEMO_DIR = ROOT / "assets" / "demos"
APP_DIR = ROOT / "assets" / "screens"
FONT_FILE = ROOT / "assets" / "fonts" / "Inter-SemiBold.otf"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,80}$")
DEMO_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}\.(mp4|mov|m4v)$")
VIDEO_EXT = (".mp4", ".mov", ".m4v")
W, H, FPS = 1080, 1920, 30
TEXT_MAX = 120               # characters in one line of text
LINES_MAX = 8                # lines over one piece
PIECES_MAX = 16              # pieces in one video
PIECE_MAX_SECONDS = 30.0
DEMO_DEFAULT_SECONDS = 4.0
TOTAL_MAX_SECONDS = 90.0
DEMO_UPLOAD_MAX_SECONDS = 120.0
REACTION_Y, DEMO_Y = 0.2, 0.72    # where the text sits, as a share of the height: high over a face,
                                  # low over the app (its own words are at the top)
RENDER_VERSION = 3            # 2: TikTok-native text; 3: the timeline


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


def new(name: str = "", persona: str = "") -> dict:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    vid = f"{stamp}-{_slug(name or 'ugc video')}"
    d = video_dir(vid, must_exist=False)
    d.mkdir(parents=True, exist_ok=False)
    data = {"id": vid, "name": " ".join((name or "").split())[:80] or "UGC video", "created": stamp,
            "persona": persona or settings()["persona"],
            # a hook reaction then a demo clip to start from; add, move and remove pieces freely
            "timeline": [blank("reaction"), blank("demo")]}
    write_json(d / "meta.json", data)
    return data


def blank(kind: str) -> dict:
    """A new piece of the timeline: a reaction (a VolumeReel clip) or a demo clip."""
    if kind == "reaction":
        return {"type": "reaction", "clip": "", "start": 0.0, "seconds": None, "lines": [], "style": DEFAULT_STYLE, "y": REACTION_Y}
    return {"type": "demo", "file": "", "start": 0.0, "seconds": DEMO_DEFAULT_SECONDS, "lines": [], "style": DEFAULT_STYLE, "y": DEMO_Y}


def timeline_of(data: dict) -> list:
    """The video's pieces in order. A video made before the timeline (a hook, one demo and maybe a
    second reaction) is read as the same three pieces."""
    if isinstance(data.get("timeline"), list):
        return data["timeline"]
    out = []
    hook, demo, outro = data.get("hook") or {}, data.get("demo") or {}, data.get("outro")
    out.append({**blank("reaction"), "clip": hook.get("clip") or "", "style": hook.get("style") or DEFAULT_STYLE,
                "lines": [{"text": hook["text"], "at": 0}] if hook.get("text") else []})
    out.append({**blank("demo"), **{k: demo[k] for k in ("file", "start", "seconds", "lines", "style", "y") if k in demo}})
    if isinstance(outro, dict):
        out.append({**blank("reaction"), "clip": outro.get("clip") or "", "style": outro.get("style") or DEFAULT_STYLE,
                    "lines": [{"text": outro["text"], "at": 0}] if outro.get("text") else []})
    return out


def _clean_text(value, where: str, problems: list[str]) -> str:
    if value in (None, ""):
        return ""
    if not isinstance(value, str):
        problems.append(f"{where} must be text")
        return ""
    text = "\n".join(" ".join(part.split()) for part in value.replace("\r", "").split("\n")).strip()
    if len(text) > TEXT_MAX:
        problems.append(f"{where} is {len(text)} characters; keep it to {TEXT_MAX}")
    return text


def _clean_clip(value, where: str, problems: list[str]) -> str:
    import volumereel
    if value in (None, ""):
        return ""
    if not isinstance(value, str) or not volumereel.ID_RE.match(value):
        problems.append(f"{where} is not a VolumeReel clip id")
        return ""
    return value


def _style(value, where: str, problems: list[str]) -> str:
    if value in (None, ""):
        return DEFAULT_STYLE
    if value not in STYLES:
        problems.append(f"the text style of {where} must be one of {', '.join(STYLES)}")
        return DEFAULT_STYLE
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
        piece["style"] = _style(p.get("style"), where, problems)
        piece["y"] = _num(p.get("y"), 0.04, 0.9, f"{where}'s text height", problems, REACTION_Y if kind == "reaction" else DEMO_Y)
        lines = p.get("lines") or []
        if not isinstance(lines, list):
            problems.append(f"{where}'s lines must be a list")
            lines = []
        if len(lines) > LINES_MAX:
            problems.append(f"at most {LINES_MAX} lines on {where}")
        piece["lines"] = []
        for j, line in enumerate(lines[:LINES_MAX]):
            if not isinstance(line, dict):
                problems.append(f"{where}, line {j + 1} must have a text and a time")
                continue
            text = _clean_text(line.get("text"), f"{where}, line {j + 1}", problems)
            at = _num(line.get("at"), 0, PIECE_MAX_SECONDS, f"{where}, line {j + 1}'s time", problems, 0.0)
            if text:
                piece["lines"].append({"text": text, "at": at})
        ats = [x["at"] for x in piece["lines"]]
        if ats != sorted(ats):
            problems.append(f"the lines on {where} must come in order of their time")
        pieces.append(piece)
    out = {"name": " ".join(str(data.get("name") or "").split())[:80] or "UGC video",
           "persona": str(data.get("persona") or ""), "timeline": pieces}
    return out, problems


def update(video_id: str, changes: dict) -> dict:
    data = load(video_id)
    merged = {**data, "timeline": timeline_of(data), **{k: v for k, v in changes.items() if k in ("name", "persona", "timeline")}}
    if "persona" in changes and changes["persona"] != data.get("persona"):
        # The reactions belong to the old face: pick them again.
        import volumereel
        if changes["persona"] and not volumereel.PERSONA_RE.match(str(changes["persona"])):
            raise StepError(f"{changes['persona']!r} is not a persona name")
        merged["timeline"] = [{**p, "clip": ""} if isinstance(p, dict) and p.get("type") == "reaction" else p
                              for p in merged["timeline"]]
    tidy, problems = clean(merged)
    hard = [p for p in problems if "must" in p or "is not" in p or "keep it" in p or "at most" in p]
    if hard:
        raise StepError("; ".join(hard))
    for old in ("hook", "demo", "outro"):
        data.pop(old, None)
    data.update(tidy)
    write_json(video_dir(video_id) / "meta.json", data)
    return data


def delete(video_id: str) -> None:
    shutil.rmtree(video_dir(video_id))


def missing(data: dict) -> list[str]:
    """What still has to be picked before the video can be made."""
    out = []
    if not data["timeline"]:
        out.append("add a piece")
    for k, p in enumerate(data["timeline"]):
        if p["type"] == "reaction" and not p["clip"]:
            out.append(f"pick the reaction for piece {k + 1}")
        elif p["type"] == "demo" and not p["file"]:
            out.append(f"pick the demo clip for piece {k + 1}")
    return out


def _key(data: dict) -> str:
    keep = {"timeline": data.get("timeline"), "v": RENDER_VERSION, "mtimes": []}
    for p in data.get("timeline") or []:
        if p.get("type") == "demo" and p.get("file"):
            try:
                keep["mtimes"].append(int(demo_path(p["file"]).stat().st_mtime))
            except StepError:
                keep["mtimes"].append(0)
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
    return {"id": video_id, "name": tidy["name"], "created": data.get("created", ""), "persona": tidy["persona"],
            "timeline": tidy["timeline"], "problems": problems, "missing": missing(tidy), "made": fresh, "stale": has and not fresh,
            "seconds": made.get("seconds"), "error": data.get("error"), "posts": data.get("posts") or [],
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

def demos() -> list[dict]:
    """Every demo video to pick from: yours (assets/demos/) first, then the app screen
    recordings (assets/screens/*.mp4). id is "mine/<file>" or "app/<file>"."""
    from media import probe_duration
    out = []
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
                            "kind": kind, "seconds": seconds, "path": str(p)})
    return out


def demo_path(demo_id: str) -> Path:
    kind, _, name = str(demo_id or "").partition("/")
    folder = {"mine": DEMO_DIR, "app": APP_DIR}.get(kind)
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


# ----------------------------------------------------------------- render ----
# The text is drawn the way TikTok's own text tool draws it, so it reads as added in the app:
# TikTok Sans, centred, a few words a line, and in the box styles one rounded box per line,
# each as wide as its own line, the boxes running into each other. It pops in and out with
# no fade, the way TikTok shows it.

STYLES = {
    # name: (text colour, box colour or None, outline colour or None, label in the UI)
    "white":   ((0, 0, 0, 255), (255, 255, 255, 255), None, "White box"),
    "black":   ((255, 255, 255, 255), (0, 0, 0, 205), None, "Dark box"),
    "classic": ((255, 255, 255, 255), None, None, "Plain"),
    "outline": ((255, 255, 255, 255), None, (0, 0, 0, 255), "Outline"),
}
DEFAULT_STYLE = "white"
TT_FONT = ROOT / "assets" / "fonts" / "TikTokSans-SemiBold.ttf"
TT_SIZE = 58                   # measured off TikTok's own text on a 1080-wide video
TT_LINE = 1.25                 # each line's box is this tall (share of the size); the boxes touch
TT_WRAP = 0.80                 # the widest a line of text gets, a share of the width
TT_PAD_X = 0.24                # the box beyond the text on each side, share of the size
TT_RADIUS = 0.2                # its rounded corners, share of the size


def _font(size: int):
    from PIL import ImageFont
    for path in (TT_FONT, FONT_FILE):
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            continue
    return ImageFont.load_default()


def _wrap(text: str, font, width: int) -> list[str]:
    out = []
    for para in text.split("\n"):
        words, line = para.split(), ""
        for w in words:
            trial = f"{line} {w}".strip()
            if not line or font.getlength(trial) <= width:
                line = trial
            else:
                out.append(line)
                line = w
        out.append(line)
    return [x for x in out if x.strip()] or [""]


def _boxes_mask(widths: list[int], cw: int, top: int, lh: int, pad_x: int, r: int):
    """TikTok's box behind the text: one box per line, the boxes touching, each line's corners
    rounded where they stand free and curving inwards where a narrower line meets a wider one."""
    from PIL import Image, ImageChops, ImageDraw
    mask = Image.new("L", (cw, top * 2 + lh * len(widths)), 0)
    d = ImageDraw.Draw(mask)
    boxes = [((cw - w) // 2 - pad_x, top + i * lh, (cw + w) // 2 + pad_x, top + (i + 1) * lh) for i, w in enumerate(widths)]
    n = len(boxes)
    for i, (x0, y0, x1, y1) in enumerate(boxes):
        # a corner is round where nothing as wide continues beyond it
        above = boxes[i - 1] if i else None
        below = boxes[i + 1] if i + 1 < n else None
        tl = not above or above[0] > x0
        tr = not above or above[2] < x1
        bl = not below or below[0] > x0
        br = not below or below[2] < x1
        d.rounded_rectangle((x0, y0, x1 - 1, y1 - 1), radius=r, fill=255, corners=(tl, tr, br, bl))
    fillets = Image.new("L", mask.size, 0)
    fd = ImageDraw.Draw(fillets)
    for i in range(n - 1):
        ax0, _, ax1, y = boxes[i]
        bx0, _, bx1, _ = boxes[i + 1]
        for side in (0, 1):
            a_edge, b_edge = (ax0, bx0) if side == 0 else (ax1, bx1)
            step = abs(a_edge - b_edge)
            if step < 1:
                continue
            f = min(r, step)
            upper_wider = (a_edge < b_edge) if side == 0 else (a_edge > b_edge)
            edge = b_edge if upper_wider else a_edge             # the narrower line's edge
            sgn = -1 if side == 0 else 1                         # the fillet sits outside it
            ys = (y, y + f) if upper_wider else (y - f, y)
            xs = (edge - f, edge) if sgn < 0 else (edge, edge + f)
            piece = Image.new("L", mask.size, 0)
            pd = ImageDraw.Draw(piece)
            pd.rectangle((xs[0], ys[0], xs[1] - 1, ys[1] - 1), fill=255)
            cx = edge + sgn * f
            cy = ys[1] if upper_wider else ys[0]
            pd.ellipse((cx - f, cy - f, cx + f, cy + f), fill=0)
            fillets = ImageChops.lighter(fillets, piece)
    return ImageChops.lighter(mask, fillets)


def text_image(text: str, style: str = DEFAULT_STYLE, size: int = TT_SIZE):
    """One piece of text as a transparent picture, drawn like TikTok's text tool. Returns the
    picture and its margin (the empty border round the box)."""
    from PIL import Image, ImageDraw, ImageFilter
    fg, box, edge, _ = STYLES.get(style, STYLES[DEFAULT_STYLE])
    font = _font(size)
    lines = _wrap(text, font, int(W * TT_WRAP))
    lh = int(round(size * TT_LINE))
    pad_x, r = int(round(size * TT_PAD_X)), int(round(size * TT_RADIUS))
    widths = [int(round(font.getlength(l))) for l in lines]
    margin = 24
    cw = max(widths) + 2 * pad_x + 2 * margin
    ch = lh * len(lines) + 2 * margin
    img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    asc, desc = font.getmetrics()
    # the text sits in the middle of its line's box
    base = (lh - (asc + desc)) // 2
    if box:
        img.paste(Image.new("RGBA", (cw, ch), box), (0, 0), _boxes_mask(widths, cw, margin, lh, pad_x, r))
    elif not edge:
        # Plain text: TikTok's soft shadow under it.
        shadow = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        for i, (l, wl) in enumerate(zip(lines, widths)):
            sd.text(((cw - wl) // 2, margin + i * lh + base + 3), l, font=font, fill=(0, 0, 0, 120))
        img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(5)))
    d = ImageDraw.Draw(img)
    for i, (l, wl) in enumerate(zip(lines, widths)):
        kw = {"stroke_width": max(2, size // 16), "stroke_fill": edge} if edge else {}
        d.text(((cw - wl) // 2, margin + i * lh + base), l, font=font, fill=fg, **kw)
    return img, margin


def _fit(path: Path) -> str:
    """The filter that makes a video fill 1080x1920: a tall one is scaled to cover; anything
    else sits whole in the middle over a blurred, darkened copy of itself."""
    from media import _probe
    try:
        w, h = (int(x) for x in _probe(path, "stream=width,height", stream="v:0").splitlines()[0].split(",")[:2])
    except (ValueError, IndexError, StepError):
        w, h = W, H
    if h and 0.5 <= w / h <= 0.6:
        return f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    return (f"split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,"
            f"eq=brightness=-0.12[bg];[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")


def plan(data: dict) -> tuple[list[dict], float]:
    """The pieces in order, each {kind, path, start, seconds, at, lines, style, y}, and the total
    length. A reaction plays whole unless it is trimmed; a piece never runs past its clip."""
    import volumereel
    from media import probe_duration
    parts = []
    for p in data["timeline"]:
        path = volumereel.clip(p["clip"]) if p["type"] == "reaction" else demo_path(p["file"])
        length = probe_duration(path)
        start = min(float(p["start"]), max(0.0, length - 0.3))
        want = float(p["seconds"]) if p["seconds"] else length - start
        parts.append({"kind": p["type"], "path": path, "start": round(start, 3),
                      "seconds": round(max(0.3, min(want, length - start)), 3),
                      "lines": p["lines"], "style": p["style"], "y": p["y"]})
    t = 0.0
    for p in parts:
        p["at"] = round(t, 3)
        t += p["seconds"]
    if t > TOTAL_MAX_SECONDS:
        raise StepError(f"the video would be {t:.0f} seconds; keep it under {TOTAL_MAX_SECONDS:.0f}")
    return parts, round(t, 3)


def events(data: dict, parts: list[dict]) -> list[tuple[float, float, str, float, str]]:
    """Every piece of text: (start, end, text, y as a share of the height, style). A line stays
    until the next line of its piece, or to the piece's end."""
    out = []
    for p in parts:
        lines = [x for x in p["lines"] if x["at"] < p["seconds"]]
        for k, line in enumerate(lines):
            end = lines[k + 1]["at"] if k + 1 < len(lines) else p["seconds"]
            out.append((p["at"] + line["at"], p["at"] + end, line["text"], float(p["y"]), p["style"]))
    return out


def produce(video_id: str, log=print) -> dict:
    """Make final.mp4 (and cover.jpg) for one UGC video. Downloads the reaction clips it uses
    the first time; makes nothing with a model."""
    from media import probe_duration, require_ffmpeg, run_ffmpeg
    require_ffmpeg()
    d = video_dir(video_id)
    raw = load(video_id)
    data, problems = clean(raw)
    todo = missing(data)
    if problems or todo:
        raise StepError("this video is not ready: " + "; ".join(problems + todo))
    log("[ugc] getting the reaction clips...")
    parts, total = plan(data)
    build = d / "build"
    build.mkdir(exist_ok=True)
    for old in build.glob("text_*.png"):
        old.unlink()
    texts = [e for e in events(data, parts) if e[2] and e[1] > e[0]]
    places = []
    for k, (start, end, text, y, style) in enumerate(texts):
        img, margin = text_image(text, style)
        img.save(build / f"text_{k}.png")
        # centred across; its first line's box starts at the height asked for
        places.append((start, end, (W - img.width) // 2, int(round(H * y)) - margin))
    args, chains = [], []
    for k, p in enumerate(parts):
        if p["start"] > 0:
            args += ["-ss", f"{p['start']:.3f}"]
        args += ["-t", f"{p['seconds']:.3f}", "-i", str(p["path"])]
        chains.append(f"[{k}:v]{_fit(p['path'])},fps={FPS},setsar=1,format=yuv420p,"
                      f"tpad=stop_mode=clone:stop_duration=1,trim=0:{p['seconds']:.3f},setpts=PTS-STARTPTS[v{k}]")
    n = len(parts)
    for k in range(len(texts)):
        args += ["-i", f"text_{k}.png"]
    args += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", f"anullsrc=r={AUDIO_RATE}:cl=stereo"]
    graph = ";".join(chains) + ";" + "".join(f"[v{k}]" for k in range(n)) + f"concat=n={n}:v=1:a=0[c0]"
    for k, (start, end, x, y) in enumerate(places):
        graph += (f";[c{k}][{n + k}:v]overlay=x={x}:y={y}:enable='between(t,{start:.3f},{end - 0.001:.3f})'"
                  f"[c{k + 1}]")
    graph += f";[c{len(places)}]format=yuv420p[v]"
    audio_in = n + len(texts)
    log(f"[ugc] cutting {n} pieces, {total:.1f} s...")
    part = build / "final.part.mp4"
    run_ffmpeg([*args, "-filter_complex", graph, "-map", "[v]", "-map", f"{audio_in}:a", "-t", f"{total:.3f}",
                "-r", str(FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", *KEYFRAME_ARGS,
                "-c:a", "aac", "-b:a", "128k", "-ar", AUDIO_RATE, "-movflags", "+faststart", part.name], "UGC video", cwd=build)
    part.replace(d / "final.mp4")
    run_ffmpeg(["-ss", f"{min(0.6, total / 2):.2f}", "-i", "final.mp4", "-frames:v", "1", "-update", "1",
                "-q:v", "3", "cover.jpg"], "cover", cwd=d)
    seconds = round(probe_duration(d / "final.mp4"), 2)
    write_json(d / "made.json", {"key": _key(data), "seconds": seconds, "at": time.strftime("%Y-%m-%d %H:%M:%S")})
    if raw.get("error"):
        raw.pop("error")
        write_json(d / "meta.json", raw)
    log(f"[ugc] done: {seconds:.1f} s -> {d / 'final.mp4'}")
    return state(video_id)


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
