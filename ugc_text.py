"""Text on UGC videos: presets that look like the apps' own text tools, and one renderer.

Every piece of text on a UGC video is an overlay: a dict with its words, a preset and any of
the preset's settings changed. The same function (render) draws it for the editor's preview and
for the exported video, so what you place in the editor is what comes out, pixel for pixel. The
editor shows the very picture this module makes, at the place it reports.

An overlay (every field but "text" is optional; a missing one takes the preset's value):

    {"text": "POV: your coworker learned AI",
     "preset": "tiktok_classic",      # one of PRESETS
     "size": 64,                       # px on the 1080-wide video
     "weight": "bold",                 # regular | semibold | bold
     "color": "#FFFFFF",               # the text
     "outline_color": "#000000", "outline": 5,          # px; 0 = none
     "bg_color": "#000000", "bg_opacity": 0.6,         # the box or strip behind the text
     "align": "center",                # left | center | right
     "x": 0.5,                         # the anchor across, share of the width (left edge, centre or right edge)
     "y": 0.18,                        # the top of the text block, share of the height
     "max_width": 0.8,                 # the widest a line gets, share of the width
     "start": 0.0, "end": null}        # seconds into its piece; null = to the end of the piece

Fonts are free to use and ship with their licences in assets/fonts/: TikTok Sans (SIL OFL,
released by TikTok) and Inter (SIL OFL). Snapchat's and TikTok's own app fonts are not bundled.

Speech captions (the words of a spoken line) are not overlays: overlays are text you choose.
"""
from __future__ import annotations

import re
from pathlib import Path

from common import ROOT

W, H = 1080, 1920
FONTS = ROOT / "assets" / "fonts"
FONT_FILES = {
    # family: weight -> file. A weight a family lacks falls back to its nearest one.
    "tiktok": {"semibold": "TikTokSans-SemiBold.ttf", "bold": "TikTokSans-Bold.ttf"},
    "inter": {"regular": "Inter-Regular.otf", "semibold": "Inter-SemiBold.otf"},
}
WEIGHTS = ("regular", "semibold", "bold")
ALIGNS = ("left", "center", "right")
HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
TEXT_MAX = 160
SIZE_RANGE = (24, 140)
OUTLINE_MAX = 16
# Wall of Text: one long story over the whole video. Its own limit, so the 160 above (hooks) is
# untouched. The size is fitted to the text unless one is set: the largest size at which every
# line fits the width and the block fits the safe band, from FIT_RANGE.
WALL_PRESET = "wall_of_text"
WALL_TEXT_MAX = 2200
FIT_RANGE = (24, 96)
READABLE_MIN = 38            # px on the 1080-wide video; below this, long text is hard to read on a phone
LINE_HEIGHT_RANGE = (0.9, 1.8)
READING_WPM = 230            # words a minute, for the reading-time estimate

