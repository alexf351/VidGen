"""The editor's private-network settings (editor_access.py, server.py): which names it answers
to, which pages may frame it, which origins may write. All off by default, and with nothing set
the editor behaves exactly as it did before the settings existed. No server is started on a
port: requests go straight into the app. The routes used are plain reads and one harmless write
(the remembered persona, in the test's own output folder)."""
from __future__ import annotations

import pytest

import editor_access
from common import StepError

TAILNET = "render-pc.tail1234.ts.net"
GROWTH = "https://growth.example.com"
JSON = {"content-type": "application/json"}


# ------------------------------------------------------------- the settings ----

def test_nothing_set_is_todays_editor():
    access = editor_access.settings(8765, {})
    assert access == {"bind": "127.0.0.1", "loopback": True, "hosts": set(), "origins": set(),
                      "frame_ancestors": None, "framers": []}
    assert editor_access.start_lines(access, 8765) == [
        "[ui] VidGen at http://127.0.0.1:8765/  (API docs http://127.0.0.1:8765/api/docs). "
        "Only this computer can reach it. Ctrl+C to stop."]             # the line it always printed, and only that
    assert editor_access.own_url(access, 8765) == "http://127.0.0.1:8765/"


def test_allowed_hosts_give_names_and_the_origins_of_those_names():
    access = editor_access.settings(8765, {"VIDGEN_ALLOWED_HOSTS": f" {TAILNET.upper()} , 100.64.0.5; pc:9000, [fd7a::5] "})
    assert access["hosts"] == {TAILNET, "100.64.0.5", "pc", "fd7a::5"}
    assert {f"https://{TAILNET}", f"http://{TAILNET}:8765", f"https://{TAILNET}:8765", "http://100.64.0.5:8765",
            "http://pc:9000", "https://pc:9000", "http://[fd7a::5]:8765"} <= access["origins"]
    assert f"http://{TAILNET}" not in access["origins"]                  # plain http on port 80 is not the editor
    assert access["bind"] == "127.0.0.1" and access["frame_ancestors"] is None
    lines = "\n".join(editor_access.start_lines(access, 8765))
    assert TAILNET in lines and "Only this computer can reach it" not in lines and "no login" in lines
    assert "WARNING" not in lines                                        # still listening on this computer only


@pytest.mark.parametrize("value", ["https://render-pc.ts.net", "*", "*.ts.net", "pc/path", "a b", "user@pc", "pc:0",
                                   "pc:99999", "pc:http", "-pc", "[not-an-address]"])
def test_a_host_that_is_not_a_plain_name_stops_the_start(value):
    with pytest.raises(StepError) as e:
        editor_access.settings(8765, {"VIDGEN_ALLOWED_HOSTS": value})
    assert "VIDGEN_ALLOWED_HOSTS" in str(e.value)


def test_frame_ancestors():
    one = editor_access.settings(8765, {"VIDGEN_FRAME_ANCESTORS": f"{GROWTH}, self, http://127.0.0.1:3000"})
    assert one["frame_ancestors"] == f"'self' {GROWTH} http://127.0.0.1:3000"
    assert one["hosts"] == set() and one["origins"] == set()            # a page that frames is not a page that writes
    assert editor_access.settings(8765, {"VIDGEN_FRAME_ANCESTORS": "self"})["frame_ancestors"] == "'self'"
    assert editor_access.settings(8765, {"VIDGEN_FRAME_ANCESTORS": "'none'"})["frame_ancestors"] == "'none'"
    assert "may show the editor in a frame: the editor itself, " + GROWTH in "\n".join(editor_access.start_lines(one, 8765))
    for bad in ("growth.example.com", "https://*.vercel.app", "https://growth.example.com/studio", "none, self", "ftp://x"):
        with pytest.raises(StepError) as e:
            editor_access.settings(8765, {"VIDGEN_FRAME_ANCESTORS": bad})
        assert "VIDGEN_FRAME_ANCESTORS" in str(e.value)


def test_listening_beyond_this_computer_warns_loudly():
    alone = editor_access.settings(8765, {"VIDGEN_EDITOR_BIND": "100.64.0.5"})
    assert alone["bind"] == "100.64.0.5" and alone["loopback"] is False and alone["hosts"] == set()
    lines = "\n".join(editor_access.start_lines(alone, 8765))
    assert lines.count("WARNING") == 2 and "NO LOGIN" in lines and "spend money" in lines and "post" in lines
    assert "VIDGEN_ALLOWED_HOSTS is not set" in lines and "NOT protection" in lines
    assert "Only this computer can reach it" not in lines
    assert editor_access.own_url(alone, 8765) == "http://100.64.0.5:8765/"

    listed = editor_access.settings(8765, {"VIDGEN_EDITOR_BIND": "0.0.0.0", "VIDGEN_ALLOWED_HOSTS": "100.64.0.5"})
    lines = "\n".join(editor_access.start_lines(listed, 8765))
    assert "EVERY network" in lines and "NO LOGIN" in lines and "VIDGEN_ALLOWED_HOSTS is not set" not in lines
    assert editor_access.own_url(listed, 8765) == "http://127.0.0.1:8765/"

    assert editor_access.settings(8765, {"VIDGEN_EDITOR_BIND": "127.0.0.1"})["loopback"] is True
    assert editor_access.settings(8765, {"VIDGEN_EDITOR_BIND": "::1"})["loopback"] is True
    with pytest.raises(StepError):
        editor_access.settings(8765, {"VIDGEN_EDITOR_BIND": "render-pc.ts.net"})


