"""Penguin teaches: a short lesson made of still pictures, a voice and word-by-word captions.

The format copies the finthe.penguin videos: a flat blue page, one cute mascot in the middle with a
simple prop above him, and big white caption words landing one at a time at the top while the
voice reads. Nothing moves except the words. Each step of the lesson is one still.

Iro is the Iro 4.0 Royal Violet penguin, taken as-is from assets/mascot-4.0/ (the app's
assets/mascot/share/ stills: six poses at six ranks). He is never redrawn or recolored here; props
are drawn as separate stickers beside him.

    A video is one JSON file (see assets/penguin_videos/):
        {"name", "caption", "voice_id", "rank", "background",
         "scenes": [{"say": "...", "pose": "rest", "prop": {...}}, ...]}

    render(spec, folder, config)   stills, voice (ElevenLabs, if there is a key), final.mp4

    <output folder>/_penguin/<video id>/
        stills/NN.png        one clean still per scene (no captions), 1080 x 1920
        cover.png            the first scene, ready to post as a cover
        voice.mp3 .json      the narration and the time of every word
        final.mp4            the video, 1080 x 1920, 30 fps
        caption.txt          the post caption
        voiceover.txt        the words the voice reads

Drawing costs nothing. The narration is one ElevenLabs request (about 450 characters).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from common import AUDIO_RATE, KEYFRAME_ARGS, ROOT, StepError, read_json, runs_dir, write_json

W, H = 1080, 1920
FPS = 30
SS = 2                                    # props are drawn at twice the size, then shrunk (smooth edges)

VIDEOS_DIR = ROOT / "assets" / "penguin_videos"
MASCOT_DIR = ROOT / "assets" / "mascot-4.0"
LOGO_DIR = ROOT / "assets" / "logos"
SCREEN_DIR = ROOT / "assets" / "iro-4.0" / "raw" / "en"
FONT_DIR = ROOT / "assets" / "fonts"
TITLE_FONT = FONT_DIR / "Poppins-Black.ttf"
CAPTION_FONT = FONT_DIR / "TikTokSans-Bold.ttf"
TEXT_FONT = FONT_DIR / "TikTokSans-SemiBold.ttf"

POSES = ("rest", "wave", "cheer", "proud", "victory", "down",       # the app's own share stills
         "notes", "teach", "read", "laptop", "think", "surprised", "talk", "encourage")
# notes .. encourage are rendered from the app's rig by tools/iro_poses/render.js (same framing).
RANKS = ("bronze", "silver", "gold", "platinum", "diamond", "iridescent")
PROPS = ("circles", "chips", "phone", "drafts", "thought", "calendar", "image", "none")

BLUE = "#3458A4"                          # the finthe.penguin page colour
CREAM = (255, 248, 236)
INK = (31, 34, 64)
GREY = (205, 200, 192)
CORAL = (233, 92, 78)
GREEN = (52, 178, 104)
VIOLET = (124, 77, 214)
WHITE = (255, 255, 255)

# Where things sit (final pixels). The apps cover the top ~250 px, the right ~140 px and the
# bottom ~430 px, so everything that matters stays inside.
CENTER_X = 520
CAP_TOP, CAP_MAX_W, CAP_SIZE = 300, 860, 100
PROP_Y = 745                               # the middle of the prop
IRO_FEET, IRO_H = 1490, 560

# The list layout (a video whose cover has a "list"): captions on top, the prop across the page
# under them, and the bottom half shared by the numbered list (left), which stays for the whole
# video and fills in one line per step, and Iro (right).
LIST_X, LIST_TOP, LIST_ROW, LIST_W = 70, 900, 92, 360
SPINE_PROP_Y, SPINE_PROP_W, SPINE_PROP_H = 715, 880, 300
SPINE_IRO_X, SPINE_IRO_H = 790, 560
TAIL = 0.8                                 # the last still holds this long after the last word
PAUSE_WORDS = 0.12                         # the longest silence kept inside a sentence (seconds)
PAUSE_SENTENCES = 0.22                     # ...and between sentences: finthe videos never breathe
SPEED = 1.1                                # the narration is played this much faster (pitch kept);
                                           # a video can set its own "speed" (1.0 to 1.25)
EVEN_PACE = 0.36                           # seconds a word with no voice
SCENE_GAP = 0.3

SAY_MAX_WORDS = 40


# --------------------------------------------------------------------- the spec ----

def starters() -> list[dict]:
    out = []
    for path in sorted(VIDEOS_DIR.glob("*.json")):
        try:
            data = read_json(path)
        except (OSError, ValueError):
            continue
        out.append({"id": path.stem, "name": data.get("name") or path.stem, "path": path})
    return out


def load_spec(ref: str) -> tuple[str, dict]:
    """A video by its id (a file in assets/penguin_videos/) or by the path of a JSON file."""
    path = Path(ref)
    if not path.is_file():
        path = VIDEOS_DIR / f"{ref}.json"
    if not path.is_file():
        raise StepError(f"there is no penguin video called {ref} (see: python main.py penguin starters)")
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise StepError(f"could not read {path}: {e}") from None
    problems = check(spec)
    if problems:
        raise StepError(f"{path.name} cannot be made: " + "; ".join(problems[:6]))
    vid = re.sub(r"[^a-z0-9_-]+", "-", str(spec.get("id") or path.stem).lower()).strip("-") or "penguin"
    return vid, spec


def check(spec: dict) -> list[str]:
    out = []
    scenes = spec.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        return ["it has no scenes"]
    if str(spec.get("rank", "bronze")) not in RANKS:
        out.append(f"rank must be one of {', '.join(RANKS)}")
    for i, s in enumerate(scenes, 1):
        if not isinstance(s, dict):
            out.append(f"scene {i} is not an object")
            continue
        say = str(s.get("say") or "").split()
        if not say:
            out.append(f"scene {i} has nothing to say")
        if len(say) > SAY_MAX_WORDS:
            out.append(f"scene {i} says {len(say)} words (at most {SAY_MAX_WORDS})")
        if str(s.get("pose", "rest")) not in POSES:
            out.append(f"scene {i}: pose must be one of {', '.join(POSES)}")
        if s.get("layout") == "cover":
            if not s.get("title"):
                out.append(f"scene {i}: a cover needs a title")
            continue
        prop = s.get("prop") or {"type": "none"}
        kind = prop.get("type", "none")
        if kind not in PROPS:
            out.append(f"scene {i}: prop type must be one of {', '.join(PROPS)}")
        if kind == "image" and not (ROOT / str(prop.get("path", ""))).is_file():
            out.append(f"scene {i}: there is no picture at {prop.get('path')}")
        if kind == "phone" and not (SCREEN_DIR / f"{prop.get('screen', '01-learn-map')}.png").is_file():
            out.append(f"scene {i}: there is no Iro 4.0 screen called {prop.get('screen')}")
    return out


def voiceover(spec: dict) -> str:
    return " ".join(" ".join(str(s["say"]).split()) for s in spec["scenes"])


# How the voice should say a word that ElevenLabs gets wrong (the captions keep the real spelling).
# "Iro" alone is read "ee-roh"; it is "eye-roh". A video can add its own: "pronounce": {"word": "say"}.
PRONOUNCE = {"Iro": "Eye-roh"}


def spoken(spec: dict) -> str:
    """The text ElevenLabs reads: the script with PRONOUNCE swaps, one token for one word, so the
    word times still line up with the script."""
    table = {**PRONOUNCE, **{str(k): str(v) for k, v in (spec.get("pronounce") or {}).items()}}
    out = []
    for w in voiceover(spec).split():
        m = re.match(r"^(.*?)(['’]s)?([.,;:?!]*)$", w)
        core, poss, punct = m.group(1), m.group(2) or "", m.group(3)
        say = table.get(core, core)
        out.append(say.replace(" ", "-") + poss + punct)
    return " ".join(out)


# ---------------------------------------------------------------------- drawing ----

def _font(path: Path, size: int):
    from PIL import ImageFont
    return ImageFont.truetype(str(path), int(size))


def _rgb(colour) -> tuple:
    if isinstance(colour, (list, tuple)):
        return tuple(int(c) for c in colour[:3])
    c = str(colour or BLUE).lstrip("#")
    return tuple(int(c[k:k + 2], 16) for k in (0, 2, 4))


def _page(spec: dict):
    from PIL import Image
    return Image.new("RGB", (W, H), _rgb(spec.get("background") or BLUE))


def _layer(w: int, h: int):
    from PIL import Image, ImageDraw
    pic = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    return pic, ImageDraw.Draw(pic)


def _paste_layer(page, pic, cx: float, cy: float) -> None:
    from PIL import Image
    small = pic.resize((pic.width // SS, pic.height // SS), Image.LANCZOS)
    page.paste(small, (int(cx - small.width / 2), int(cy - small.height / 2)), small)


def _iro(rank: str, pose: str, height: int):
    """The 4.0 mascot still, trimmed to his outline and scaled to `height` (never redrawn)."""
    from PIL import Image
    path = MASCOT_DIR / f"{rank}-{pose}.png"
    if not path.is_file():
        raise StepError(f"the Iro 4.0 still {path.name} is missing from assets/mascot-4.0/")
    im = Image.open(path).convert("RGBA")
    im = im.crop(im.getchannel("A").getbbox())
    k = height / im.height
    return im.resize((max(1, round(im.width * k)), height), Image.LANCZOS)


def _put_iro(page, spec: dict, pose: str, cx: float, feet: float, height: int) -> None:
    from PIL import Image, ImageDraw
    iro = _iro(str(spec.get("rank") or "bronze"), pose, height)
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(shadow)
    rx = iro.width * 0.42
    d.ellipse((cx - rx, feet - 22, cx + rx, feet + 14), fill=(15, 25, 70, 70))
    page.paste(shadow, (0, 0), shadow)
    page.paste(iro, (int(cx - iro.width / 2), int(feet - iro.height)), iro)


def _fit(draw, text: str, path: Path, size: int, max_w: int, min_size: int = 30):
    while size > min_size:
        f = _font(path, size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 4
    return _font(path, min_size)


def _wrap(draw, words: list[str], font, max_w: int) -> list[str]:
    lines, cur = [], ""
    for w in words:
        test = f"{cur} {w}".strip()
        if cur and draw.textlength(test, font=font) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = test
    if cur:
        lines.append(cur)
    return lines


def _sticker(d, box, radius: int, fill=CREAM, width: int = 8):
    """A rounded box with the dark outline every prop has."""
    x0, y0, x1, y1 = [v * SS for v in box]
    d.rounded_rectangle((x0, y0, x1, y1), radius=radius * SS, fill=fill, outline=INK, width=width * SS)


def _circle(d, cx, cy, r, fill=CREAM, width: int = 8):
    d.ellipse(((cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS), fill=fill, outline=INK, width=width * SS)


def _logo(name: str):
    from PIL import Image
    path = LOGO_DIR / f"{name}.png"
    return Image.open(path).convert("RGBA") if path.is_file() else None


def _text_center(d, cx, cy, text: str, path: Path, size: int, max_w: int, fill=INK):
    f = _fit(d, text, path, size * SS, max_w * SS)
    d.text((cx * SS, cy * SS), text, font=f, fill=fill, anchor="mm")


def _prop_circles(page, prop: dict) -> None:
    from PIL import Image
    items = list(prop.get("items") or [])[:3]
    r = 125 if len(items) == 3 else 140
    gap = 40
    span = len(items) * 2 * r + (len(items) - 1) * gap
    pic, d = _layer(span + 40, 2 * r + 40)
    for k, item in enumerate(items):
        cx = 20 + r + k * (2 * r + gap)
        cy = 20 + r
        _circle(d, cx, cy, r)
        logo = _logo(str(item)) if isinstance(item, str) else None
        if logo is not None:
            side = int(r * 2 * 0.58 * SS)
            logo = logo.resize((side, side), Image.LANCZOS)
            pic.paste(logo, (int(cx * SS - side / 2), int(cy * SS - side / 2)), logo)
        else:
            _text_center(d, cx, cy, str(item.get("text") if isinstance(item, dict) else item), TITLE_FONT, 74, int(r * 1.5))
    _paste_layer(page, pic, CENTER_X, PROP_Y)


def _prop_chips(page, prop: dict) -> None:
    items = [str(x) for x in (prop.get("items") or [])][:6]
    cols = 2 if len(items) > 1 else 1
    rows = (len(items) + cols - 1) // cols
    cw, ch, gx, gy = 390, 118, 28, 26
    pic, d = _layer(cols * cw + (cols - 1) * gx + 20, rows * ch + (rows - 1) * gy + 20)
    dots = [CORAL, (246, 177, 46), GREEN, VIOLET, (64, 140, 230), (230, 90, 170)]
    for k, item in enumerate(items):
        x = 10 + (k % cols) * (cw + gx)
        y = 10 + (k // cols) * (ch + gy)
        _sticker(d, (x, y, x + cw, y + ch), 34)
        dr = 17
        dx, dy = x + 46, y + ch / 2
        d.ellipse(((dx - dr) * SS, (dy - dr) * SS, (dx + dr) * SS, (dy + dr) * SS), fill=dots[k % len(dots)])
        f = _fit(d, item, TITLE_FONT, 54 * SS, (cw - 110) * SS)
        d.text(((x + 80) * SS, dy * SS), item, font=f, fill=INK, anchor="lm")
    _paste_layer(page, pic, CENTER_X, PROP_Y)


def _phone(screen_name: str, height: int):
    """An Iro 4.0 raw screen in a plain phone frame."""
    from PIL import Image, ImageDraw
    shot = Image.open(SCREEN_DIR / f"{screen_name}.png").convert("RGB")
    bezel = max(10, height // 42)
    sh = height - 2 * bezel
    sw = round(sh * shot.width / shot.height)
    w = sw + 2 * bezel
    frame = Image.new("RGBA", (w * SS, height * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(frame)
    d.rounded_rectangle((0, 0, w * SS - 1, height * SS - 1), radius=int(w * 0.16 * SS), fill=(18, 18, 24), outline=INK, width=6 * SS)
    screen = shot.resize((sw * SS, sh * SS), Image.LANCZOS)
    mask = Image.new("L", screen.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, screen.width - 1, screen.height - 1), radius=int(sw * 0.13 * SS), fill=255)
    frame.paste(screen, (bezel * SS, bezel * SS), mask)
    return frame.resize((w, height), Image.LANCZOS)


def _prop_drafts(page, prop: dict) -> None:
    from PIL import Image
    items = [str(x) for x in (prop.get("items") or ["v1", "v2", "v3"])][:3]
    pick = int(prop.get("pick") or 0)
    cw, ch = 220, 280
    xs = {1: [0], 2: [-125, 125], 3: [-235, 0, 235]}[len(items)]
    tilts = {1: [0], 2: [-6, 6], 3: [-8, 0, 8]}[len(items)]
    for k, (item, dx, tilt) in enumerate(zip(items, xs, tilts)):
        pic, d = _layer(cw + 60, ch + 60)
        x0, y0 = 30, 30
        _sticker(d, (x0, y0, x0 + cw, y0 + ch), 26)
        d.text(((x0 + 26) * SS, (y0 + 24) * SS), item, font=_font(TITLE_FONT, 46 * SS), fill=INK)
        for j, frac in enumerate((0.82, 0.66, 0.78, 0.5)):
            yy = y0 + 112 + j * 38
            d.rounded_rectangle(((x0 + 26) * SS, yy * SS, (x0 + 26 + (cw - 52) * frac) * SS, (yy + 16) * SS), radius=8 * SS, fill=GREY)
        if pick == k + 1:
            bx, by, br = x0 + cw - 16, y0 + 14, 40
            d.ellipse(((bx - br) * SS, (by - br) * SS, (bx + br) * SS, (by + br) * SS), fill=GREEN, outline=INK, width=6 * SS)
            d.line([((bx - 18) * SS, (by + 1) * SS), ((bx - 4) * SS, (by + 15) * SS), ((bx + 20) * SS, (by - 13) * SS)],
                   fill=WHITE, width=10 * SS, joint="curve")
        if tilt:
            pic = pic.rotate(-tilt, resample=Image.BICUBIC, expand=True)
        _paste_layer(page, pic, CENTER_X + dx, PROP_Y + (abs(tilt) * 2))


def _cloud(d, ox, oy, w, h):
    """A thought cloud: a ring of circles, dark outline first, cream on top."""
    import math
    cx, cy = ox + w / 2, oy + h / 2
    puffs = []
    n = 9
    for k in range(n):
        a = 2 * math.pi * k / n
        puffs.append((cx + math.cos(a) * w * 0.36, cy + math.sin(a) * h * 0.30, min(w, h) * 0.26))
    puffs.append((cx, cy, min(w, h) * 0.36))
    for x, y, r in puffs:
        d.ellipse(((x - r - 8) * SS, (y - r - 8) * SS, (x + r + 8) * SS, (y + r + 8) * SS), fill=INK)
    for x, y, r in puffs:
        d.ellipse(((x - r) * SS, (y - r) * SS, (x + r) * SS, (y + r) * SS), fill=CREAM)


def _prop_thought(page, prop: dict) -> None:
    cw, chh = 500, 290
    pic, d = _layer(cw + 120, chh + 190)
    _cloud(d, 60, 30, cw, chh)
    text = str(prop.get("text") or "?")
    _text_center(d, 60 + cw / 2, 30 + chh / 2 + 6, text, TITLE_FONT, 190 if len(text) <= 2 else 90, cw - 150, fill=VIOLET)
    for x, y, r in ((60 + cw * 0.66, 30 + chh + 52, 26), (60 + cw * 0.60, 30 + chh + 118, 16)):
        _circle(d, x, y, r, width=7)
    _paste_layer(page, pic, CENTER_X, PROP_Y + 10)


def _prop_calendar(page, prop: dict) -> None:
    cw, chh = 300, 300
    pic, d = _layer(cw + 40, chh + 60)
    x0, y0 = 20, 40
    _sticker(d, (x0, y0, x0 + cw, y0 + chh), 36)
    band = 84
    d.rounded_rectangle(((x0 + 4) * SS, (y0 + 4) * SS, (x0 + cw - 4) * SS, (y0 + band) * SS), radius=32 * SS, fill=CORAL)
    d.rectangle(((x0 + 4) * SS, (y0 + band - 34) * SS, (x0 + cw - 4) * SS, (y0 + band) * SS), fill=CORAL)
    d.line([((x0 + 4) * SS, (y0 + band) * SS), ((x0 + cw - 4) * SS, (y0 + band) * SS)], fill=INK, width=7 * SS)
    for tx in (x0 + cw * 0.3, x0 + cw * 0.7):
        d.rounded_rectangle(((tx - 11) * SS, (y0 - 26) * SS, (tx + 11) * SS, (y0 + 26) * SS), radius=11 * SS, fill=INK)
    _text_center(d, x0 + cw / 2, y0 + band + 92, str(prop.get("text") or "30"), TITLE_FONT, 132, cw - 60)
    if prop.get("label"):
        _text_center(d, x0 + cw / 2, y0 + chh - 42, str(prop["label"]), TITLE_FONT, 40, cw - 80, fill=(110, 110, 130))
    _paste_layer(page, pic, CENTER_X, PROP_Y)


def _prop_image(page, prop: dict) -> None:
    from PIL import Image
    im = Image.open(ROOT / str(prop["path"])).convert("RGBA")
    im.thumbnail((int(prop.get("max_w") or 700), int(prop.get("max_h") or 300)), Image.LANCZOS)
    page.paste(im, (int(CENTER_X - im.width / 2), int(PROP_Y - im.height / 2)), im)


def _badge(page, text: str, cx: float, cy: float, r: int = 105) -> None:
    pic, d = _layer(2 * r + 30, 2 * r + 30)
    _circle(d, r + 15, r + 15, r)
    words = text.split()
    if len(words) == 2:
        _text_center(d, r + 15, r + 15 - 30, words[0], TITLE_FONT, 92, int(r * 1.4))
        _text_center(d, r + 15, r + 15 + 46, words[1], TITLE_FONT, 40, int(r * 1.4), fill=(110, 110, 130))
    else:
        _text_center(d, r + 15, r + 15, text, TITLE_FONT, 70, int(r * 1.5))
    _paste_layer(page, pic, cx, cy)


def _list_items(spec: dict) -> list[str]:
    cover = spec["scenes"][0] if spec["scenes"] and spec["scenes"][0].get("layout") == "cover" else {}
    return [str(x) for x in (cover.get("list") or [])][:8]


def list_spine(spec: dict) -> bool:
    """True when the video keeps its numbered list on screen (the default when the cover has one)."""
    return bool(_list_items(spec)) and spec.get("list_spine", True) is not False


def step_of(spec: dict, i: int) -> int:
    """Which list line scene i fills in (1-based): its "step", else its place after the cover."""
    s = spec["scenes"][i]
    if s.get("step"):
        return int(s["step"])
    first = 1 if spec["scenes"][0].get("layout") == "cover" else 0
    return i - first + 1


def _draw_list(page, items: list[str], filled: int, current: int, top: int = LIST_TOP) -> None:
    """The numbered list: lines up to `filled` show their words, the rest only their number.
    The line being explained is white and full size; earlier ones are a touch dimmer."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(page)
    row = LIST_ROW if len(items) <= 6 else 82
    size = 60 if len(items) <= 6 else 52
    num_f = _font(CAPTION_FONT, size)
    for k, item in enumerate(items, 1):
        y = top + (k - 1) * row
        on = k == current
        d.text((LIST_X, y), f"{k}.", font=num_f, fill=WHITE if on else (196, 210, 240))
        if k <= filled:
            f = _fit(d, item, CAPTION_FONT, size, LIST_W, 36)
            d.text((LIST_X + 74, y + (size - f.size) // 2), item, font=f, fill=WHITE if on else (214, 224, 246))


def _prop_layer(spec: dict, prop: dict):
    """The prop drawn on its own transparent page, cropped to itself."""
    from PIL import Image
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _draw_prop(canvas, prop)
    box = canvas.getchannel("A").getbbox()
    return canvas.crop(box) if box else None


def _draw_prop(page, prop: dict) -> None:
    kind = prop.get("type", "none")
    if kind == "circles":
        _prop_circles(page, prop)
    elif kind == "chips":
        _prop_chips(page, prop)
    elif kind == "drafts":
        _prop_drafts(page, prop)
    elif kind == "thought":
        _prop_thought(page, prop)
    elif kind == "calendar":
        _prop_calendar(page, prop)
    elif kind == "image":
        _prop_image(page, prop)


def _cover(spec: dict, s: dict):
    from PIL import ImageDraw
    page = _page(spec)
    d = ImageDraw.Draw(page)
    title_font = _fit(d, s["title"], TITLE_FONT, 104, 2 * CAP_MAX_W, 60)
    lines = _wrap(d, s["title"].split(), title_font, CAP_MAX_W)[:3]
    y = CAP_TOP
    for line in lines:
        d.text((CENTER_X, y), line, font=title_font, fill=WHITE, anchor="ma")
        y += int(title_font.size * 1.12)
    if s.get("subtitle"):
        d.text((CENTER_X, y + 10), s["subtitle"], font=_font(TEXT_FONT, 58), fill=(225, 232, 250), anchor="ma")
        y += 90
    items = [str(x) for x in (s.get("list") or [])][:8]
    pose = str(s.get("pose") or "rest")
    if items:
        # The list layout opens on empty numbers (the steps are the reason to keep watching);
        # "list_spine": false shows the whole list on the cover as before.
        _draw_list(page, items, 0 if list_spine(spec) else len(items), 0, max(y + 70, LIST_TOP))
    _put_iro(page, spec, pose, 760 if items else CENTER_X, IRO_FEET, 680 if items else 640)
    return page


def still(spec: dict, i: int):
    """Scene i as a clean still (no captions)."""
    from PIL import Image
    s = spec["scenes"][i]
    if s.get("layout") == "cover":
        return _cover(spec, s)
    page = _page(spec)
    pose = str(s.get("pose") or "rest")
    prop = s.get("prop") or {"type": "none"}
    kind = prop.get("type", "none")

    if list_spine(spec):
        items = _list_items(spec)
        step = min(step_of(spec, i), len(items))
        _draw_list(page, items, step, step)
        if kind == "phone":
            ph = _phone(str(prop.get("screen") or "01-learn-map"), 600)
            page.paste(ph, (int(670 - ph.width / 2), 560), ph)
            if prop.get("badge"):
                _badge(page, str(prop["badge"]), 900, 650, r=88)
            _put_iro(page, spec, pose, 880, IRO_FEET, 430)
            return page
        if kind != "none":
            layer = _prop_layer(spec, prop)
            if layer is not None:
                k = min(1.0, SPINE_PROP_W / layer.width, SPINE_PROP_H / layer.height)
                layer = layer.resize((max(1, round(layer.width * k)), max(1, round(layer.height * k))), Image.LANCZOS)
                page.paste(layer, (int(CENTER_X - layer.width / 2), int(SPINE_PROP_Y - layer.height / 2)), layer)
        _put_iro(page, spec, pose, SPINE_IRO_X, IRO_FEET, SPINE_IRO_H)
        return page

    iro_x, iro_h = CENTER_X, IRO_H
    if kind == "phone":
        iro_x, iro_h = 760, 520
        ph = _phone(str(prop.get("screen") or "01-learn-map"), 760)
        page.paste(ph, (int(330 - ph.width / 2), 640), ph)
        if prop.get("badge"):
            _badge(page, str(prop["badge"]), 760, 770)
    else:
        _draw_prop(page, prop)
    _put_iro(page, spec, pose, iro_x, IRO_FEET, iro_h)
    return page


# ----------------------------------------------------------------------- timing ----

def _shown(word: str) -> str:
    """A word as the caption shows it: no trailing commas or full stops."""
    return word.rstrip(".,;:") or word


def chunks(say: str) -> list[list[int]]:
    """The scene's words in caption groups (indices): up to four words, a group ends at punctuation."""
    words = say.split()
    out, cur = [], []
    for k, w in enumerate(words):
        cur.append(k)
        if len(cur) >= 4 or w[-1:] in ".,:;?!":
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def even_words(spec: dict) -> tuple[list[dict], float]:
    words, t = [], 0.25
    for i, s in enumerate(spec["scenes"]):
        if i:
            t += SCENE_GAP
        for w in str(s["say"]).split():
            dur = EVEN_PACE + 0.012 * max(0, len(w) - 5) + (0.18 if w[-1:] in ".,:?!" else 0)
            words.append({"say": w, "t": round(t, 3), "end": round(t + dur * 0.85, 3)})
            t += dur
    return words, t


def plan(spec: dict, words: list[dict] | None, duration: float | None) -> dict:
    """When each scene starts and ends and when each word lands."""
    said = [w for s in spec["scenes"] for w in str(s["say"]).split()]
    if not words or len(words) != len(said):
        words, duration = even_words(spec)
    timeline, at = [], 0
    for i, s in enumerate(spec["scenes"]):
        n = len(str(s["say"]).split())
        timeline.append({"i": i, "words": words[at:at + n]})
        at += n
    total = max(float(duration or 0), words[-1]["end"]) + TAIL
    for k, sc in enumerate(timeline):
        sc["start"] = 0.0 if k == 0 else max(0.0, sc["words"][0]["t"] - 0.08)
    for k, sc in enumerate(timeline):
        sc["end"] = timeline[k + 1]["start"] if k + 1 < len(timeline) else total
    return {"scenes": timeline, "total": round(total, 3)}


def states(spec: dict, timing: dict) -> list[tuple[float, int, list[str]]]:
    """Every change on screen: (time, scene, caption words shown)."""
    out = []
    for sc in timing["scenes"]:
        s = spec["scenes"][sc["i"]]
        out.append((sc["start"], sc["i"], []))
        if s.get("captions") is False:
            continue
        words = sc["words"]
        said = str(s["say"]).split()           # captions show the script's spelling, not the voice's
        for group in chunks(str(s["say"])):
            for k in range(len(group)):
                shown = [_shown(said[j]) for j in group[:k + 1]]
                out.append((max(sc["start"], words[group[k]]["t"]), sc["i"], shown))
    out.sort(key=lambda x: x[0])
    clean = []
    for st in out:
        if clean and abs(clean[-1][0] - st[0]) < 1e-3:
            clean[-1] = st
        else:
            clean.append(st)
    return clean


def captioned(base, words: list[str]):
    """A still with the caption words on it (finthe style: big white words, soft shadow)."""
    from PIL import Image, ImageDraw, ImageFilter
    pic = base.copy()
    if not words:
        return pic
    d = ImageDraw.Draw(pic)
    f = _font(CAPTION_FONT, CAP_SIZE)
    lines = _wrap(d, words, f, CAP_MAX_W)
    if len(lines) > 2:
        f = _font(CAPTION_FONT, 84)
        lines = _wrap(d, words, f, CAP_MAX_W)
    shadow = Image.new("RGBA", pic.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    y = CAP_TOP
    step = int(f.size * 1.12)
    for line in lines:
        sd.text((CENTER_X, y + 6), line, font=f, fill=(10, 20, 60, 150), anchor="ma")
        y += step
    shadow = shadow.filter(ImageFilter.GaussianBlur(6))
    pic.paste(shadow, (0, 0), shadow)
    y = CAP_TOP
    for line in lines:
        d.text((CENTER_X, y), line, font=f, fill=WHITE, anchor="ma")
        y += step
    return pic


# ------------------------------------------------------------------------ voice ----

def _narrate(text: str, voice_id: str, config: dict) -> tuple[bytes, dict]:
    import base64
    from steps.voice import tts_with_timestamps
    data = tts_with_timestamps(text, voice_id, config, "penguin voice")
    a = data.get("alignment") or {}
    chars, starts, ends = a.get("characters") or [], a.get("character_start_times_seconds") or [], a.get("character_end_times_seconds") or []
    words, w0 = [], None
    for k, c in enumerate(list(chars) + [" "]):
        if c.isspace():
            if w0 is not None:
                words.append({"say": "".join(chars[w0:k]), "t": round(float(starts[w0]), 3), "end": round(float(ends[k - 1]), 3)})
            w0 = None
        elif w0 is None:
            w0 = k
    duration = float(ends[-1]) if ends else 0.0
    return base64.b64decode(data["audio_base64"]), {"words": words, "duration": round(duration, 3), "voice_id": voice_id}


def _spread(spec: dict, duration: float) -> list[dict]:
    """Word times for a recording with no timestamps: the even pace stretched to its length."""
    words, total = even_words(spec)
    k = max(0.1, duration - 0.3) / max(0.1, total)
    return [{**w, "t": round(w["t"] * k, 3), "end": round(w["end"] * k, 3)} for w in words]


# ---------------------------------------------------------------------- the video ----

def folder_for(video_id: str) -> Path:
    return runs_dir() / "_penguin" / video_id


def render(ref: str, config: dict, voice: bool = True, voice_id: str = "", audio: str = "",
           stills_only: bool = False, log=print) -> Path:
    import media
    import story_sound
    vid, spec = load_spec(ref)
    folder = folder_for(vid)
    (folder / "stills").mkdir(parents=True, exist_ok=True)
    text = voiceover(spec)
    voice_text = spoken(spec)
    (folder / "voiceover.txt").write_text(text + "\n", encoding="utf-8")
    (folder / "caption.txt").write_text(str(spec.get("caption") or "") + "\n", encoding="utf-8")
    write_json(folder / "video.json", spec)

    bases = []
    for i in range(len(spec["scenes"])):
        pic = still(spec, i)
        pic.save(folder / "stills" / f"{i:02d}.png")
        bases.append(pic)
    bases[0].save(folder / "cover.png")
    log(f"[penguin] {len(bases)} stills drawn in {folder / 'stills'}")
    if stills_only:
        return folder

    words = duration = None
    track = None
    vid_voice = voice_id or spec.get("voice_id") or (config.get("voices") or {}).get("narrator") or config.get("voice_id", "")
    if audio:
        src = Path(audio)
        if not src.is_file():
            raise StepError(f"there is no recording at {audio}")
        media.require_ffmpeg()
        duration = media.probe_duration(src)
        words = _spread(spec, duration)
        track = src
        log(f"[penguin] using your recording ({duration:.1f}s); captions follow an even pace stretched to it")
    elif voice and os.environ.get("ELEVENLABS_API_KEY") and vid_voice:
        sig = hashlib.sha1(f"{vid_voice}|{voice_text}".encode()).hexdigest()[:16]
        vf, vj = folder / "voice.mp3", folder / "voice.json"
        saved = read_json(vj) if vj.is_file() and vf.is_file() else {}
        if saved.get("sig") == sig:
            raw = saved
            log("[penguin] the narration is already read; using it")
        else:
            log(f"[penguin] ElevenLabs reads {len(text.split())} words ({len(text)} characters) with voice {vid_voice}...")
            mp3, raw = _narrate(voice_text, vid_voice, config)
            vf.write_bytes(mp3)
            raw["sig"] = sig
            write_json(vj, raw)
        speed = min(1.25, max(1.0, float(spec.get("speed") or SPEED)))
        tight = story_sound.tighten(vf, raw, folder / "voice_tight.wav", PAUSE_WORDS, PAUSE_SENTENCES, speed)
        if tight.get("saved", 0) > 0.05:
            log(f"[penguin] narration {raw['duration']:.1f}s -> {tight['duration']:.1f}s (pauses cut, played at {speed:g}x)")
        words, duration, track = tight["words"], tight["duration"], folder / "voice_tight.wav"
        if len(words) != len(text.split()):
            log("[penguin] the narration's words did not line up with the script; captions follow an even pace")
            words = _spread(spec, duration)
    elif voice:
        log("[penguin] no ElevenLabs key (or no voice id), so this video is silent and the words keep an even pace")

    timing = plan(spec, words, duration)
    write_json(folder / "timing.json", timing)
    cues = [(max(0.0, sc["start"] - 0.05), "swish", 0.22) for sc in timing["scenes"][1:]]
    sound = story_sound.mix(folder / "sound.wav", timing["total"], track, cues, drone=False)

    build = folder / "build"
    if build.is_dir():
        shutil.rmtree(build)
    build.mkdir()
    seq = states(spec, timing)
    lines = []
    for k, (t, i, shown) in enumerate(seq):
        name = f"f{k:04d}.png"
        captioned(bases[i], shown).save(build / name, compress_level=1)
        nxt = seq[k + 1][0] if k + 1 < len(seq) else timing["total"]
        lines += [f"file '{name}'", f"duration {max(1 / FPS, nxt - t):.3f}"]
    lines.append(f"file 'f{len(seq) - 1:04d}.png'")
    (build / "frames.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    media.require_ffmpeg()
    out = folder / "final.mp4"
    cmd = [media.tool_path("ffmpeg"), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "frames.txt",
           "-i", str(sound.resolve()), "-vf", f"fps={FPS},format=yuv420p", "-t", f"{timing['total']:.3f}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", *KEYFRAME_ARGS,
           "-c:a", "aac", "-b:a", "160k", "-ar", AUDIO_RATE, "-movflags", "+faststart", str(out.resolve())]
    r = subprocess.run(cmd, cwd=build, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise StepError(f"ffmpeg could not write the video: {r.stderr.strip()[-400:]}")
    shutil.rmtree(build, ignore_errors=True)
    log(f"[penguin] {timing['total']:.1f}s video: {out}")
    return folder
