"""VolumeReel: a library of short silent reaction clips of AI personas (volumereel.com/docs).

The API is small: list the personas, list or search the reactions (by persona and emotion),
and download one as a 1080x1920 mp4 with no sound. A key comes with the licence; put it in
config.local.yaml as  keys: {volumereel: "vrk_live_..."}  (or VOLUMEREEL_API_KEY). It goes in
the Authorization header and nowhere else: never in a URL, never in a log.

Everything that comes back is kept on disk under the output folder (_volumereel/): a clip
used in a video is downloaded once, and the posters the UI shows are fetched once each. The
library allows 30 downloads and 120 calls a minute per key; a 429 waits as long as it asks.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from common import StepError, runs_dir

BASE = "https://volumereel.com/api/v1"
KEY_VAR = "VOLUMEREEL_API_KEY"
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,80}$")
PERSONA_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,40}$")
TIMEOUT = 60
LIST_MAX = 100
_PERSONAS: dict = {"at": 0.0, "data": None}
PERSONAS_TTL = 600            # seconds the persona list is trusted before it is asked again


def root() -> Path:
    return runs_dir() / "_volumereel"


def have_key() -> bool:
    return bool(os.environ.get(KEY_VAR, "").strip())


def _request(path: str, params: dict | None = None, tries: int = 4) -> tuple[bytes, str]:
    """GET one API path. Returns (body, content type). Raises StepError with the API's own
    message on a 4xx/5xx; waits and tries again on 429."""
    key = os.environ.get(KEY_VAR, "").strip()
    if not key:
        raise StepError("VolumeReel needs its key: add  volumereel: \"vrk_live_...\"  under keys: in "
                        "config.local.yaml (or set VOLUMEREEL_API_KEY), then restart VidGen")
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")})
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}", "Accept": "application/json",
                                               "User-Agent": "VidGen"})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return r.read(), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            body = e.read()[:2000]
            if e.code in (500, 502, 503, 504) and attempt + 1 < tries:
                time.sleep(1.5 * (attempt + 1))         # their server stumbles now and then; the same call works again
                continue
            if e.code == 429 and attempt + 1 < tries:
                wait = e.headers.get("Retry-After", "5")
                time.sleep(min(60.0, max(1.0, float(wait) if wait.replace(".", "", 1).isdigit() else 5.0)))
                continue
            try:
                err = json.loads(body).get("error") or {}
                msg = f"{err.get('code', e.code)}: {err.get('message', '')}".strip(": ")
            except (ValueError, AttributeError):
                msg = str(e.code)
            hint = {401: " (check the key in config.local.yaml)", 403: " (is the licence still active?)"}.get(e.code, "")
            raise StepError(f"VolumeReel answered {e.code} for {path}: {msg}{hint}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if attempt + 1 < tries:
                time.sleep(2 * (attempt + 1))
                continue
            raise StepError(f"could not reach VolumeReel ({path}): {e}") from None
    raise StepError(f"VolumeReel kept saying wait ({path}); try again in a minute")


def _json(path: str, params: dict | None = None) -> dict:
    body, _ = _request(path, params)
    try:
        return json.loads(body)
    except ValueError:
        raise StepError(f"VolumeReel sent something that is not JSON for {path}") from None


def personas(refresh: bool = False) -> list[dict]:
    """[{slug, name, count, emotions}] for every face in the library."""
    if not refresh and _PERSONAS["data"] is not None and time.time() - _PERSONAS["at"] < PERSONAS_TTL:
        return _PERSONAS["data"]
    data = _json("/personas").get("data") or []
    out = [{"slug": str(p.get("slug") or ""), "name": str(p.get("name") or p.get("slug") or ""),
            "count": int(p.get("count") or 0), "emotions": [str(x) for x in (p.get("emotions") or [])]}
           for p in data if isinstance(p, dict) and PERSONA_RE.match(str(p.get("slug") or ""))]
    _PERSONAS.update(at=time.time(), data=out)
    return out


_SAMPLES: dict[str, str] = {}


def sample(persona: str) -> str:
    """One clip id of a persona to show as her face (a happy one when she has it), remembered."""
    if persona not in _SAMPLES:
        page = reactions(persona, "Happy", limit=1)
        if not page["items"]:
            page = reactions(persona, "", limit=1)
        _SAMPLES[persona] = page["items"][0]["id"] if page["items"] else ""
    return _SAMPLES[persona]


def reactions(persona: str = "", emotion: str = "", limit: int = 30, offset: int = 0) -> dict:
    """One page of reactions: {items: [{id, persona, emotion, seconds}], total, has_more, offset}."""
    if persona and not PERSONA_RE.match(persona):
        raise StepError(f"{persona!r} is not a persona name")
    limit = max(1, min(LIST_MAX, int(limit)))
    data = _json("/reactions", {"persona": persona, "emotion": emotion, "limit": limit, "offset": max(0, int(offset))})
    items = [{"id": str(x.get("id")), "persona": str(x.get("persona") or ""), "emotion": str(x.get("emotion") or ""),
              "seconds": float(x.get("seconds") or 0)}
             for x in (data.get("data") or []) if isinstance(x, dict) and ID_RE.match(str(x.get("id") or ""))]
    return {"items": items, "total": int(data.get("total") or 0), "has_more": bool(data.get("has_more")),
            "offset": int(data.get("offset") or 0), "limit": limit}


def _check_id(clip_id: str) -> str:
    if not isinstance(clip_id, str) or not ID_RE.match(clip_id):
        raise StepError(f"{clip_id!r} is not a VolumeReel clip id")
    return clip_id


def _cached(kind: str, clip_id: str, ext: str, fetch_path: str) -> Path:
    dest = root() / kind / f"{_check_id(clip_id)}.{ext}"
    if dest.is_file() and dest.stat().st_size > 0:
        return dest
    body, ctype = _request(fetch_path)
    if not body or "json" in ctype:
        raise StepError(f"VolumeReel sent no file for {clip_id} ({kind})")
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    part.write_bytes(body)
    part.replace(dest)
    return dest


def clip(clip_id: str) -> Path:
    """The full 1080x1920 mp4 of a reaction, downloaded once."""
    return _cached("clips", clip_id, "mp4", f"/reactions/{_check_id(clip_id)}/download")


def poster(clip_id: str) -> Path:
    """A reaction's still picture (540x960), fetched once."""
    return _cached("posters", clip_id, "jpg", f"/reactions/{_check_id(clip_id)}/poster")


def preview(clip_id: str) -> Path:
    """A reaction's small silent preview (540x960 mp4), fetched once."""
    return _cached("previews", clip_id, "mp4", f"/reactions/{_check_id(clip_id)}/preview")
