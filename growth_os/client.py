"""The optional HTTP calls to Growth OS. Standard library only.

Off by default: nothing is sent unless GROWTH_OS_URL and GROWTH_OS_TOKEN are both set. A call
never raises: it returns {"ok": bool, "status": int | None, "data": parsed JSON or None,
"error": a short reason or None}. The token goes in the Authorization header and nowhere else:
never in a URL, never in a message.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

URL_VAR = "GROWTH_OS_URL"
TOKEN_VAR = "GROWTH_OS_TOKEN"
TIMEOUT = 10.0            # seconds, per try
RETRIES = 1               # one more try after a network error or a 5xx
RETRY_WAIT = 0.5          # seconds between the two tries


def settings() -> dict | None:
    """{"url", "token"} when both variables are set to something usable, else None."""
    url = os.environ.get(URL_VAR, "").strip().rstrip("/")
    token = os.environ.get(TOKEN_VAR, "").strip()
    if not url or not token:
        return None
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        return None
    return {"url": url, "token": token}


def configured() -> bool:
    return settings() is not None


def is_loopback(url: str | None = None) -> bool:
    """True when the Growth OS address is this computer (a test server), not the hosted site."""
    url = url if url is not None else os.environ.get(URL_VAR, "")
    host = (urllib.parse.urlsplit(url.strip()).hostname or "").lower()
    return host in ("127.0.0.1", "localhost", "::1")


def _hide(text: str, token: str) -> str:
    return text.replace(token, "***") if token else text


def post_json(path: str, body, timeout: float = TIMEOUT, retries: int = RETRIES) -> dict:
    """POST one JSON body to {GROWTH_OS_URL}{path} with the bearer token. One retry on a network
    error or a 5xx answer. Never raises."""
    conf = settings()
    if conf is None:
        return {"ok": False, "status": None, "data": None, "error": "Growth OS is not configured"}
    try:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(conf["url"] + path, data=data, method="POST", headers={
            "Authorization": f"Bearer {conf['token']}", "Content-Type": "application/json",
            "Accept": "application/json", "User-Agent": "VidGen"})
    except Exception as e:                      # a body that is not JSON, a broken address
        return {"ok": False, "status": None, "data": None, "error": _hide(f"could not build the request: {e}", conf["token"])}
    error, status = "no answer", None
    for attempt in range(max(0, int(retries)) + 1):
        if attempt:
            time.sleep(RETRY_WAIT)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                status = r.status
            try:
                parsed = json.loads(raw) if raw.strip() else None
            except ValueError:
                parsed = None
            return {"ok": True, "status": status, "data": parsed, "error": None}
        except urllib.error.HTTPError as e:
            status = e.code
            try:
                text = e.read()[:300].decode("utf-8", "replace").strip()
            except Exception:
                text = ""
            error = f"Growth OS answered {e.code}" + (f": {' '.join(text.split())[:200]}" if text else "")
            if e.code < 500:
                break                            # a 4xx will not get better by asking again
        except Exception as e:                   # URLError, a timeout, a dropped connection
            status = None
            error = f"could not reach Growth OS: {getattr(e, 'reason', None) or e.__class__.__name__}"
    return {"ok": False, "status": status, "data": None, "error": _hide(str(error), conf["token"])}
