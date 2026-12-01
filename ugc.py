"""UGC videos: a real-looking reaction hook, then the app, made without a model.

A UGC video here is three pieces cut together at 1080x1920:

  1. the hook: a short reaction clip of one AI persona from VolumeReel (volumereel.py),
     with a line of text over it ("when you realise your coworker does your job in 5 minutes");
  2. the demo: one of your Iro demo videos (assets/demos/, or an app screen recording from
     assets/screens/), from a start point, for a few seconds, with lines of text that come up
     one after another;
  3. optionally a second reaction of the same persona with its own line.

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

from common import ROOT, StepError, read_json, runs_dir, write_json

DEMO_DIR = ROOT / "assets" / "demos"
APP_DIR = ROOT / "assets" / "screens"
FONT_FILE = ROOT / "assets" / "fonts" / "Inter-SemiBold.otf"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{2,80}$")
DEMO_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._-]{0,80}\.(mp4|mov|m4v)$")
VIDEO_EXT = (".mp4", ".mov", ".m4v")
W, H, FPS = 1080, 1920, 30
TEXT_MAX = 120               # characters in one line of text
LINES_MAX = 8                # lines over the demo
DEMO_DEFAULT_SECONDS = 8.0
DEMO_MAX_SECONDS = 30.0
DEMO_UPLOAD_MAX_SECONDS = 120.0
HOOK_Y, DEMO_Y, OUTRO_Y = 0.2, 0.72, 0.2    # where the text sits, as a share of the height (the demo's
                                            # lines sit low by default: an app's own words are at the top)
RENDER_VERSION = 2            # 2: TikTok-native text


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
            "hook": {"clip": "", "text": ""},
            "demo": {"file": "", "start": 0.0, "seconds": DEMO_DEFAULT_SECONDS, "y": DEMO_Y, "lines": []},
            "outro": None}
    write_json(d / "meta.json", data)
    return data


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
    hook = data.get("hook") or {}
    demo = data.get("demo") or {}
    outro = data.get("outro")
    out = {"name": " ".join(str(data.get("name") or "").split())[:80] or "UGC video",
           "persona": str(data.get("persona") or ""),
           "hook": {"clip": _clean_clip(hook.get("clip"), "the hook clip", problems),
                    "text": _clean_text(hook.get("text"), "the hook text", problems),
                    "style": _style(hook.get("style"), "the hook", problems)},
           "demo": {"file": str(demo.get("file") or ""),
                    "start": _num(demo.get("start"), 0, 600, "the demo start", problems, 0.0),
                    "seconds": _num(demo.get("seconds"), 1, DEMO_MAX_SECONDS, "the demo length", problems, DEMO_DEFAULT_SECONDS),
                    "y": _num(demo.get("y"), 0.04, 0.9, "the height of the demo lines", problems, DEMO_Y),
                    "style": _style(demo.get("style"), "the demo lines", problems),
                    "lines": []},
           "outro": None}
    lines = demo.get("lines") or []
    if not isinstance(lines, list):
        problems.append("the demo lines must be a list")
        lines = []
    if len(lines) > LINES_MAX:
        problems.append(f"at most {LINES_MAX} lines over the demo")
    for k, line in enumerate(lines[:LINES_MAX]):
        if not isinstance(line, dict):
            problems.append(f"demo line {k + 1} must have a text and a time")
            continue
        text = _clean_text(line.get("text"), f"demo line {k + 1}", problems)
        at = _num(line.get("at"), 0, DEMO_MAX_SECONDS, f"demo line {k + 1}'s time", problems, 0.0)
        if text:
            out["demo"]["lines"].append({"text": text, "at": at})
    ats = [x["at"] for x in out["demo"]["lines"]]
    if ats != sorted(ats):
        problems.append("the demo lines must come in order of their time")
    if isinstance(outro, dict) and (outro.get("clip") or outro.get("text")):
        out["outro"] = {"clip": _clean_clip(outro.get("clip"), "the second reaction", problems),
                        "text": _clean_text(outro.get("text"), "the second reaction's text", problems),
                        "style": _style(outro.get("style"), "the second reaction", problems)}
    if out["demo"]["file"]:
        try:
            demo_path(out["demo"]["file"])
        except StepError as e:
            problems.append(str(e))
    return out, problems


def update(video_id: str, changes: dict) -> dict:
    data = load(video_id)
    merged = {**data, **{k: v for k, v in changes.items() if k in ("name", "persona", "hook", "demo", "outro")}}
    if "persona" in changes and changes["persona"] != data.get("persona"):
        # The clips belong to the old face: pick them again.
        import volumereel
        if changes["persona"] and not volumereel.PERSONA_RE.match(str(changes["persona"])):
            raise StepError(f"{changes['persona']!r} is not a persona name")
        merged["hook"] = {**(merged.get("hook") or {}), "clip": ""}
        if merged.get("outro"):
            merged["outro"] = {**merged["outro"], "clip": ""}
    tidy, problems = clean(merged)
    hard = [p for p in problems if "must" in p or "is not" in p or "keep it" in p or "at most" in p]
    if hard:
        raise StepError("; ".join(hard))
    data.update(tidy)
    write_json(video_dir(video_id) / "meta.json", data)
    return data


def delete(video_id: str) -> None:
    shutil.rmtree(video_dir(video_id))


def missing(data: dict) -> list[str]:
    """What still has to be picked before the video can be made."""
    out = []
    if not data["hook"]["clip"]:
        out.append("pick the hook reaction")
    if not data["demo"]["file"]:
        out.append("pick a demo video")
    if data.get("outro") is not None and not data["outro"]["clip"]:
        out.append("pick the second reaction, or turn it off")
    return out


def _key(data: dict) -> str:
    keep = {k: data.get(k) for k in ("hook", "demo", "outro")}
    try:
        keep["demo_mtime"] = int(demo_path(data["demo"]["file"]).stat().st_mtime) if data["demo"]["file"] else 0
    except StepError:
        keep["demo_mtime"] = 0
    keep["v"] = RENDER_VERSION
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
            "hook": tidy["hook"], "demo": tidy["demo"], "outro": tidy["outro"],
            "problems": problems, "missing": missing(tidy), "made": fresh, "stale": has and not fresh,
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
TT_SIZE = 56                   # TikTok's own text at its usual size on a 1080-wide video
TT_LINE = 1.24                 # line height, a share of the size
TT_WRAP = 0.78                 # the widest a line gets, a share of the width
TT_PAD_X, TT_PAD_Y = 0.42, 0.16  # the box around a line, shares of the size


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


def text_image(text: str, style: str = DEFAULT_STYLE, size: int = TT_SIZE):
    """One piece of text as a transparent picture, drawn like TikTok's text tool."""
    from PIL import Image, ImageDraw, ImageFilter
    fg, box, edge, _ = STYLES.get(style, STYLES[DEFAULT_STYLE])
    font = _font(size)
    lines = _wrap(text, font, int(W * TT_WRAP))
    lh = int(round(size * TT_LINE))
    pad_x, pad_y = int(size * TT_PAD_X), int(size * TT_PAD_Y)
    widths = [int(font.getlength(l)) for l in lines]
    margin = 24
    cw = max(widths) + 2 * pad_x + 2 * margin
    ch = lh * len(lines) + 2 * pad_y + 2 * margin
    img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    if box:
        # One rounded box per line; neighbouring boxes overlap a little so they run together.
        mask = Image.new("L", (cw, ch), 0)
        md = ImageDraw.Draw(mask)
        r = int(size * 0.3)
        for i, wl in enumerate(widths):
            x0 = (cw - wl) // 2 - pad_x
            y0 = margin + i * lh - (pad_y // 2 if i else 0)
            y1 = margin + (i + 1) * lh + pad_y + (pad_y // 2 if i + 1 < len(lines) else 0)
            md.rounded_rectangle((x0, y0, x0 + wl + 2 * pad_x, y1), radius=r, fill=255)
        fill = Image.new("RGBA", (cw, ch), box)
        img.paste(fill, (0, 0), mask)
    elif not edge:
        # Plain text: TikTok's soft shadow under it.
        shadow = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        for i, (l, wl) in enumerate(zip(lines, widths)):
            sd.text(((cw - wl) // 2, margin + pad_y + i * lh + 3), l, font=font, fill=(0, 0, 0, 120))
        img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(5)))
    d = ImageDraw.Draw(img)
    for i, (l, wl) in enumerate(zip(lines, widths)):
        kw = {"stroke_width": max(2, size // 16), "stroke_fill": edge} if edge else {}
        d.text(((cw - wl) // 2, margin + pad_y + i * lh + int(size * 0.04)), l, font=font, fill=fg, **kw)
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
    """The pieces in order, each {kind, path, start, seconds, at}, and the total length."""
    import volumereel
    from media import probe_duration
    parts = []
    hook = volumereel.clip(data["hook"]["clip"])
    parts.append({"kind": "hook", "path": hook, "start": 0.0, "seconds": round(probe_duration(hook), 3)})
    demo = demo_path(data["demo"]["file"])
    length = probe_duration(demo)
    start = min(float(data["demo"]["start"]), max(0.0, length - 0.5))
    parts.append({"kind": "demo", "path": demo, "start": start,
                  "seconds": round(max(0.5, min(float(data["demo"]["seconds"]), length - start)), 3)})
    if data.get("outro"):
        outro = volumereel.clip(data["outro"]["clip"])
        parts.append({"kind": "outro", "path": outro, "start": 0.0, "seconds": round(probe_duration(outro), 3)})
    t = 0.0
    for p in parts:
        p["at"] = round(t, 3)
        t += p["seconds"]
    return parts, round(t, 3)


def events(data: dict, parts: list[dict]) -> list[tuple[float, float, str, float, str]]:
    """Every piece of text: (start, end, text, y as a share of the height, style)."""
    out = []
    by = {p["kind"]: p for p in parts}
    h = by["hook"]
    out.append((h["at"], h["at"] + h["seconds"], data["hook"]["text"], HOOK_Y, data["hook"].get("style") or DEFAULT_STYLE))
    d = by["demo"]
    lines = [x for x in data["demo"]["lines"] if x["at"] < d["seconds"]]
    for k, line in enumerate(lines):
        end = lines[k + 1]["at"] if k + 1 < len(lines) else d["seconds"]
        out.append((d["at"] + line["at"], d["at"] + end, line["text"], float(data["demo"].get("y") or DEMO_Y),
                    data["demo"].get("style") or DEFAULT_STYLE))
    if "outro" in by:
        o = by["outro"]
        out.append((o["at"], o["at"] + o["seconds"], data["outro"]["text"], OUTRO_Y, data["outro"].get("style") or DEFAULT_STYLE))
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
    args += ["-f", "lavfi", "-t", f"{total:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    graph = ";".join(chains) + ";" + "".join(f"[v{k}]" for k in range(n)) + f"concat=n={n}:v=1:a=0[c0]"
    for k, (start, end, x, y) in enumerate(places):
        graph += (f";[c{k}][{n + k}:v]overlay=x={x}:y={y}:enable='between(t,{start:.3f},{end - 0.001:.3f})'"
                  f"[c{k + 1}]")
    graph += f";[c{len(places)}]format=yuv420p[v]"
    audio_in = n + len(texts)
    log(f"[ugc] cutting {n} pieces, {total:.1f} s...")
    part = build / "final.part.mp4"
    run_ffmpeg([*args, "-filter_complex", graph, "-map", "[v]", "-map", f"{audio_in}:a", "-t", f"{total:.3f}",
                "-r", str(FPS), "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", part.name], "UGC video", cwd=build)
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
