#!/usr/bin/env python3
"""Put an Iro library clip onto the phone in a handheld plate.

Prototype for the handheld screen-replacement pilot (not wired into ugc.py).
It reads a plate and its track from tools/handheld/tracks/<plate>.json and
writes a vertical 1080x1920 MP4 with the Iro clip shown on the phone screen.

The app footage is never redrawn: each frame of the clip is placed onto the
screen with a perspective warp, and only light-level adjustments are made on
top of it (gain, a little contrast loss, the plate's shading, a faint sheen,
motion blur that follows the phone, a touch of softness and grain).

What the plate decides:
  * the green key gives the exact visible screen: rounded corners, the bezel,
    the notch and any finger over the glass stay from the real footage,
  * tracking marks printed on the green are filled (they never touch the edge
    of the screen; fingers and the notch always do),
  * the green itself tells how the screen is lit (a plane fitted to its
    brightness), so the app picks up the same falloff,
  * green light spilling onto the bezel and fingers is removed.

Usage:
  python tools/handheld/composite.py PLATE CLIP_ID OUT.mp4 [--clip-start S]
         [--start S] [--end S] [--crop-x X] [--debug]
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
CLIPS = ROOT / "assets/iro-4.0/demo-library/clips"
OUT_W, OUT_H = 1080, 1920
FONT = ROOT / "assets/fonts/Inter-SemiBold.otf"


# ---------------------------------------------------------------- screen art
def status_bar(img: np.ndarray, device: str) -> None:
    """Draw a plain iOS-style status bar (time left, battery right) in place."""
    h, w = img.shape[:2]
    bar_h = int(w * 0.11)
    top = img[: max(4, bar_h // 3)].reshape(-1, 3).mean(axis=0)
    light = top.mean() > 128
    ink = (17, 17, 17) if light else (245, 245, 245)
    pil = Image.fromarray(img[:bar_h, :, ::-1])
    d = ImageDraw.Draw(pil)
    fs = int(w * 0.042)
    font = ImageFont.truetype(str(FONT), fs)
    cy = bar_h * (0.56 if device == "notch" else 0.5)
    tx = int(w * 0.085) if device == "notch" else int(w * 0.04)
    d.text((tx, cy), "9:41", font=font, fill=ink[::-1], anchor="lm")
    # battery
    bw, bh = int(w * 0.062), int(w * 0.029)
    bx = w - int(w * 0.08) - bw if device == "notch" else w - int(w * 0.045) - bw
    by = int(cy - bh / 2)
    d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=bh // 3, outline=ink[::-1], width=max(2, bh // 9))
    pad = max(3, bh // 5)
    d.rounded_rectangle([bx + pad, by + pad, bx + int(bw * 0.78), by + bh - pad], radius=bh // 6, fill=ink[::-1])
    d.rectangle([bx + bw + 2, by + bh // 3, bx + bw + max(3, bh // 7) + 2, by + 2 * bh // 3], fill=ink[::-1])
    # wifi as three bars of a signal meter (simple, reads at phone size)
    sx = bx - int(w * 0.075)
    for i in range(4):
        hh = int(bh * (0.35 + 0.22 * i))
        x0 = sx + i * int(w * 0.013)
        d.rounded_rectangle([x0, by + bh - hh, x0 + int(w * 0.008), by + bh], radius=2, fill=ink[::-1])
    img[:bar_h] = np.asarray(pil)[:, :, ::-1]


def home_indicator(img: np.ndarray) -> None:
    h, w = img.shape[:2]
    bottom = img[-max(4, int(w * 0.03)):].reshape(-1, 3).mean(axis=0)
    ink = (20, 20, 20) if bottom.mean() > 128 else (235, 235, 235)
    bw, bh = int(w * 0.36), max(6, int(w * 0.013))
    x0, y0 = (w - bw) // 2, h - int(w * 0.03) - bh
    cv2.rectangle(img, (x0 + bh // 2, y0), (x0 + bw - bh // 2, y0 + bh), ink, -1, cv2.LINE_AA)
    cv2.circle(img, (x0 + bh // 2, y0 + bh // 2), bh // 2, ink, -1, cv2.LINE_AA)
    cv2.circle(img, (x0 + bw - bh // 2, y0 + bh // 2), bh // 2, ink, -1, cv2.LINE_AA)


def fit_to_screen(frame: np.ndarray, aspect: float, device: str) -> np.ndarray:
    """Fit a 9:16 app frame to the device's screen shape without scaling the UI.

    A taller screen gets extra rows above and below, filled with the colour
    the app already shows at its top and bottom edge (where the status bar and
    the home indicator live on a real phone)."""
    h, w = frame.shape[:2]
    target_h = int(round(w / aspect))
    if target_h <= h:
        return frame.copy()
    extra = target_h - h
    top_n = int(extra * 0.55)
    bot_n = extra - top_n
    top_col = np.median(frame[:6].reshape(-1, 3), axis=0)
    bot_col = np.median(frame[-6:].reshape(-1, 3), axis=0)
    out = np.empty((target_h, w, 3), np.uint8)
    out[:top_n] = top_col
    out[top_n:top_n + h] = frame
    out[top_n + h:] = bot_col
    return out


def doc_screen(aspect: float) -> np.ndarray:
    """A dim, generic document window for a laptop in the background."""
    w = 1600
    h = int(w / aspect)
    img = np.full((h, w, 3), (232, 230, 228), np.uint8)
    cv2.rectangle(img, (0, 0), (w, int(h * 0.07)), (245, 243, 241), -1)
    page_x0, page_x1 = int(w * 0.22), int(w * 0.78)
    cv2.rectangle(img, (page_x0, int(h * 0.11)), (page_x1, h), (255, 255, 255), -1)
    rng = np.random.default_rng(3)
    y = int(h * 0.17)
    cv2.rectangle(img, (page_x0 + 60, y), (page_x0 + 60 + int(w * 0.25), y + 22), (70, 70, 70), -1)
    y += 70
    while y < h - 30:
        ln = rng.uniform(0.55, 1.0) * (page_x1 - page_x0 - 120)
        cv2.rectangle(img, (page_x0 + 60, y), (page_x0 + 60 + int(ln), y + 11), (160, 160, 160), -1)
        y += 30 if rng.random() > 0.15 else 60
    return img


# ---------------------------------------------------------------- compositing
def green_score(img: np.ndarray) -> np.ndarray:
    f = img.astype(np.float32)
    return f[..., 1] - np.maximum(f[..., 0], f[..., 2])


RADIUS = {"modern": 0.105, "notch": 0.115, "home_button": 0.0}


def rounded_outline(quad: np.ndarray, aspect: float, radius: float, inset: float = -0.006) -> np.ndarray:
    """The screen's outline (rounded corners) mapped through the tracked quad."""
    w, h = 1.0, 1.0 / aspect
    r = radius * w
    pts = []
    if r <= 0:
        pts = [(0, 0), (w, 0), (w, h), (0, h)]
    else:
        for cx, cy, a0 in ((w - r, r, -90), (w - r, h - r, 0), (r, h - r, 90), (r, r, 180)):
            for t in np.linspace(a0, a0 + 90, 10):
                pts.append((cx + r * np.cos(np.radians(t)), cy + r * np.sin(np.radians(t))))
    pts = np.array(pts, np.float64)
    pts[:, 0] = inset + pts[:, 0] * (1 - 2 * inset)
    pts[:, 1] = inset * h + pts[:, 1] * (1 - 2 * inset)
    Hm = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.float32(quad))
    return cv2.perspectiveTransform(pts.reshape(-1, 1, 2).astype(np.float32), Hm).reshape(-1, 2)