def test_the_name_in_a_host_header():
    assert editor_access.host_name("Render-PC.Tail1234.ts.net:443") == TAILNET
    assert editor_access.host_name("[FD7A::5]:8765") == "fd7a::5" and editor_access.host_name(None) == ""


# ------------------------------------------------------------ the server ----

@pytest.fixture
def editor(outdir, monkeypatch):
    """create_app with the settings given as environment variables; a client that sends the
    Host and Origin a browser would. Skipped where the web UI's packages are not installed."""
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    import common
    import server
    from fastapi.testclient import TestClient

    def load_config(*args, **kwargs):
        cfg = common.load_config(*args, **kwargs)
        common.RUNS_DIR = outdir
        return cfg

    def start(**env):
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        return TestClient(server.create_app(load_config, {}), base_url="http://127.0.0.1:8765")
    return start


def read(client, host: str):
    return client.get("/api/jobs", headers={"host": host})


def write(client, host: str, origin: str | None = None, **more):
    headers = {"host": host, **JSON, **({"origin": origin} if origin else {}), **more}
    return client.put("/api/ugc/persona", content=b'{"persona": ""}', headers=headers)


def test_with_nothing_set_the_editor_answers_and_refuses_as_before(editor):
    with editor() as client:
        for host in ("127.0.0.1:8765", "localhost:8765", "localhost"):
            answer = read(client, host)
            assert answer.status_code == 200 and "content-security-policy" not in answer.headers
        for host in (TAILNET, "evil.example:8765", "100.64.0.5:8765", ""):
            answer = read(client, host)
            assert answer.status_code == 403 and answer.json() == {"detail": "host not allowed"}
        assert write(client, "127.0.0.1:8765", "http://127.0.0.1:8765").status_code == 200
        assert write(client, "127.0.0.1:8765", "http://localhost:8765").status_code == 200
        assert write(client, "127.0.0.1:8765").status_code == 200                   # a script: no Origin at all
        refused = write(client, "127.0.0.1:8765", "https://evil.example")
        assert refused.status_code == 403 and refused.json() == {"detail": "cross-origin request refused"}
        assert write(client, "127.0.0.1:8765", f"https://{TAILNET}").status_code == 403
        assert write(client, "127.0.0.1:8765", **{"sec-fetch-site": "cross-site"}).status_code == 403
        not_json = client.put("/api/ugc/persona", content=b"persona=", headers={
            "host": "127.0.0.1:8765", "content-type": "application/x-www-form-urlencoded"})
        assert not_json.status_code == 415
        assert "content-security-policy" not in client.get("/", headers={"host": "127.0.0.1:8765"}).headers


def test_an_allowed_name_is_answered_and_every_other_name_still_is_not(editor):
    with editor(VIDGEN_ALLOWED_HOSTS=TAILNET) as client:
        for host in (TAILNET, f"{TAILNET}:443", TAILNET.upper(), "127.0.0.1:8765", "localhost:8765"):
            assert read(client, host).status_code == 200, host
        # DNS rebinding: a page under the attacker's own name that resolves to this computer
        for host in ("evil.example", f"{TAILNET}.evil.example", f"evil-{TAILNET}", "tail1234.ts.net", "100.64.0.5:8765"):
            answer = read(client, host)
            assert answer.status_code == 403 and answer.json() == {"detail": "host not allowed"}, host


def test_writes_are_taken_from_the_editors_own_pages_and_no_other_site(editor):
    with editor(VIDGEN_ALLOWED_HOSTS=TAILNET, VIDGEN_FRAME_ANCESTORS=GROWTH) as client:
        assert write(client, TAILNET, f"https://{TAILNET}").status_code == 200       # the editor, opened by its tailnet name
        assert write(client, TAILNET, f"http://{TAILNET}:8765").status_code == 200
        assert write(client, "127.0.0.1:8765", "http://127.0.0.1:8765").status_code == 200   # and locally, as ever
        for origin in ("https://evil.example", f"https://{TAILNET}.evil.example", f"https://other-pc.tail1234.ts.net",
                       f"http://{TAILNET}", "null", GROWTH):                            # the page that frames it may not write
            answer = write(client, TAILNET, origin)
            assert answer.status_code == 403 and answer.json() == {"detail": "cross-origin request refused"}, origin
        assert write(client, TAILNET, **{"sec-fetch-site": "cross-site"}).status_code == 403
        form = client.put("/api/ugc/persona", content=b"persona=", headers={
            "host": TAILNET, "origin": f"https://{TAILNET}", "content-type": "text/plain"})
        assert form.status_code == 415                                                # what a cross-site form can send


def test_the_frame_rule_is_sent_on_every_answer_only_when_set(editor):
    with editor(VIDGEN_FRAME_ANCESTORS=f"{GROWTH}") as client:
        expected = f"frame-ancestors 'self' {GROWTH}"
        assert read(client, "127.0.0.1:8765").headers["content-security-policy"] == expected
        assert client.get("/", headers={"host": "localhost:8765"}).headers["content-security-policy"] == expected
        assert write(client, "127.0.0.1:8765").headers["content-security-policy"] == expected
        assert client.get("/api/ugc/no-such-video", headers={"host": "127.0.0.1:8765"}).headers[
            "content-security-policy"] == expected                                    # an error page too
        assert read(client, TAILNET).status_code == 403                               # framing opens no new name
    with editor(VIDGEN_FRAME_ANCESTORS="none") as client:
        assert read(client, "127.0.0.1:8765").headers["content-security-policy"] == "frame-ancestors 'none'"


def test_a_bad_setting_stops_the_editor_from_starting(editor):
    with pytest.raises(StepError):
        editor(VIDGEN_ALLOWED_HOSTS="*")
