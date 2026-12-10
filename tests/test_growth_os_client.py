"""The HTTP client every Growth OS tool shares (growth_os/client.py): the optional Vercel
protection bypass header, and what happens when a sign-in page answers in place of Growth OS.

The stand-in here imitates a Vercel preview behind Vercel Authentication. It is an imitation
on this computer, not Vercel: a 401 with an HTML page, or a redirect to a sign-in address,
unless the request carries the right x-vercel-protection-bypass header."""
from __future__ import annotations

import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from conftest import ROOT, write_json

from growth_os import client

SECRET = "bypass-SECRETVALUE-0123456789"
TOKEN = "gos_test_token_SECRETVALUE"
SIGN_IN = ("<!doctype html><html lang=en><head><title>Authentication Required</title></head><body>"
           "<a href=\"https://vercel.com/sso-api?url=x\">Log in to Vercel</a></body></html>").encode()


class Site:
    """One address. `answer(request) -> (status, headers, body bytes)`; every request is kept raw."""

    def __init__(self, answer):
        self.raw: list[bytes] = []
        self.requests: list[dict] = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def handle_any(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                head = self.raw_requestline + b"".join(f"{k}: {v}\r\n".encode() for k, v in self.headers.items())
                outer.raw.append(head + b"\r\n" + body)
                request = {"method": self.command, "path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()},
                           "body": body}
                outer.requests.append(request)
                status, headers, data = answer(request)
                self.send_response(status)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = handle_any

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def as_json(data, status: int = 200):
    return status, {"Content-Type": "application/json"}, b"" if data is None else json.dumps(data).encode()


@pytest.fixture
def sites(monkeypatch):
    monkeypatch.setattr(client, "RETRY_WAIT", 0.0)
    made: list[Site] = []

    def make(answer) -> Site:
        made.append(Site(answer))
        return made[-1]
    yield make
    for site in made:
        site.close()


def protected(mode: str, behind, sign_in_url: str = "https://vercel.com/sso-api?url=x"):
    """A preview behind the sign-in: `behind` answers only a request with the right header."""
    def answer(request):
        if request["headers"].get("x-vercel-protection-bypass") == SECRET:
            return behind(request)
        if mode == "redirect":
            return 302, {"Location": sign_in_url, "Server": "Vercel"}, b""
        return 401, {"Content-Type": "text/html; charset=utf-8", "Server": "Vercel",
                     "Set-Cookie": "_vercel_sso_nonce=abc; Path=/; HttpOnly"}, SIGN_IN
    return answer


def connect(monkeypatch, site: Site, bypass: str | None = None):
    monkeypatch.setenv("GROWTH_OS_URL", site.url)
    monkeypatch.setenv("GROWTH_OS_TOKEN", TOKEN)
    if bypass is None:
        monkeypatch.delenv("GROWTH_OS_VERCEL_BYPASS", raising=False)
    else:
        monkeypatch.setenv("GROWTH_OS_VERCEL_BYPASS", bypass)


# ---------------------------------------------------------------- the header ----

def test_unset_the_request_is_what_it_always_was(sites, monkeypatch):
    site = sites(lambda r: as_json({"status": "created"}))
    connect(monkeypatch, site)
    body = {"worker": "vidgen-worker", "capabilities": ["ugc", "story"], "note": "é"}
    assert client.post_json("/api/v1/render-jobs/claim", body)["ok"]
    sent = site.requests[0]
    assert sent["method"] == "POST" and sent["path"] == "/api/v1/render-jobs/claim"
    assert sent["headers"] == {
        "accept-encoding": "identity", "content-length": str(len(sent["body"])), "host": site.url.split("//")[1],
        "authorization": f"Bearer {TOKEN}", "content-type": "application/json", "accept": "application/json",
        "user-agent": "VidGen", "connection": "close"}
    assert sent["body"] == json.dumps(body, ensure_ascii=False).encode("utf-8")
    for blank in ("", "   "):                               # set to nothing is the same as unset
        monkeypatch.setenv("GROWTH_OS_VERCEL_BYPASS", blank)
        client.post_json("/api/v1/render-jobs/claim", body)
        assert site.raw[-1] == site.raw[0]


def test_set_one_header_is_added_and_nothing_else_changes(sites, monkeypatch):
    site = sites(lambda r: as_json({"status": "created"}))
    connect(monkeypatch, site)
    client.post_json("/api/v1/productions", {"production_id": "vidgen-ugc-abc"})
    monkeypatch.setenv("GROWTH_OS_VERCEL_BYPASS", f"  {SECRET}\n")
    result = client.post_json("/api/v1/productions", {"production_id": "vidgen-ugc-abc"})
    assert result["ok"] and result["data"] == {"status": "created"}
    without, with_it = site.raw
    assert site.requests[1]["headers"]["x-vercel-protection-bypass"] == SECRET      # trimmed, in a header
    lines = with_it.split(b"\r\n")
    added = [line for line in lines if line.lower().startswith(b"x-vercel-protection-bypass:")]
    assert len(added) == 1
    lines.remove(added[0])
    assert b"\r\n".join(lines) == without                    # take the one line away: byte for byte the old request
    assert SECRET.encode() not in without and SECRET not in site.requests[1]["path"]


def test_the_secret_is_never_in_a_message(sites, monkeypatch, capsys):
    # a server that repeats what it was sent, the worst case for a secret
    site = sites(lambda r: (400, {"Content-Type": "application/json"},
                            json.dumps({"error": "bad", "echo": r["headers"].get("x-vercel-protection-bypass"),
                                        "auth": r["headers"].get("authorization")}).encode()))
    connect(monkeypatch, site, SECRET)
    result = client.post_json("/api/v1/productions", {})
    assert result["ok"] is False and result["status"] == 400
    assert SECRET not in json.dumps(result) and TOKEN not in json.dumps(result) and "***" in result["error"]
    out = capsys.readouterr()
    assert SECRET not in out.out + out.err


# ------------------------------------------------------------ the sign-in page ----

@pytest.mark.parametrize("mode", ["page", "redirect"])
def test_a_sign_in_page_is_a_clear_failure(sites, monkeypatch, mode):
    site = sites(protected(mode, lambda r: as_json({"status": "created"})))
    connect(monkeypatch, site)
    result = client.post_json("/api/v1/render-jobs/claim", {"worker": "w", "capabilities": ["ugc"]})
    assert result["ok"] is False and result["data"] is None
    assert result["status"] is None                          # nothing reached Growth OS, so it has no status
    assert "Vercel's sign-in answered, not Growth OS" in result["error"]
    assert "GROWTH_OS_VERCEL_BYPASS" in result["error"] and "Protection Bypass for Automation" in result["error"]
    assert "<" not in result["error"] and TOKEN not in result["error"]
    assert len(site.requests) == 1                           # asked once: a sign-in page does not get better


def test_a_redirect_is_never_followed_so_the_token_stays_here(sites, monkeypatch):
    elsewhere = sites(lambda r: (200, {"Content-Type": "text/html"}, SIGN_IN))
    site = sites(protected("redirect", lambda r: as_json({}), sign_in_url=elsewhere.url + "/sso-api"))
    connect(monkeypatch, site, "not-the-secret")
    result = client.post_json("/api/v1/assets/import", {"assets": []})
    assert result["ok"] is False
    assert elsewhere.requests == []                          # before: a GET with the bearer token went there
    assert "a redirect (302) to 127.0.0.1" in result["error"] and "not-the-secret" not in result["error"]


def test_with_the_secret_the_request_goes_through(sites, monkeypatch):
    site = sites(protected("page", lambda r: as_json({"job": None})))
    connect(monkeypatch, site, SECRET)
    result = client.post_json("/api/v1/render-jobs/claim", {"worker": "w", "capabilities": ["ugc"]})
    assert result == {"ok": True, "status": 200, "data": {"job": None}, "error": None}


def test_a_wrong_secret_says_it_was_not_accepted(sites, monkeypatch):
    site = sites(protected("page", lambda r: as_json({})))
    connect(monkeypatch, site, "an-old-secret")
    result = client.post_json("/api/v1/render-jobs/claim", {})
    assert result["ok"] is False and "is set but was not accepted" in result["error"]
    assert "an-old-secret" not in result["error"]


def test_a_page_with_status_200_is_not_a_success(sites, monkeypatch):
    site = sites(lambda r: (200, {"Content-Type": "text/html; charset=utf-8"}, b"<!DOCTYPE html><html><body>Sign in</body></html>"))
    connect(monkeypatch, site)
    result = client.post_json("/api/v1/render-jobs/claim", {})
    assert result["ok"] is False and result["status"] is None
    assert "a web page (200), not JSON from Growth OS" in result["error"] and "GROWTH_OS_URL" in result["error"]


def test_growth_os_own_answers_are_reported_as_before(sites, monkeypatch):
    answers = [as_json({"error": "unauthorized", "reason": "token_revoked"}, 401), as_json(None, 204),
               (200, {"Content-Type": "application/json", "Server": "Vercel", "x-vercel-id": "fra1::abc"}, b'{"status":"ok"}'),
               (502, {"Content-Type": "text/html"}, b"<html>Bad gateway</html>"),
               (502, {"Content-Type": "text/html"}, b"<html>Bad gateway</html>")]
    site = sites(lambda r: answers.pop(0))
    connect(monkeypatch, site)
    refused = client.post_json("/api/v1/render-jobs/claim", {})
    assert refused["status"] == 401 and refused["error"] == 'Growth OS answered 401: {"error": "unauthorized", "reason": "token_revoked"}'
    assert client.post_json("/api/v1/render-jobs/claim", {}) == {"ok": True, "status": 204, "data": None, "error": None}
    assert client.post_json("/api/v1/render-jobs/claim", {})["data"] == {"status": "ok"}     # hosted on Vercel: still JSON
    down = client.post_json("/api/v1/render-jobs/claim", {})
    assert down["status"] == 502 and down["error"].startswith("Growth OS answered 502")       # a 5xx: retried, as before
    assert len(site.requests) == 5


# ------------------------------------------------------------------ the tools ----

@pytest.fixture
def worker(monkeypatch, outdir):
    spec = importlib.util.spec_from_file_location("growth_os_worker", ROOT / "tools" / "growth_os_worker.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "load_env", lambda: None)
    return mod


@pytest.mark.parametrize("mode", ["page", "redirect"])
def test_the_worker_does_not_mistake_a_sign_in_page_for_an_empty_queue(worker, sites, monkeypatch, capsys, mode):
    site = sites(protected(mode, lambda r: as_json(None, 204)))
    connect(monkeypatch, site)
    monkeypatch.setenv("GROWTH_OS_WORKER_ENABLED", "1")
    assert worker.main(["--once"]) == 2                      # 2: Growth OS could not be reached
    out = capsys.readouterr()
    assert "no job is waiting" not in out.out
    assert "Vercel's sign-in answered, not Growth OS" in out.err and "GROWTH_OS_VERCEL_BYPASS" in out.err
    monkeypatch.setenv("GROWTH_OS_VERCEL_BYPASS", SECRET)
    assert worker.main(["--once"]) == 0
    assert "no job is waiting" in capsys.readouterr().out


def test_a_report_that_met_the_sign_in_page_is_kept_and_sent_again(worker, sites, monkeypatch, outdir, capsys):
    seen: list[dict] = []

    def growth_os(request):
        seen.append(json.loads(request["body"]))
        return as_json(None, 204) if request["path"].endswith("/claim") else as_json({"status": "ok"})
    site = sites(protected("page", growth_os))
    connect(monkeypatch, site)                               # the secret is missing when the report is due
    monkeypatch.setenv("GROWTH_OS_WORKER_ENABLED", "1")
    write_json(outdir / "_growth_os" / "worker_jobs.json",
               {"job_7": {"status": "failed", "code": "render_failed", "message": "ffmpeg failed", "reported": False}})
    assert worker.main(["--once"]) == 2
    assert worker.ledger()["job_7"]["reported"] is False     # not "rejected": Growth OS never saw it
    capsys.readouterr()
    monkeypatch.setenv("GROWTH_OS_VERCEL_BYPASS", SECRET)
    assert worker.main(["--once"]) == 0
    assert worker.ledger()["job_7"]["reported"] is True
    assert [b.get("status") for b in seen if "status" in b] == ["failed"]
    out = capsys.readouterr()
    assert SECRET not in out.out + out.err
    assert SECRET not in (outdir / "_growth_os" / "worker_jobs.json").read_text(encoding="utf-8")


def test_the_asset_export_does_not_say_sent_to_a_sign_in_page(sites, monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("growth_os_assets", ROOT / "tools" / "growth_os_assets.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    site = sites(protected("redirect", lambda r: as_json({"status": "ok"})))
    connect(monkeypatch, site)
    manifest = {"assets": [{"asset_id": f"a{n}"} for n in range(3)]}
    assert tool.send(manifest) is False                      # before: True, and "sent 3 assets" was printed
    assert "were not sent: Vercel's sign-in answered" in capsys.readouterr().err
    monkeypatch.setenv("GROWTH_OS_VERCEL_BYPASS", SECRET)
    assert tool.send(manifest) is True
