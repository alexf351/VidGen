"""VidGen's own Post (server.py, the route that asks for music_ok) notes the Post Bridge post id in
the video's record after a successful post, and changes nothing else. Post Bridge itself is
replaced by a stand-in: nothing is uploaded or posted. Skipped where the web UI's packages
(fastapi, httpx) are not installed."""
from __future__ import annotations

import json
import threading
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from test_growth_os_creative_meta import ugc_video  # noqa: E402

# A real post takes seconds; the stand-in below would answer at once, while the route that started
# it is still reading the video's meta.json for its own answer. common.write_json empties a file
# before it writes it, so that read could find the file empty (a JSON error, about one run in
# six). The stand-in therefore waits here until the request has answered, and the tests wait for
# the job by its id (which reads no file of the video) before they read the video's state.
ANSWERED = threading.Event()


@pytest.fixture
def app_client(outdir, monkeypatch):
    import common
    import postbridge
    import server
    from fastapi.testclient import TestClient

    def load_config(*args, **kwargs):
        cfg = common.load_config(*args, **kwargs)        # the outdir fixture keeps config.local.yaml out
        common.RUNS_DIR = outdir
        return cfg

    calls = []
    ANSWERED.clear()

    def publish(video, choice, log=print):
        assert ANSWERED.wait(20), "the request that started this post never answered"
        calls.append({"video": video, "choice": dict(choice)})
        return {"id": "pb_777", "status": "scheduled", "scheduled_at": None, "dashboard_url": None, "warnings": [],
                "accounts": [{"id": 7, "platform": "tiktok", "username": "tryiro"}], "tiktok_draft": True,
                "at": "2026-12-09 10:20:00"}
    monkeypatch.setattr(postbridge, "accounts", lambda refresh=False: [
        {"id": 7, "platform": "tiktok", "username": "tryiro", "needs_reconnect": False, "workspace": ""}])
    monkeypatch.setattr(postbridge, "publish", publish)
    app = server.create_app(load_config, {})
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        try:
            yield client, calls
        finally:
            ANSWERED.set()                                   # never leave the stand-in waiting


def post_and_wait(client, vid: str, body: dict) -> dict:
    """Posts through the editor's own route, lets the stand-in go on once the route has answered,
    waits until the job is over, and returns the video's state as the editor then shows it."""
    answer = client.post(f"/api/ugc/{vid}/post", json=body)
    assert answer.status_code == 202
    job_id = answer.json()["job_id"]
    ANSWERED.set()
    for _ in range(400):
        if client.get(f"/api/jobs/{job_id}").json()["status"] in ("done", "failed"):
            break
        time.sleep(0.05)
    else:
        raise AssertionError("the post job did not finish")
    state = client.get(f"/api/ugc/{vid}").json()
    assert state.get("job") is None and (state.get("posts") or state.get("post_error"))
    return state


def test_post_notes_the_post_bridge_id_and_posts_exactly_as_before(app_client, outdir, tiny_mp4):
    client, calls = app_client
    vid = ugc_video(outdir, tiny_mp4)
    state = post_and_wait(client, vid, {"caption": "learn AI like a game", "accounts": [7]})
    assert [p["id"] for p in state["posts"]] == ["pb_777"] and state["post_error"] is None
    assert len(calls) == 1 and calls[0]["choice"]["caption"] == "learn AI like a game"       # one post, as chosen
    assert calls[0]["choice"]["accounts"] == [7] and calls[0]["choice"]["tiktok_draft"] is True
    record = json.loads((outdir / "_ugc" / vid / "final.mp4.growthos.json").read_text(encoding="utf-8"))
    assert [(r["provider"], r["provider_post_id"], r["platform"], r["account"])
            for r in record["tool_data"]["publications"]] == [("postbridge", "pb_777", "tiktok", "tryiro")]


def test_post_still_works_when_the_note_cannot_be_written(app_client, outdir, tiny_mp4):
    client, calls = app_client
    vid = ugc_video(outdir, tiny_mp4)
    (outdir / "_ugc" / vid / "final.mp4.growthos.json").mkdir()               # the record cannot be written
    state = post_and_wait(client, vid, {"caption": "x", "accounts": [7]})
    assert [p["id"] for p in state["posts"]] == ["pb_777"] and state["post_error"] is None and len(calls) == 1


def test_post_is_unchanged_with_metadata_switched_off(app_client, outdir, tiny_mp4, monkeypatch):
    monkeypatch.setenv("GROWTH_OS_META", "0")
    client, calls = app_client
    vid = ugc_video(outdir, tiny_mp4)
    state = post_and_wait(client, vid, {"caption": "x", "accounts": [7]})
    assert [p["id"] for p in state["posts"]] == ["pb_777"] and len(calls) == 1
    assert not (outdir / "_ugc" / vid / "final.mp4.growthos.json").exists()