# A preset: how the app draws its text. "box" is the shape behind the text:
#   "strip"  a full-width band, as tall as the lines (Snapchat's caption);
#   "lines"  one box per line, each as wide as its line, the boxes touching (TikTok's);
#   None     no box (an outline, or a soft shadow when "shadow").
PRESETS: dict[str, dict] = {
    "snapchat_classic": {
        "label": "Snapchat Classic", "family": "inter", "weight": "regular", "size": 46,
        "color": "#FFFFFF", "outline_color": "#000000", "outline": 0,
        "bg_color": "#000000", "bg_opacity": 0.55, "box": "strip",
        "line_height": 1.22, "pad_y": 0.36, "pad_x": 0.0, "radius": 0.0,
        "align": "center", "x": 0.5, "y": 0.62, "max_width": 0.9, "shadow": False},
    "tiktok_classic": {
        "label": "TikTok Classic", "family": "tiktok", "weight": "bold", "size": 64,
        "color": "#FFFFFF", "outline_color": "#000000", "outline": 5,
        "bg_color": "#000000", "bg_opacity": 0.0, "box": None,
        "line_height": 1.08, "pad_y": 0.0, "pad_x": 0.0, "radius": 0.0,
        "align": "center", "x": 0.5, "y": 0.18, "max_width": 0.8, "shadow": False},
    "tiktok_background": {
        "label": "TikTok Background", "family": "tiktok", "weight": "semibold", "size": 56,
        "color": "#000000", "outline_color": "#000000", "outline": 0,
        "bg_color": "#FFFFFF", "bg_opacity": 1.0, "box": "lines",
        "line_height": 1.22, "pad_y": 0.0, "pad_x": 0.2, "radius": 0.14,
        "align": "center", "x": 0.5, "y": 0.18, "max_width": 0.8, "shadow": False},
    # VidGen's own text, as it was before these presets (the four old "style" names).
    "vidgen_white": {
        "label": "VidGen white box", "family": "tiktok", "weight": "semibold", "size": 58,
        "color": "#000000", "outline_color": "#000000", "outline": 0,
        "bg_color": "#FFFFFF", "bg_opacity": 1.0, "box": "lines",
        "line_height": 1.25, "pad_y": 0.0, "pad_x": 0.24, "radius": 0.2,
        "align": "center", "x": 0.5, "y": 0.2, "max_width": 0.8, "shadow": False},
    "vidgen_dark": {
        "label": "VidGen dark box", "family": "tiktok", "weight": "semibold", "size": 58,
        "color": "#FFFFFF", "outline_color": "#000000", "outline": 0,
        "bg_color": "#000000", "bg_opacity": 205 / 255, "box": "lines",
        "line_height": 1.25, "pad_y": 0.0, "pad_x": 0.24, "radius": 0.2,
        "align": "center", "x": 0.5, "y": 0.2, "max_width": 0.8, "shadow": False},
    "vidgen_plain": {
        "label": "VidGen plain", "family": "tiktok", "weight": "semibold", "size": 58,
        "color": "#FFFFFF", "outline_color": "#000000", "outline": 0,
        "bg_color": "#000000", "bg_opacity": 0.0, "box": None,
        "line_height": 1.25, "pad_y": 0.0, "pad_x": 0.0, "radius": 0.0,
        "align": "center", "x": 0.5, "y": 0.2, "max_width": 0.8, "shadow": True},
    "vidgen_outline": {
        "label": "VidGen outline", "family": "tiktok", "weight": "semibold", "size": 58,
        "color": "#FFFFFF", "outline_color": "#000000", "outline": 3,
        "bg_color": "#000000", "bg_opacity": 0.0, "box": None,
        "line_height": 1.25, "pad_y": 0.0, "pad_x": 0.0, "radius": 0.0,
        "align": "center", "x": 0.5, "y": 0.2, "max_width": 0.8, "shadow": False},
    # Wall of Text (the long-story Reels): bold white with a strong black outline, centred, no
    # box, filling the band every app leaves clear. "y" is the block's middle here ("anchor":
    # "middle"), so a longer text grows both ways; "band" is where the fit may use height.
    # Centred a little left of the frame's middle so the right edge stays clear of every app's
    # like/comment column (TikTok, Reels and Shorts all start it between 0.84 and 0.865).
    "wall_of_text": {
        "label": "Wall of Text", "family": "tiktok", "weight": "bold", "size": 58,
        "color": "#FFFFFF", "outline_color": "#000000", "outline": 6,
        "bg_color": "#000000", "bg_opacity": 0.0, "box": None,
        "line_height": 1.12, "pad_y": 0.0, "pad_x": 0.0, "radius": 0.0,
        "align": "center", "x": 0.455, "y": 0.443, "max_width": 0.74, "shadow": False,
        "anchor": "middle", "fit": "auto", "band": (0.115, 0.77), "paragraph_gap": 0.55},
}
DEFAULT_PRESET = "tiktok_classic"
LEGACY_STYLES = {"white": "vidgen_white", "black": "vidgen_dark", "classic": "vidgen_plain", "outline": "vidgen_outline"}
EDITABLE = ("size", "weight", "color", "outline_color", "outline", "bg_color", "bg_opacity",
            "align", "x", "y", "max_width", "line_height")

# What each app draws over the video, as boxes (x0, y0, x1, y1) in shares of the frame: the
# header at the top, the like/comment/share column on the right, the caption and username at
# the bottom. The editor draws them as guides; they are never drawn into the export.
SAFE_ZONES = {
    "tiktok": {"label": "TikTok", "covered": [(0, 0, 1, 0.085), (0.865, 0.42, 1, 0.86), (0, 0.775, 1, 1)]},
    "reels": {"label": "Instagram Reels", "covered": [(0, 0, 1, 0.11), (0.86, 0.5, 1, 0.88), (0, 0.8, 1, 1)]},
    "shorts": {"label": "YouTube Shorts", "covered": [(0, 0, 1, 0.09), (0.84, 0.45, 1, 0.88), (0, 0.78, 1, 1)]},
}


