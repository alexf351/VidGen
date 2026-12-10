"""The places VidGen's pipelines call the Growth OS record from (ugc.produce, ugc.make,
ugc.apply_template, the assemble step): the calls are guarded, a real render writes the record,
and a record that cannot be written never fails a render. Offline: ffmpeg only."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from conftest import HAVE_FFMPEG, ROOT

from growth_os import creative_meta as cm
from test_growth_os_creative_meta import blocked_sidecar, no_leaks


def test_the_pipelines_own_guards_swallow_anything(monkeypatch, capsys):
    import ugc
    from steps import assemble

    def boom(*args, **kwargs):
        raise RuntimeError("anything at all")
    for name in ("ugc_finished", "story_finished", "note_ugc_spec", "note_ugc_template", "ugc_posted"):
        monkeypatch.setattr(cm, name, boom)
    ugc._growth_os("ugc_finished", "x", {}, 0.0)
    ugc._growth_os("note_ugc_spec", "x", {})
    ugc._growth_os("no_such_function")
    assemble._growth_os(Path("x"), {})
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err.count("[growth-os] warning: ") == 4


@pytest.mark.skipif(not HAVE_FFMPEG or not (ROOT / "assets/iro-4.0/demo-library/clips/combo-three-light.mp4").is_file(),
                    reason="needs ffmpeg and the Iro 4.0 clips")
def test_a_real_render_end_to_end(outdir, capsys):
    """ugc.make() for real (ffmpeg only: one app clip, no reaction, no voice, no music): the
    record appears beside the video; making it again raises the revision; and when the record
    cannot be written the video is made all the same."""
    import ugc
    spec = {"name": "render check", "persona": "", "music": {"track": ""},
            "growth_os": {"finding_id": "find_77"},
            "timeline": [{"type": "demo", "file": "lib/combo-three-light.mp4", "start": 0, "seconds": 0.6,
                          "overlays": [{"text": "three in a row", "preset": "tiktok_classic", "y": 0.25}]}]}
    quiet = lambda *a, **k: None                                              # noqa: E731
    st = ugc.make(spec, log=quiet)
    video = Path(st["folder"]) / "final.mp4"
    record = json.loads((video.parent / "final.mp4.growthos.json").read_text(encoding="utf-8"))
    assert st["made"] and record["revision"] == 1 and record["source"]["finding_id"] == "find_77"
    assert record["variables"]["hook_text"] == "three in a row" and record["variables"]["aspect_ratio"] == "9:16"
    assert record["variables"]["duration_seconds"] == st["seconds"]
    assert record["outputs"][0]["sha256"] == hashlib.sha256(video.read_bytes()).hexdigest()
    no_leaks(record, outdir)

    again = ugc.produce(st["id"], log=quiet)
    record2 = json.loads((video.parent / "final.mp4.growthos.json").read_text(encoding="utf-8"))
    assert again["made"] and record2["revision"] == 2 and record2["production_id"] == record["production_id"]

    capsys.readouterr()
    (video.parent / "final.mp4.growthos.json").unlink()
    blocked_sidecar(video.parent)
    video.unlink()
    third = ugc.produce(st["id"], log=quiet)                                  # must not raise
    assert third["made"] and video.is_file() and video.stat().st_size > 1000
    assert capsys.readouterr().err.count("[growth-os] warning: ") == 1
