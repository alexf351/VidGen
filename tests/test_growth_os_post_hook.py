"""VidGen's own Post (server.py, the route that asks for music_ok) notes the Post Bridge post id in
the video's record after a successful post, and changes nothing else. Post Bridge itself is
replaced by a stand-in: nothing is uploaded or posted. Skipped where the web UI's packages
(fastapi, httpx) are not installed."""
from __future__ import annotations

import json
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from test_growth_os_creative_meta import ugc_video  # noqa: E402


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

    def publish(video, choice, log=print):
        calls.append({"video": video, "choice": dict(choice)})
        return {"id": "pb_777", "status": "scheduled", "scheduled_at": None, "dashboard_url": None, "warnings": [],
                "accounts": [{"id": 7, "platform": "tiktok", "username": "tryiro"}], "tiktok_draft": True,
                "at": "2026-12-09 10:20:00"}
    monkeypatch.setattr(postbridge, "accounts", lambda refresh=False: [
        {"id": 7, "platform": "tiktok", "username": "tryiro", "needs_reconnect": False, "workspace": ""}])
    monkeypatch.setattr(postbridge, "publish", publish)
    app = server.create_app(load_config, {})
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        yield client, calls


def wait_for_post(client, vid: str) -> dict:
    for _ in range(100):
        state = client.get(f"/api/ugc/{vid}").json()
        if state.get("posts") or state.get("post_error"):
            if state.get("job") is None:
                return state
        time.sleep(0.05)
    raise AssertionError("the post job did not finish")


def test_post_notes_the_post_bridge_id_and_posts_exactly_as_before(app_client, outdir, tiny_mp4):
    client, calls = app_client
    vid = ugc_video(outdir, tiny_mp4)
    body = {"caption": "learn AI like a game", "accounts": [7]}
    answer = client.post(f"/api/ugc/{vid}/post", json=body)
    assert answer.status_code == 202
    state = wait_for_post(client, vid)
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
    assert client.post(f"/api/ugc/{vid}/post", json={"caption": "x", "accounts": [7]}).status_code == 202
    state = wait_for_post(client, vid)
    assert [p["id"] for p in state["posts"]] == ["pb_777"] and state["post_error"] is None and len(calls) == 1


def test_post_is_unchanged_with_metadata_switched_off(app_client, outdir, tiny_mp4, monkeypatch):
    monkeypatch.setenv("GROWTH_OS_META", "0")
    client, calls = app_client
    vid = ugc_video(outdir, tiny_mp4)
    assert client.post(f"/api/ugc/{vid}/post", json={"caption": "x", "accounts": [7]}).status_code == 202
    state = wait_for_post(client, vid)
    assert [p["id"] for p in state["posts"]] == ["pb_777"] and len(calls) == 1
    assert not (outdir / "_ugc" / vid / "final.mp4.growthos.json").exists()