def safe_area() -> dict:
    """The band clear of every app's header and caption: {"top", "bottom"} (bottom measured up from
    the bottom edge), and the right-hand column's inset where the buttons are."""
    tops = [max(b[3] for b in z["covered"] if b[1] == 0 and b[0] == 0 and b[2] == 1) for z in SAFE_ZONES.values()]
    bottoms = [min(b[1] for b in z["covered"] if b[3] == 1 and b[0] == 0) for z in SAFE_ZONES.values()]
    rails = [min(b[0] for b in z["covered"] if b[2] == 1 and b[0] > 0) for z in SAFE_ZONES.values()]
    return {"top": max(tops), "bottom": round(1 - min(bottoms), 3), "right": round(1 - min(rails), 3)}


def covered_by(box: tuple) -> list[str]:
    """The apps whose buttons, header or caption would sit over this box (frame pixels)."""
    x0, y0, x1, y1 = box[0] / W, box[1] / H, box[2] / W, box[3] / H
    out = []
    for z in SAFE_ZONES.values():
        if any(x0 < c[2] and x1 > c[0] and y0 < c[3] and y1 > c[1] for c in z["covered"]):
            out.append(z["label"])
    return out


def presets_out() -> list[dict]:
    return [{"id": k, **{f: v for f, v in p.items()}} for k, p in PRESETS.items()]


# ------------------------------------------------------------------ clean ----

def _num(value, lo, hi, where, problems, default):
    if value in (None, ""):
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= float(value) <= hi:
        problems.append(f"{where} must be a number from {lo:g} to {hi:g}")
        return default
    return round(float(value), 3)


def clean_overlay(raw, where: str, problems: list[str]) -> dict | None:
    """An overlay with only the fields you set (the preset fills the rest at render time)."""
    if not isinstance(raw, dict):
        problems.append(f"{where} must have a text and a preset")
        return None
    text = raw.get("text")
    if not isinstance(text, str):
        problems.append(f"{where}'s text must be text")
        return None
    preset = raw.get("preset") or DEFAULT_PRESET
    preset = LEGACY_STYLES.get(preset, preset)
    if preset not in PRESETS:
        problems.append(f"{where}'s preset must be one of {', '.join(PRESETS)}")
        preset = DEFAULT_PRESET
    text = "\n".join(" ".join(part.split()) for part in text.replace("\r", "").split("\n")).strip()
    if preset == WALL_PRESET:
        # paragraphs stay apart, one empty line between them however many were typed
        text = re.sub(r"\n{3,}", "\n\n", text)
    if not text:
        return None
    limit = WALL_TEXT_MAX if preset == WALL_PRESET else TEXT_MAX
    if len(text) > limit:
        problems.append(f"{where} is {len(text)} characters; keep it to {limit}")
        text = text[:limit]
    out = {"text": text, "preset": preset}
    nums = {"size": SIZE_RANGE, "outline": (0, OUTLINE_MAX), "bg_opacity": (0, 1), "x": (0, 1),
            "y": (0, 0.98), "max_width": (0.2, 1.0), "line_height": LINE_HEIGHT_RANGE}
    for f, (lo, hi) in nums.items():
        if raw.get(f) not in (None, ""):
            v = _num(raw.get(f), lo, hi, f"{where}'s {f.replace('_', ' ')}", problems, None)
            if v is not None:
                out[f] = v
    for f in ("color", "outline_color", "bg_color"):
        v = raw.get(f)
        if v not in (None, ""):
            if isinstance(v, str) and HEX_RE.match(v):
                out[f] = v.upper()
            else:
                problems.append(f"{where}'s {f.replace('_', ' ')} must be a colour like #FFFFFF")
    if raw.get("weight") not in (None, ""):
        if raw["weight"] in WEIGHTS:
            out["weight"] = raw["weight"]
        else:
            problems.append(f"{where}'s weight must be one of {', '.join(WEIGHTS)}")
    if raw.get("align") not in (None, ""):
        if raw["align"] in ALIGNS:
            out["align"] = raw["align"]
        else:
            problems.append(f"{where}'s alignment must be left, center or right")
    if raw.get("fit") not in (None, ""):
        if raw["fit"] in ("auto", "off"):
            out["fit"] = raw["fit"]
        else:
            problems.append(f"{where}'s fit must be auto or off")
    out["start"] = _num(raw.get("start"), 0, 60, f"{where}'s start", problems, 0.0)
    end = raw.get("end")
    out["end"] = None if end in (None, "") else _num(end, 0.05, 60, f"{where}'s end", problems, None)
    if out["end"] is not None and out["end"] <= out["start"]:
        problems.append(f"{where} must end after it starts")
    return out


