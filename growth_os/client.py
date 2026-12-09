"""The optional HTTP calls to Growth OS. Standard library only.

Off by default: nothing is sent unless GROWTH_OS_URL and GROWTH_OS_TOKEN are both set. A call
never raises: it returns {"ok": bool, "status": int | None, "data": parsed JSON or None,
"error": a short reason or None}. The token goes in the Authorization header and nowhere else:
never in a URL, never in a message.

A Vercel preview sits behind Vercel's own sign-in (deployment protection), which answers every
request, API calls included, with a sign-in page. When GROWTH_OS_VERCEL_BYPASS holds the project's
"Protection Bypass for Automation" secret it is sent as the x-vercel-protection-bypass header, and
nowhere else: never in a URL, never in a message, never in a file. Unset, the request is exactly
what it was before the variable existed.

A redirect is never followed: Growth OS answers these calls itself, so a redirect means something
else answered (a sign-in page), and following it would carry the token to that other address. A
web page in place of JSON is a failure with a reason that says so, not an empty success.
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
BYPASS_VAR = "GROWTH_OS_VERCEL_BYPASS"
BYPASS_HEADER = "x-vercel-protection-bypass"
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


def bypass() -> str:
    """The Vercel protection bypass secret, or "" when the variable is not set."""
    return os.environ.get(BYPASS_VAR, "").strip()


def _hide(text: str, *secrets: str) -> str:
    for secret in secrets:
        if secret:
            text = text.replace(secret, "***")
    return text


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is an answer to report, never a place to send the token to."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _open(req, timeout: float):
    return urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout)


def _signin_reason(status: int, headers, raw: bytes, sent_bypass: bool) -> str | None:
    """Why this answer is a sign-in page or another site and not Growth OS, or None when it may
    be Growth OS (which answers these calls with JSON, or with nothing at all). A 5xx is left to
    the caller: it is retried and reported as before, whatever its body is."""
    def header(name: str) -> str:
        try:
            return str(headers.get(name) or "")
        except Exception:
            return ""
    if status >= 500:
        return None
    start = (raw or b"")[:4000].lstrip().lower()
    page = header("Content-Type").lower().startswith("text/html") or start.startswith((b"<!doctype", b"<html"))
    redirect = 300 <= status < 400
    if not page and not redirect:
        return None
    place = urllib.parse.urlsplit(header("Location")).hostname or ""
    # What Vercel's sign-in looks like. "Server: Vercel" alone is not a sign: Growth OS's own
    # answers carry it too when it is hosted there.
    vercel = ("_vercel_sso_nonce" in header("Set-Cookie") or place == "vercel.com" or place.endswith(".vercel.com")
              or b"vercel.com/sso-api" in start or b"vercel authentication" in start
              or (b"authentication required" in start and b"vercel" in start)
              or (status == 401 and page and header("Server").lower() == "vercel"))
    what = (f"a redirect ({status})" + (f" to {place}" if place else "")) if redirect else f"a web page ({status})"
    if vercel and sent_bypass:
        return (f"Vercel's sign-in answered, not Growth OS: {what}. {BYPASS_VAR} is set but was not accepted; "
                f"check that it is this project's current Protection Bypass for Automation secret")
    if vercel:
        return (f"Vercel's sign-in answered, not Growth OS: {what}. This address is behind Vercel's deployment "
                f"protection; set {BYPASS_VAR} to the project's Protection Bypass for Automation secret")
    return f"the answer was {what}, not JSON from Growth OS; check {URL_VAR}" + (
        "" if sent_bypass else f" (a Vercel preview also needs {BYPASS_VAR})")


def post_json(path: str, body, timeout: float = TIMEOUT, retries: int = RETRIES) -> dict:
    """POST one JSON body to {GROWTH_OS_URL}{path} with the bearer token. One retry on a network
    error or a 5xx answer. Never raises."""
    conf = settings()
    if conf is None:
        return {"ok": False, "status": None, "data": None, "error": "Growth OS is not configured"}
    secret = bypass()
    try:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers = {"Authorization": f"Bearer {conf['token']}", "Content-Type": "application/json",
                   "Accept": "application/json", "User-Agent": "VidGen"}
        if secret:
            headers[BYPASS_HEADER] = secret
        req = urllib.request.Request(conf["url"] + path, data=data, method="POST", headers=headers)
    except Exception as e:                      # a body that is not JSON, a broken address
        return {"ok": False, "status": None, "data": None,
                "error": _hide(f"could not build the request: {e}", conf["token"], secret)}
    error, status = "no answer", None
    for attempt in range(max(0, int(retries)) + 1):
        if attempt:
            time.sleep(RETRY_WAIT)
        try:
            with _open(req, timeout) as r:
                raw = r.read()
                status = r.status
                reason = _signin_reason(status, r.headers, raw, bool(secret))
            if reason:                           # a page where JSON belongs: nothing reached Growth OS
                return {"ok": False, "status": None, "data": None, "error": _hide(reason, conf["token"], secret)}
            try:
                parsed = json.loads(raw) if raw.strip() else None
            except ValueError:
                parsed = None
            return {"ok": True, "status": status, "data": parsed, "error": None}
        except urllib.error.HTTPError as e:
            status = e.code
            try:
                seen = e.read()[:4000]
            except Exception:
                seen = b""
            reason = _signin_reason(e.code, e.headers, seen, bool(secret))
            if reason:                           # not Growth OS's answer, so not its status either
                status, error = None, reason
                break
            text = seen[:300].decode("utf-8", "replace").strip()
            error = f"Growth OS answered {e.code}" + (f": {' '.join(text.split())[:200]}" if text else "")
            if e.code < 500:
                break                            # a 4xx will not get better by asking again
        except Exception as e:                   # URLError, a timeout, a dropped connection
            status = None
            error = f"could not reach Growth OS: {getattr(e, 'reason', None) or e.__class__.__name__}"
    return {"ok": False, "status": status, "data": None, "error": _hide(str(error), conf["token"], secret)}
