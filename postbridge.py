"""Post Bridge: send a finished video to TikTok, Instagram, YouTube and the rest (post-bridge.com).

The flow is the public REST API's (api.post-bridge.com/openapi.json): list the connected
accounts, ask for an upload URL, PUT the mp4 to it, then create the post with the media id,
the accounts, a caption and the per-platform settings (a TikTok draft instead of a post, a
YouTube title, a time to go out). The key goes in POSTBRIDGE_API_KEY (.env) or
keys: {postbridge: "..."} in config.local.yaml, and only in the Authorization header.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from common import StepError

BASE = "https://api.post-bridge.com/v1"
KEY_VAR = "POSTBRIDGE_API_KEY"
TIMEOUT = 60
UPLOAD_TIMEOUT = 600
CAPTION_MAX = 2200            # TikTok and Instagram; the shortest of the video platforms
YT_TITLE_MAX = 100
VIDEO_MAX_BYTES = 500 * 1024 * 1024
_ACCOUNTS: dict = {"at": 0.0, "data": None}
ACCOUNTS_TTL = 300


def have_key() -> bool:
    return bool(os.environ.get(KEY_VAR, "").strip())


def _call(method: str, path: str, body: dict | None = None, params: dict | None = None, tries: int = 4) -> dict:
    key = os.environ.get(KEY_VAR, "").strip()
    if not key:
        raise StepError("Post Bridge needs its API key: add  POSTBRIDGE_API_KEY=...  to .env (or postbridge: under "
                        "keys: in config.local.yaml), then restart VidGen")
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {key}", "Accept": "application/json", "User-Agent": "VidGen",
        **({"Content-Type": "application/json"} if data is not None else {})})
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                raw = r.read()
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as e:
            text = e.read()[:3000].decode("utf-8", "replace")
            if e.code in (429, 500, 502, 503, 504) and attempt + 1 < tries:
                time.sleep(min(30.0, 1.5 * (attempt + 1) * (2 if e.code == 429 else 1)))
                continue
            raise StepError(f"Post Bridge answered {e.code} for {method} {path}: {_why(text)}"
                            + (" (check POSTBRIDGE_API_KEY)" if e.code in (401, 403) else "")) from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if attempt + 1 < tries:
                time.sleep(2 * (attempt + 1))
                continue
            raise StepError(f"could not reach Post Bridge ({path}): {e}") from None
    raise StepError(f"Post Bridge kept saying wait ({path}); try again in a minute")


def _why(text: str) -> str:
    try:
        data = json.loads(text)
    except ValueError:
        return text.strip()[:300] or "no reason given"
    err = data.get("error") if isinstance(data, dict) else None
    if isinstance(err, list):
        return "; ".join(str(x.get("message", x)) if isinstance(x, dict) else str(x) for x in err)[:500]
    if isinstance(err, dict):
        return str(err.get("message") or err)[:500]
    return str(err or data.get("message") or data)[:500]


def accounts(refresh: bool = False) -> list[dict]:
    """Every connected account: [{id, platform, username, needs_reconnect, workspace}]."""
    if not refresh and _ACCOUNTS["data"] is not None and time.time() - _ACCOUNTS["at"] < ACCOUNTS_TTL:
        return _ACCOUNTS["data"]
    out, offset = [], 0
    for _ in range(20):
        page = _call("GET", "/social-accounts", params={"offset": offset, "limit": 100})
        rows = page.get("data") or []
        for a in rows:
            if isinstance(a, dict) and isinstance(a.get("id"), (int, float)):
                out.append({"id": int(a["id"]), "platform": str(a.get("platform") or ""), "username": str(a.get("username") or ""),
                            "needs_reconnect": bool(a.get("needs_reconnect")), "workspace": str(a.get("workspace_name") or "")})
        meta = page.get("meta") or {}
        if not meta.get("next") or not rows:
            break
        offset += len(rows)
    out.sort(key=lambda a: (a["platform"], a["username"].lower()))
    _ACCOUNTS.update(at=time.time(), data=out)
    return out


def upload(path: Path, log=print) -> str:
    """Upload one video; returns its media id."""
    path = Path(path)
    size = path.stat().st_size
    if size <= 0 or size > VIDEO_MAX_BYTES:
        raise StepError(f"{path.name} is {size / 1e6:.0f} MB; Post Bridge takes up to 500 MB")
    mime = "video/quicktime" if path.suffix.lower() == ".mov" else "video/mp4"
    made = _call("POST", "/media/create-upload-url", {"name": path.name, "mime_type": mime, "size_bytes": size})
    media_id, url = made.get("media_id"), made.get("upload_url")
    if not media_id or not isinstance(url, str) or not url.startswith("https://"):
        raise StepError("Post Bridge did not give an upload address")
    log(f"[post] uploading {path.name} ({size / 1e6:.1f} MB)...")
    req = urllib.request.Request(url, data=path.read_bytes(), method="PUT",
                                 headers={"Content-Type": mime, "Content-Length": str(size)})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=UPLOAD_TIMEOUT) as r:
                if r.status // 100 != 2:
                    raise StepError(f"the upload answered {r.status}")
            return str(media_id)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if attempt == 2:
                raise StepError(f"the upload to Post Bridge failed: {e}") from None
            time.sleep(3 * (attempt + 1))
    return str(media_id)


def iso_utc(value: str | None) -> str | None:
    """A time to post, as ISO 8601 in UTC; None posts now. It must be in the future."""
    if not value:
        return None
    try:
        t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        raise StepError(f"{value!r} is not a date and time") from None
    if t.tzinfo is None:
        raise StepError("the time to post needs its time zone")
    t = t.astimezone(timezone.utc)
    if t.timestamp() < time.time() + 60:
        raise StepError("the time to post is in the past; pick a later one, or post now")
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def post_settings(choice: dict, accounts_by_id: dict[int, dict]) -> dict:
    """The request body for POST /posts from what was picked on the page (no media yet)."""
    caption = str(choice.get("caption") or "").strip()
    if not caption:
        raise StepError("write a caption")
    if len(caption) > CAPTION_MAX:
        raise StepError(f"the caption is {len(caption)} characters; TikTok and Instagram take {CAPTION_MAX}")
    ids = []
    for x in choice.get("accounts") or []:
        if isinstance(x, bool) or not isinstance(x, (int, float)) or int(x) not in accounts_by_id:
            raise StepError(f"{x!r} is not one of your connected accounts")
        if accounts_by_id[int(x)]["needs_reconnect"]:
            raise StepError(f"{accounts_by_id[int(x)]['username']} on {accounts_by_id[int(x)]['platform']} needs reconnecting in Post Bridge first")
        ids.append(int(x))
    if not ids:
        raise StepError("pick at least one account")
    platforms = {accounts_by_id[i]["platform"] for i in ids}
    conf: dict = {}
    if "tiktok" in platforms:
        tt = {"draft": bool(choice.get("tiktok_draft", True))}
        if choice.get("ai_label"):
            tt["is_aigc"] = True
        conf["tiktok"] = tt
    if "youtube" in platforms:
        title = " ".join(str(choice.get("youtube_title") or caption.split("\n")[0]).split())[:YT_TITLE_MAX]
        conf["youtube"] = {"title": title, **({"contains_synthetic_media": True} if choice.get("ai_label") else {})}
    if "instagram" in platforms and choice.get("ai_label"):
        conf["instagram"] = {"is_ai_generated": True}
    body = {"caption": caption, "social_accounts": ids, "platform_configurations": conf}
    when = iso_utc(choice.get("scheduled_at"))
    if when:
        body["scheduled_at"] = when
    return body


def publish(video: Path, choice: dict, log=print) -> dict:
    """Upload the video and create the post. Returns {id, status, scheduled_at, dashboard_url, warnings}."""
    accs = {a["id"]: a for a in accounts(refresh=True)}
    body = post_settings(choice, accs)                 # checked before anything is uploaded
    body["media"] = [upload(video, log=log)]
    where = ", ".join(f"{accs[i]['platform']} @{accs[i]['username']}" for i in body["social_accounts"])
    log(f"[post] sending to {where}" + (f", going out {body['scheduled_at']}" if body.get("scheduled_at") else ""))
    post = _call("POST", "/posts", body)
    if not post.get("id"):
        raise StepError("Post Bridge did not return the post")
    return {"id": str(post["id"]), "status": str(post.get("status") or ""), "scheduled_at": post.get("scheduled_at"),
            "dashboard_url": post.get("dashboard_url"), "warnings": post.get("warnings") or [],
            "accounts": [{"id": i, "platform": accs[i]["platform"], "username": accs[i]["username"]} for i in body["social_accounts"]],
            "tiktok_draft": bool((body["platform_configurations"].get("tiktok") or {}).get("draft")),
            "at": time.strftime("%Y-%m-%d %H:%M:%S")}


def status(post_id: str) -> dict:
    """The post's state now, and each account's result once it has gone out."""
    if not re.match(r"^[A-Za-z0-9_-]{1,80}$", str(post_id)):
        raise StepError(f"{post_id!r} is not a post id")
    post = _call("GET", f"/posts/{post_id}")
    results = _call("GET", "/post-results", params={"post_id": post_id, "limit": 50}).get("data") or []
    return {"id": str(post_id), "status": str(post.get("status") or ""), "scheduled_at": post.get("scheduled_at"),
            "dashboard_url": post.get("dashboard_url"),
            "results": [{"account": r.get("social_account_id"), "success": bool(r.get("success")), "error": r.get("error"),
                         "url": ((r.get("platform_data") or {}).get("url"))} for r in results if isinstance(r, dict)]}