def resolved(ov: dict) -> dict:
    """The overlay with the preset's values filled in."""
    p = PRESETS[ov.get("preset") or DEFAULT_PRESET]
    return {**p, **{k: v for k, v in ov.items() if v is not None}}


# ----------------------------------------------------------------- render ----

def _font(family: str, weight: str, size: int):
    from PIL import ImageFont
    files = FONT_FILES.get(family, FONT_FILES["tiktok"])
    order = {"regular": ("regular", "semibold", "bold"), "semibold": ("semibold", "bold", "regular"),
             "bold": ("bold", "semibold", "regular")}[weight if weight in WEIGHTS else "semibold"]
    for w in order:
        if w in files:
            try:
                return ImageFont.truetype(str(FONTS / files[w]), size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap(text: str, font, width: int, keep_gaps: bool = False) -> list[str]:
    """Lines no wider than `width`. With keep_gaps an empty line between paragraphs is kept as
    "" (drawn as a smaller gap); otherwise empty lines are dropped, as they always were."""
    out = []
    for para in text.split("\n"):
        line = ""
        for w in para.split():
            trial = f"{line} {w}".strip()
            if not line or font.getlength(trial) <= width:
                line = trial
            else:
                out.append(line)
                line = w
        out.append(line)
    if keep_gaps:
        while out and not out[-1].strip():
            out.pop()
        while out and not out[0].strip():
            out.pop(0)
        return out or [""]
    return [x for x in out if x.strip()] or [""]


def _line_tops(lines: list[str], lh: int, gap: float | None) -> tuple[list[int], int]:
    """Each line's top inside the block and the block's height (lines of text and paragraph gaps)."""
    tops, y = [], 0
    for line in lines:
        tops.append(y)
        y += int(round(lh * gap)) if (gap is not None and not line.strip()) else lh
    return tops, y


def _fit_size(s: dict) -> tuple[int, bool]:
    """The largest size (FIT_RANGE) at which the text fits: every line within max_width, the
    block within the room the band leaves around its middle ("y"), outline included. Returns the
    size and whether it fits; at the smallest size it may still not (the caller warns)."""
    lo, hi = FIT_RANGE
    band = s.get("band") or (0.0, 1.0)
    outline = int(round(s["outline"]))
    room = 2 * min(s["y"] - band[0], band[1] - s["y"]) * H - 2 * outline
    width = int(W * s["max_width"]) - 2 * outline
    gap = s.get("paragraph_gap")

    def fits(size: int) -> bool:
        font = _font(s["family"], s["weight"], size)
        lines = _wrap(s["text"], font, width, gap is not None)
        if any(font.getlength(x) > width for x in lines):          # one word wider than the line
            return False
        return _line_tops(lines, int(round(size * s["line_height"])), gap)[1] <= room

    if not fits(lo):
        return lo, False
    while lo < hi:                                     # the fit only gets easier as the size drops
        mid = (lo + hi + 1) // 2
        lo, hi = (mid, hi) if fits(mid) else (lo, mid - 1)
    return lo, True


_FIT_CACHE: dict = {}


def fitted(ov: dict) -> dict:
    """The overlay resolved, with "size" chosen for it when the preset fits text automatically
    ("fit": "auto") and no size is set; "fits" says whether the text fits its band."""
    s = resolved(ov)
    if s.get("fit") == "auto" and "size" not in ov:
        key = repr(sorted((k, v) for k, v in s.items() if k not in ("label",)))
        if key not in _FIT_CACHE:
            if len(_FIT_CACHE) > 300:
                _FIT_CACHE.clear()
            _FIT_CACHE[key] = _fit_size(s)
        s["size"], s["fits"] = _FIT_CACHE[key]
        s["auto_size"] = True
    return s


def _rgba(hex_color: str, alpha: float = 1.0) -> tuple:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(round(255 * max(0.0, min(1.0, alpha)))))