def screen_alpha(crop: np.ndarray, quad: np.ndarray, aspect: float = 0.4615,
                 device: str = "modern", corner_marks: str = "dark") -> tuple[np.ndarray, np.ndarray, float]:
    """Alpha of the visible screen.

    The outer edge is geometry (the tracked quad with the device's rounded
    corners, anti-aliased at 4x), because the green key's edge carries the
    plate's 4:2:0 colour blocks and steps. The key only decides where
    something real sits on the glass: a finger or the notch, i.e. a
    non-green area that reaches the edge of the screen. Marks printed on the
    green never reach the edge, so they are simply covered.

    Returns (alpha, hard_green_mask, median_green_score)."""
    H, W = crop.shape[:2]
    SS = 4
    outline = rounded_outline(quad, aspect, RADIUS.get(device, 0.1))
    big = np.zeros((H * SS, W * SS), np.uint8)
    cv2.fillPoly(big, [np.round(outline * SS).astype(np.int32)], 255, cv2.LINE_AA)
    geo = cv2.resize(big, (W, H), interpolation=cv2.INTER_AREA).astype(np.float32) / 255

    gs = cv2.GaussianBlur(green_score(crop), (0, 0), 1.2)
    inside = geo > 0.5
    core = inside & (gs > 30)
    med = float(np.median(gs[core])) if core.sum() > 100 else 120.0
    lo, hi = 0.22 * med, 0.62 * med
    k = np.clip((gs - lo) / max(1.0, hi - lo), 0, 1).astype(np.float32)
    hard = inside & (k > 0.5)

    # occluders: not-green areas inside the screen that touch its edge
    unit = np.float32([[0, 0], [1, 0], [1, 1], [0, 1]])
    Hinv = cv2.getPerspectiveTransform(np.float32(quad), unit)

    def to_unit(p):
        return cv2.perspectiveTransform(p.reshape(-1, 1, 2).astype(np.float32), Hinv).reshape(-1, 2)

    # leave out a thin band along the edge (the outline is drawn a hair wide,
    # so that band is bezel everywhere and would join every finger into one)
    band = cv2.erode(inside.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    inner = cv2.erode(inside.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
    notgreen = (band & (k < 0.6)).astype(np.uint8)
    n, lab = cv2.connectedComponents(notgreen, connectivity=8)
    occl = np.zeros((H, W), np.uint8)
    if n > 1:
        edge_labels = np.unique(lab[band & ~inner])
        for i in edge_labels:
            if i == 0:
                continue
            comp = lab == i
            # a finger or the notch reaches well inside; the thin sliver of
            # bezel along the edge (the outline is drawn a hair wide) does not
            if (comp & inner).sum() < 40:
                continue
            # corner marks printed on some green screens reach the edge too;
            # they sit in a corner and are dark (or, per plate, any colour),
            # a finger holding the phone is neither
            ys, xs = np.nonzero(comp)
            u, v = to_unit(np.array([[xs.mean(), ys.mean()]]))[0]
            in_corner = min(u, 1 - u) < 0.22 and min(v, 1 - v) < 0.14
            if in_corner and (corner_marks == "any" or crop[comp].mean() < 75):
                continue
            occl[comp] = 255
    alpha = geo
    if occl.any():
        occl = cv2.dilate(occl, np.ones((9, 9), np.uint8))
        region = cv2.GaussianBlur(occl, (0, 0), 1.5).astype(np.float32) / 255
        alpha = geo * (1 - region * (1 - k))
    # the plate's bezel edge is slightly soft (720p source); match it
    alpha = cv2.GaussianBlur(alpha.astype(np.float32), (0, 0), 0.9)
    return alpha, hard, med


def shading_map(crop: np.ndarray, hard: np.ndarray, quad: np.ndarray, out_shape) -> np.ndarray:
    """How the plate lights the screen: a plane fitted to the green's brightness."""
    ys, xs = np.nonzero(hard)
    H, W = out_shape
    if len(xs) < 200:
        return np.ones((H, W), np.float32)
    step = max(1, len(xs) // 4000)
    xs, ys = xs[::step], ys[::step]
    g = crop[ys, xs, 1].astype(np.float64)
    A = np.stack([np.ones_like(xs), xs, ys], 1).astype(np.float64)
    coef, *_ = np.linalg.lstsq(A, g, rcond=None)
    yy, xx = np.mgrid[0:H, 0:W]
    plane = coef[0] + coef[1] * xx + coef[2] * yy
    m = g.mean()
    s = 1 + 0.6 * (plane / max(m, 1) - 1)          # keep 60 % of the falloff
    return np.clip(s, 0.82, 1.12).astype(np.float32)


def despill(img: np.ndarray, region: np.ndarray) -> np.ndarray:
    f = img.astype(np.float32)
    lim = np.maximum(f[..., 0], f[..., 2])
    g = np.where(region, np.minimum(f[..., 1], lim), f[..., 1])
    f[..., 1] = g
    return np.clip(f, 0, 255).astype(np.uint8)


def motion_blur(img: np.ndarray, vel: np.ndarray, shutter: float = 0.5) -> np.ndarray:
    L = float(np.linalg.norm(vel)) * shutter
    if L < 1.5:
        return img
    n = int(min(41, round(L))) | 1
    k = np.zeros((n, n), np.float32)
    c = n // 2
    d = vel / (np.linalg.norm(vel) + 1e-6)
    for t in np.linspace(-c, c, n * 3):
        x, y = int(round(c + d[0] * t)), int(round(c + d[1] * t))
        if 0 <= x < n and 0 <= y < n:
            k[y, x] = 1
    k /= k.sum()
    return cv2.filter2D(img, -1, k)


def sheen(shape, phase: float) -> np.ndarray:
    """A faint diagonal reflection band fixed to the room, not to the phone."""
    H, W = shape
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = (xx * 0.8 + yy * 0.6) / (W * 0.8 + H * 0.6) - phase
    band = np.exp(-((u - 0.35) / 0.12) ** 2) * 0.9 + np.exp(-((u - 0.62) / 0.05) ** 2) * 0.5
    return band.astype(np.float32)


def render(plate: str, clip_id: str, out: Path, clip_start: float = 0.0, start: float = 0.0,
           end: float | None = None, crop_x: float | None = None, debug: bool = False) -> dict:
    cfg = json.loads((HERE / "plates.json").read_text())["plates"][plate]
    trk = json.loads((HERE / "tracks" / f"{plate}.json").read_text())
    fps = trk["fps"]
    W, H = trk["size"]
    nfr = trk["frames"]
    f0 = int(round(start * fps))
    f1 = nfr if end is None else min(nfr, int(round(end * fps)))

    # fixed vertical crop around the phone's average position
    phone = np.array(trk["screens"]["phone"]["corners"])[f0:f1]
    cw = cfg.get("crop_width", 405)
    ch = cw * 16 / 9
    ch = min(ch, H)
    cw = ch * 9 / 16
    cx = phone[:, :, 0].mean() if crop_x is None else crop_x
    cy = phone[:, :, 1].mean() + 0.06 * ch
    y0 = float(np.clip(cy - ch / 2, 0, H - ch))
    S = OUT_W / cw
    # the crop either stays put or, for plates where the phone drifts a lot,
    # slowly reframes to follow it (a heavily smoothed pan, like an operator)
    follow = cfg.get("crop_follow_s")
    if follow and crop_x is None:
        track_x = np.array(trk["screens"]["phone"]["corners"])[:, :, 0].mean(axis=1)
        sm = cv2.GaussianBlur(track_x.reshape(-1, 1).astype(np.float64), (1, 0), sigmaX=0,
                              sigmaY=follow * fps, borderType=cv2.BORDER_REPLICATE).ravel()
        xs = np.clip(sm - cw / 2, 0, W - cw)
    else:
        xs = np.full(nfr, float(np.clip(cx - cw / 2, 0, W - cw)))
    x0 = float(xs[f0])

    clip = cv2.VideoCapture(str(CLIPS / f"{clip_id}.mp4"))
    clip_fps = clip.get(cv2.CAP_PROP_FPS) or 30
    clip_n = int(clip.get(cv2.CAP_PROP_FRAME_COUNT))
    clip_frames: dict[int, np.ndarray] = {}

    def clip_frame(i: int) -> np.ndarray:
        i = int(np.clip(i, 0, clip_n - 1))
        while i not in clip_frames:
            j = len(clip_frames)
            clip.set(cv2.CAP_PROP_POS_FRAMES, j) if j == 0 else None
            ok, fr = clip.read()
            if not ok:
                clip_frames[j] = clip_frames[j - 1]
            else:
                clip_frames[j] = fr
        return clip_frames[i]

    screens = []
    for s in cfg["screens"]:
        sc = dict(s)
        sc["corners"] = np.array(trk["screens"][s["name"]]["corners"])
        if s["content"] == "doc":
            sc["static"] = doc_screen(s.get("aspect", 1.6))
        screens.append(sc)

    cap = cv2.VideoCapture(str(ROOT / cfg["file"]))
    cap.set(cv2.CAP_PROP_POS_FRAMES, f0)
    out.parent.mkdir(parents=True, exist_ok=True)
    enc = subprocess.Popen([
        "ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{OUT_W}x{OUT_H}", "-r", str(fps), "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    rng = np.random.default_rng(7)
    SHEEN = sheen((OUT_H, OUT_W), 0.0)
    t0 = time.time()
    for fi in range(f0, f1):
        ok, frame = cap.read()
        if not ok:
            break
        x0 = float(xs[fi])
        M_crop = np.array([[S, 0, -x0 * S], [0, S, -y0 * S]], np.float32)
        crop = cv2.warpAffine(frame, M_crop, (OUT_W, OUT_H), flags=cv2.INTER_LANCZOS4,
                              borderMode=cv2.BORDER_REFLECT)
        result = crop.astype(np.float32)
        for sc in screens:
            q = (sc["corners"][fi] - [x0, y0]) * S
            if q[:, 0].max() < -50 or q[:, 0].min() > OUT_W + 50:
                continue
            # work inside the screen's bounding box (plus a margin) only
            bx0 = int(max(0, np.floor(q[:, 0].min()) - 30)); bx1 = int(min(OUT_W, np.ceil(q[:, 0].max()) + 30))
            by0 = int(max(0, np.floor(q[:, 1].min()) - 30)); by1 = int(min(OUT_H, np.ceil(q[:, 1].max()) + 30))
            if bx1 - bx0 < 8 or by1 - by0 < 8:
                continue
            qr = q - [bx0, by0]
            roi = crop[by0:by1, bx0:bx1]
            rh, rw = roi.shape[:2]
            alpha, hard, _ = screen_alpha(roi, qr, sc.get("aspect", 0.4615), sc.get("device", "modern"),
                                          sc.get("corner_marks", "dark"))
            # remove green light from the bezel and fingers (plate pixels only)
            ring = cv2.dilate((alpha > 0.02).astype(np.uint8), np.ones((25, 25), np.uint8)) > 0
            plate_roi = despill(roi, ring & (green_score(roi) > 0)).astype(np.float32)
            if sc["content"] == "clip":
                t = (fi - f0) / fps
                src = clip_frame(int(round((clip_start + t) * clip_fps)))
                src = fit_to_screen(src, sc.get("aspect", 0.4615), sc.get("device", "modern"))
                status_bar(src, sc.get("device", "modern"))
                if sc.get("device") in ("modern", "notch"):
                    home_indicator(src)
                gain, lift, sat = 0.94, 10.0, 0.94
            else:
                src = sc["static"].copy()
                gain, lift, sat = 0.55, 14.0, 0.8
            sh, sw = src.shape[:2]
            Hm = cv2.getPerspectiveTransform(
                np.float32([[0, 0], [sw, 0], [sw, sh], [0, sh]]), np.float32(qr))
            scale = cv2.norm(qr[1] - qr[0]) / sw
            if scale < 0.6:     # pre-shrink so small screens do not alias
                k = max(scale * 1.25, 0.05)
                src = cv2.resize(src, (max(8, int(sw * k)), max(8, int(sh * k))), interpolation=cv2.INTER_AREA)
                sh, sw = src.shape[:2]
                Hm = cv2.getPerspectiveTransform(
                    np.float32([[0, 0], [sw, 0], [sw, sh], [0, sh]]), np.float32(qr))
            warped = cv2.warpPerspective(src, Hm, (rw, rh), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
            if fi > 0:
                prev = (sc["corners"][fi - 1] - [float(xs[fi - 1]), y0]) * S
                warped = motion_blur(warped, (q - prev).mean(axis=0))
            w = warped.astype(np.float32)
            grey = w.mean(axis=2, keepdims=True)
            w = grey + (w - grey) * sat
            w = w * gain + lift
            w *= shading_map(roi, hard, qr, (rh, rw))[..., None]
            w += SHEEN[by0:by1, bx0:bx1, None] * (8.0 if sc["content"] == "clip" else 5.0)
            w = cv2.GaussianBlur(w, (0, 0), max(0.35, 0.6 * S / 3.0))
            a = alpha[..., None]
            result[by0:by1, bx0:bx1] = plate_roi * (1 - a) + w * a
        out_img = np.clip(result, 0, 255).astype(np.uint8)
        # one grain over the whole frame ties the layers together
        noise = rng.normal(0, 2.2, (OUT_H // 2, OUT_W // 2)).astype(np.float32)
        noise = cv2.resize(noise, (OUT_W, OUT_H), interpolation=cv2.INTER_LINEAR)
        out_img = np.clip(out_img.astype(np.float32) + noise[..., None], 0, 255).astype(np.uint8)
        if debug:
            for sc in screens:
                q = (sc["corners"][fi] - [x0, y0]) * S
                cv2.polylines(out_img, [np.round(q).astype(np.int32)], True, (0, 0, 255), 2)
        enc.stdin.write(out_img.tobytes())
    enc.stdin.close()
    enc.wait()
    elapsed = time.time() - t0
    frames = f1 - f0
    info = {"plate": plate, "clip": clip_id, "out": str(out), "frames": frames, "fps": fps,
            "seconds": round(frames / fps, 2), "render_s": round(elapsed, 1),
            "s_per_output_second": round(elapsed / (frames / fps), 2), "crop": [round(x0), round(y0), round(cw), round(ch)]}
    print(json.dumps(info))
    return info


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plate")
    ap.add_argument("clip")
    ap.add_argument("out", type=Path)
    ap.add_argument("--clip-start", type=float, default=0.0)
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float, default=None)
    ap.add_argument("--crop-x", type=float, default=None)
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    render(a.plate, a.clip, a.out, a.clip_start, a.start, a.end, a.crop_x, a.debug)


if __name__ == "__main__":
    main()
