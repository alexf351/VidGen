#!/usr/bin/env python3
"""Track the green phone/laptop screens in a handheld plate.

Prototype for the handheld screen-replacement pilot. For every frame of a
plate it finds each green screen named in plates.json and fits a
perspective quad to it (four corners, sub-pixel). The result is written to
tools/handheld/tracks/<plate>.json, which composite.py reads.

How the quad is found:
  1. key the green (g - max(r, b) above a threshold),
  2. keep the green component nearest the screen's position in the previous
     frame (the plate's seed point on frame 0),
  3. take the convex hull, so fingers or tracking marks cutting into the
     screen do not bend it,
  4. get four rough corners with approxPolyDP, then refit each side as a
     straight line through the outline points on the hull in its middle
     70 % (this skips the rounded corners) and intersect neighbouring sides,
  5. smooth each corner over time with a centred Gaussian (no lag).

Usage: python tools/handheld/track.py [plate ...]   (default: every plate)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
KEY_HARD = 40          # g - max(r, b) above this counts as screen green


def green_score(frame: np.ndarray) -> np.ndarray:
    f = frame.astype(np.int16)
    return f[..., 1] - np.maximum(f[..., 0], f[..., 2])


def pick_component(mask: np.ndarray, point: tuple[float, float], min_area: int = 1500):
    n, labels, stats, cents = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    best, best_d = None, 1e18
    for i in range(1, n):
        if stats[i, cv2.CC_STAT_AREA] < min_area:
            continue
        ys, xs = np.nonzero(labels == i)
        d = np.min((xs - point[0]) ** 2 + (ys - point[1]) ** 2)
        if d < best_d:
            best, best_d = i, d
    if best is None:
        return None
    return labels == best


def order_corners(pts: np.ndarray) -> np.ndarray:
    """Order 4 points tl, tr, br, bl for a portrait-ish screen."""
    c = pts.mean(axis=0)
    ang = np.arctan2(pts[:, 1] - c[1], pts[:, 0] - c[0])
    pts = pts[np.argsort(ang)]          # clockwise from the left in image coords
    # start at the point with the smallest x + y (top-left)
    k = int(np.argmin(pts[:, 0] + pts[:, 1]))
    return np.roll(pts, -k, axis=0)


def rough_quad(hull: np.ndarray) -> np.ndarray | None:
    peri = cv2.arcLength(hull, True)
    for eps in np.linspace(0.01, 0.12, 40):
        ap = cv2.approxPolyDP(hull, eps * peri, True)
        if len(ap) == 4:
            return ap.reshape(4, 2).astype(np.float64)
        if len(ap) < 4:
            break
    # fall back to the minimum-area rectangle
    return cv2.boxPoints(cv2.minAreaRect(hull)).astype(np.float64)


def fit_line(points: np.ndarray):
    vx, vy, x0, y0 = cv2.fitLine(points.astype(np.float32), cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
    return np.array([x0, y0]), np.array([vx, vy])


def intersect(l1, l2):
    (p, r), (q, s) = l1, l2
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-9:
        return None
    t = ((q[0] - p[0]) * s[1] - (q[1] - p[1]) * s[0]) / den
    return p + t * r


def refine_quad(contour: np.ndarray, quad: np.ndarray) -> np.ndarray:
    pts = contour.reshape(-1, 2).astype(np.float64)
    lines = []
    for i in range(4):
        a, b = quad[i], quad[(i + 1) % 4]
        ab = b - a
        L = np.linalg.norm(ab)
        if L < 1:
            return quad
        u = ab / L
        rel = pts - a
        t = rel @ u
        d = np.abs(rel[:, 0] * u[1] - rel[:, 1] * u[0])
        sel = (t > 0.15 * L) & (t < 0.85 * L) & (d < max(3.0, 0.04 * L))
        if sel.sum() < 6:
            return quad
        lines.append(fit_line(pts[sel]))
    out = []
    for i in range(4):
        p = intersect(lines[i - 1], lines[i])
        if p is None:
            return quad
        out.append(p)
    out = np.array(out)
    # reject a refit that moved a corner a long way (bad side fit)
    if np.max(np.linalg.norm(out - quad, axis=1)) > 0.15 * np.sqrt(cv2.contourArea(quad.astype(np.float32))):
        return quad
    return out


def track_plate(name: str, cfg: dict) -> dict:
    cap = cv2.VideoCapture(str(ROOT / cfg["file"]))
    fps = cap.get(cv2.CAP_PROP_FPS)
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    screens = {s["name"]: {"points": [], "seed": s["seed"], "lost": 0} for s in cfg["screens"]}
    last = {k: tuple(v["seed"]) for k, v in screens.items()}
    n = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        gs = green_score(frame)
        hard = gs > KEY_HARD
        hard = cv2.morphologyEx(hard.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
        for sname, s in screens.items():
            comp = pick_component(hard, last[sname])
            if comp is None:
                s["points"].append(None)
                s["lost"] += 1
                continue
            cnts, _ = cv2.findContours(comp.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            cnt = max(cnts, key=cv2.contourArea)
            hull = cv2.convexHull(cnt)
            q = order_corners(rough_quad(hull))
            # the hull keeps only a couple of points per straight side, too few
            # to fit a line; use the outline points that lie on the hull
            # (this drops notches cut by fingers or the camera cut-out)
            cp = cnt.reshape(-1, 2).astype(np.float32)
            on_hull = np.array([abs(cv2.pointPolygonTest(hull, (float(x), float(y)), True)) < 1.5 for x, y in cp])
            q = order_corners(refine_quad(cp[on_hull], q))
            s["points"].append(q.tolist())
            last[sname] = tuple(q.mean(axis=0))
        n += 1
    cap.release()

    out = {"plate": name, "file": cfg["file"], "fps": fps, "size": [W, H], "frames": n, "screens": {}}
    for sname, s in screens.items():
        pts = s["points"]
        # fill gaps (lost frames) from the nearest tracked frame
        good = [i for i, p in enumerate(pts) if p is not None]
        if not good:
            raise SystemExit(f"{name}/{sname}: screen never found")
        arr = np.zeros((n, 4, 2))
        for i in range(n):
            j = min(good, key=lambda g: abs(g - i))
            arr[i] = pts[j]
        sm = cv2.GaussianBlur(arr.reshape(n, 8).astype(np.float64), (1, 0), sigmaX=0, sigmaY=1.2,
                              borderType=cv2.BORDER_REPLICATE) if n > 3 else arr.reshape(n, 8)
        sm = sm.reshape(n, 4, 2)
        jitter = float(np.mean(np.linalg.norm(arr - sm, axis=2)))
        w = np.linalg.norm(sm[:, 1] - sm[:, 0], axis=1).mean()
        h = np.linalg.norm(sm[:, 3] - sm[:, 0], axis=1).mean()
        out["screens"][sname] = {
            "corners": np.round(sm, 2).tolist(),
            "lost_frames": s["lost"],
            "mean_jitter_px": round(jitter, 3),
            "aspect_w_over_h": round(float(w / h), 4),
        }
        print(f"{name}/{sname}: {n} frames, lost {s['lost']}, jitter {jitter:.2f}px, aspect {w / h:.3f}")
    return out


def main(argv: list[str]) -> None:
    cfg = json.loads((HERE / "plates.json").read_text())["plates"]
    names = argv or list(cfg)
    (HERE / "tracks").mkdir(exist_ok=True)
    for name in names:
        data = track_plate(name, cfg[name])
        (HERE / "tracks" / f"{name}.json").write_text(json.dumps(data, separators=(",", ":")))


if __name__ == "__main__":
    main(sys.argv[1:])