def _line_boxes_mask(size: tuple, boxes: list[tuple], r: int):
    """TikTok's box: one box per line, touching, each corner round where it stands free and
    curving inwards where a narrower line meets a wider one."""
    from PIL import Image, ImageChops, ImageDraw
    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    n = len(boxes)
    for i, (x0, y0, x1, y1) in enumerate(boxes):
        above = boxes[i - 1] if i else None
        below = boxes[i + 1] if i + 1 < n else None
        tl = not above or above[0] > x0
        tr = not above or above[2] < x1
        bl = not below or below[0] > x0
        br = not below or below[2] < x1
        if r > 0:
            d.rounded_rectangle((x0, y0, x1 - 1, y1 - 1), radius=r, fill=255, corners=(tl, tr, br, bl))
        else:
            d.rectangle((x0, y0, x1 - 1, y1 - 1), fill=255)
    if r <= 0:
        return mask
    fillets = Image.new("L", size, 0)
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
            edge = b_edge if upper_wider else a_edge
            sgn = -1 if side == 0 else 1
            ys = (y, y + f) if upper_wider else (y - f, y)
            xs = (edge - f, edge) if sgn < 0 else (edge, edge + f)
            piece = Image.new("L", size, 0)
            pd = ImageDraw.Draw(piece)
            pd.rectangle((xs[0], ys[0], xs[1] - 1, ys[1] - 1), fill=255)
            cx = edge + sgn * f
            cy = ys[1] if upper_wider else ys[0]
            pd.ellipse((cx - f, cy - f, cx + f, cy + f), fill=0)
            fillets = ImageChops.lighter(fillets, piece)
    return ImageChops.lighter(mask, fillets)


def render(ov: dict) -> dict:
    """Draws one overlay. Returns {"image": RGBA picture, "left", "top": where it goes on the
    1080x1920 frame, "box": (x0, y0, x1, y1) the part that shows, in frame pixels}."""
    from PIL import Image, ImageDraw, ImageFilter
    s = fitted(ov)
    size = int(round(s["size"]))
    font = _font(s["family"], s["weight"], size)
    lh = int(round(size * s["line_height"]))
    pad_x = int(round(size * s["pad_x"]))
    pad_y = int(round(size * s["pad_y"]))
    outline = int(round(s["outline"]))
    margin = max(24, outline * 2 + 8)
    gap = s.get("paragraph_gap")
    lines = _wrap(s["text"], font, int(W * s["max_width"]), gap is not None)
    tops, text_h = _line_tops(lines, lh, gap)
    widths = [int(round(font.getlength(line))) for line in lines]
    block_w = max(widths) + 2 * pad_x
    block_h = text_h + 2 * pad_y
    strip = s["box"] == "strip"
    anchor = s["x"] * W
    if strip:
        cw, left = W, 0
        area_x0, area_x1 = int(W * (1 - s["max_width"]) / 2), int(W * (1 + s["max_width"]) / 2)
    else:
        cw = block_w + 2 * margin
        if s["align"] == "left":
            left = int(round(anchor)) - margin
        elif s["align"] == "right":
            left = int(round(anchor)) - cw + margin
        else:
            left = int(round(anchor - cw / 2))
        area_x0, area_x1 = margin, margin + block_w
    ch = block_h + 2 * margin
    if s.get("anchor") == "middle":
        top = int(round(s["y"] * H - block_h / 2)) - margin
    else:
        top = int(round(s["y"] * H)) - margin
    img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    asc, desc = font.getmetrics()
    base = (lh - (asc + desc)) // 2

    def line_x(i):
        inner0, inner1 = area_x0 + pad_x, area_x1 - pad_x
        if strip:
            ax = s["x"] * W
            if s["align"] == "left":
                return max(inner0, int(ax))
            if s["align"] == "right":
                return min(inner1, int(ax)) - widths[i]
            return int(round(ax - widths[i] / 2))
        if s["align"] == "left":
            return inner0
        if s["align"] == "right":
            return inner1 - widths[i]
        return (inner0 + inner1 - widths[i]) // 2

    xs = [line_x(i) for i in range(len(lines))]
    y0 = margin
    if s["box"] and s["bg_opacity"] > 0:
        fill = Image.new("RGBA", (cw, ch), _rgba(s["bg_color"], s["bg_opacity"]))
        if strip:
            from PIL import Image as _I
            mask = _I.new("L", (cw, ch), 0)
            ImageDraw.Draw(mask).rectangle((0, y0, cw - 1, y0 + block_h - 1), fill=255)
        else:
            boxes = [(xs[i] - pad_x, y0 + pad_y + tops[i], xs[i] + widths[i] + pad_x, y0 + pad_y + tops[i] + lh)
                     for i in range(len(lines))]
            mask = _line_boxes_mask((cw, ch), boxes, int(round(size * s["radius"])))
        img.paste(fill, (0, 0), mask)
    elif s.get("shadow"):
        shadow = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
        sd = ImageDraw.Draw(shadow)
        for i, line in enumerate(lines):
            sd.text((xs[i], y0 + pad_y + tops[i] + base + 3), line, font=font, fill=(0, 0, 0, 120))
        img = Image.alpha_composite(img, shadow.filter(ImageFilter.GaussianBlur(5)))
    d = ImageDraw.Draw(img)
    kw = {"stroke_width": outline, "stroke_fill": _rgba(s["outline_color"])} if outline > 0 else {}
    for i, line in enumerate(lines):
        d.text((xs[i], y0 + pad_y + tops[i] + base), line, font=font, fill=_rgba(s["color"]), **kw)
    bb = img.getbbox() or (0, 0, 1, 1)
    if strip:
        # the strip runs edge to edge on purpose; what must stay clear is its text
        bb = (min(xs) - 4, bb[1], max(x + w for x, w in zip(xs, widths)) + 4, bb[3])
    box = (left + bb[0], top + bb[1], left + bb[2], top + bb[3])
    return {"image": img, "left": left, "top": top, "box": box, "size": size,
            "lines": sum(1 for x in lines if x.strip()), "auto_size": bool(s.get("auto_size")),
            "fits": s.get("fits", True)}


def where_problems(box: tuple, kind: str, text_zone: dict | None = None) -> list[str]:
    """Soft warnings for a drawn overlay: outside the apps' safe area, over the clip's busy app UI
    (a library clip's "text_zone"), or over a face (a reaction clip's middle)."""
    x0, y0, x1, y1 = box
    out = []
    apps = covered_by(box)
    if apps:
        out.append(f"sits under {', '.join(apps)}'s buttons, header or caption")
    if kind == "reaction" and y1 > 0.32 * H and y0 < 0.6 * H:
        out.append("covers the middle of the reaction, where the face usually is")
    if text_zone and (y0 < text_zone["y0"] * H - 2 or y1 > text_zone["y1"] * H + 2):
        out.append(f"leaves the clip's clear band ({text_zone['y0']:.2f}-{text_zone['y1']:.2f} of the height) and may cover app UI")
    return out


def wall_report(ov: dict, seconds: float | None = None, drawn: dict | None = None) -> dict:
    """What the editor and the CLI show for a Wall of Text: the size it is drawn at, its lines,
    character and word counts, the reading time, and what is wrong with it.

    "problems" stop the video being made (the text would be cut off by the frame edge);
    "warnings" do not (small text, text that runs past the band every app leaves clear, text
    under an app's buttons). Nothing is ever clipped silently."""
    r = drawn or render(ov)
    text = ov.get("text") or ""
    words = len(text.split())
    reading = round(words / READING_WPM * 60, 1)
    s = fitted(ov)
    x0, y0, x1, y1 = r["box"]
    problems, warns = [], []
    if y0 < 0 or y1 > H or x0 < 0 or x1 > W:
        problems.append("runs off the edge of the video, so part of it would be cut off: shorten it, make it "
                        "smaller or narrower, or move it" if not r.get("auto_size") else
                        "is too long to fit on the screen even at the smallest size: shorten it")
    if r["size"] < READABLE_MIN:
        warns.append(f"is {r['size']} px, small to read on a phone (aim for {READABLE_MIN} px or more): "
                     "shorten it" + ("" if r.get("auto_size") else " or make it bigger"))
    band = s.get("band")
    if band and (y0 < band[0] * H - 2 or y1 > band[1] * H + 2) and not problems:
        warns.append(f"reaches past the band every app leaves clear ({band[0]:.2f}-{band[1]:.2f} of the height)"
                     + (": shorten it, or let the size fit itself" if not r.get("auto_size") else ": shorten it"))
    warns += [w for w in where_problems(r["box"], "wall") if w not in warns]
    return {"size": r["size"], "auto_size": bool(r.get("auto_size")), "lines": r["lines"], "chars": len(text),
            "words": words, "reading_seconds": reading, "seconds": seconds, "fits": not problems,
            "problems": problems, "warnings": warns, "box": list(r["box"])}


def layer_png(ov: dict) -> tuple[bytes, dict]:
    """The overlay as PNG bytes and where it goes (for the editor's preview)."""
    import io
    r = render(ov)
    buf = io.BytesIO()
    r["image"].save(buf, "PNG")
    return buf.getvalue(), {"left": r["left"], "top": r["top"], "width": r["image"].width,
                            "height": r["image"].height, "box": list(r["box"]), "size": r["size"],
                            "auto_size": r.get("auto_size", False), "lines": r["lines"]}
