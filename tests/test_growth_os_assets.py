"""The asset catalog for Growth OS (tools/growth_os_assets.py, schema growth-os.assets/v1).

Offline: nothing here needs the music library's audio, a key or the network. The sample in
tests/fixtures/growth_os_assets_sample.json is a dozen entries cut from a real manifest (the
whole one is about 900 KB, so it is not in git): one creator, one voice, one plate, one clip,
one template, one text preset, one font, one brand image and one track of each licence status.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from pathlib import Path

import pytest

from conftest import ROOT, write_json

SAMPLE = ROOT / "tests" / "fixtures" / "growth_os_assets_sample.json"


def load_tool():
    spec = importlib.util.spec_from_file_location("growth_os_assets", ROOT / "tools" / "growth_os_assets.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def tool():
    return load_tool()


@pytest.fixture(scope="module")
def manifest(tool):
    """The real catalog of this checkout, read once (no hashing, no probing: the quick form)."""
    return tool.build(hashing=False, probing=False)


def by_id(manifest) -> dict:
    return {a["asset_id"]: a for a in manifest["assets"]}


def storage_here(tool, path: str | None, in_vidgens_repository: str = "git") -> str:
    """What the catalog says of a file VidGen's own repository tracks. There it is "git". Where
    the footage was copied in by hand and git does not carry it (VidGen as a folder of Growth OS,
    tools/media_sync.py), the same file is "local_only", and that is the true answer there."""
    known = tool.tracked_files()
    if in_vidgens_repository == "git" and path and known is not None and path not in known:
        return "local_only"
    return in_vidgens_repository


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


# ------------------------------------------------------------------ the schema ----

def test_the_manifest_is_valid(tool, manifest):
    assert tool.validate(manifest) == []
    assert manifest["schema"] == "growth-os.assets/v1" and manifest["source"] == "vidgen"
    assert list(manifest) == ["schema", "source", "generated_at", "tool_version", "assets"]
    for a in manifest["assets"]:
        assert tuple(a) == tool.ASSET_KEYS
        assert a["kind"] in tool.KINDS and a["storage"] in tool.STORAGES
        assert a["licence"]["status"] in tool.LICENCES


def test_the_sample_fixture_is_valid_and_still_matches(tool, manifest):
    sample = json.loads(SAMPLE.read_text(encoding="utf-8"))
    assert tool.validate(sample) == []
    assert SAMPLE.stat().st_size < 100_000
    now = by_id(manifest)
    for a in sample["assets"]:
        assert a["asset_id"] in now, a["asset_id"]
        fresh = now[a["asset_id"]]
        assert (fresh["kind"], fresh["storage"], fresh["licence"]["status"]) == \
               (a["kind"], storage_here(tool, a["path"], a["storage"]), a["licence"]["status"])


def test_validate_names_what_is_wrong(tool):
    sample = json.loads(SAMPLE.read_text(encoding="utf-8"))
    good = sample["assets"][0]

    def broken(**changes):
        return tool.validate({**sample, "assets": [{**good, **changes}]})

    assert any("kind" in p for p in broken(kind="film"))
    assert any("storage" in p for p in broken(storage="cloud"))
    assert any("licence.status" in p for p in broken(licence={**good["licence"], "status": "probably fine"}))
    assert any("locator" in p for p in broken(locator="/somewhere/on/a/disk.mp4"))
    assert any("path" in p for p in broken(path="/somewhere/on/a/disk.mp4", storage="git"))
    assert any("sha256" in p for p in broken(sha256="abc"))
    assert any("keys" in p for p in tool.validate({**sample, "assets": [{"asset_id": "vidgen:x"}]}))
    assert any("twice" in p for p in tool.validate({**sample, "assets": [good, good]}))
    assert tool.validate({**sample, "schema": "something/else"})


# ---------------------------------------------------------------- determinism ----

def test_two_runs_give_the_same_assets_in_the_same_order(tool, manifest):
    again = tool.build(hashing=False, probing=False)
    assert json.dumps(again["assets"], sort_keys=False) == json.dumps(manifest["assets"], sort_keys=False)
    ids = [a["asset_id"] for a in manifest["assets"]]
    assert ids == sorted(ids) and len(ids) == len(set(ids))


def test_no_absolute_paths_and_nothing_personal(manifest):
    root = str(ROOT)
    home = str(Path.home())
    for text in strings(manifest):
        assert root not in text and (home == "/" or home not in text), text
        assert not re.match(r"^(/|~|[A-Za-z]:[\\/]|file:)", text) or text.startswith("/api/"), text
        assert not re.search(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", text), text
    for a in manifest["assets"]:
        if a["path"] is not None:
            assert (ROOT / a["path"]).is_file() and a["storage"] == "git", a["asset_id"]
        else:
            assert a["storage"] != "git", a["asset_id"]


# ------------------------------------------------------------------------ music ----

def test_music_carries_the_catalogs_licensing_and_no_audio(tool, manifest):
    catalog = json.loads((ROOT / "tools" / "music_library" / "catalog.json").read_text(encoding="utf-8"))
    tracks = {t["id"]: t for t in catalog["tracks"]}
    music = {a["tool_data"]["track_id"]: a for a in manifest["assets"] if a["asset_id"].startswith("vidgen:music/")}
    assert set(music) == set(tracks) and len(music) == 103
    wanted = {"cleared_with_attribution": "cc_by", "tiktok_native_only": "tiktok_native", "not_cleared": "not_cleared"}
    repo = catalog["release"]["repo"]
    for tid, a in music.items():
        lic = tracks[tid]["licensing"]
        assert a["kind"] == "audio" and a["path"] is None and a["storage"] == "private_repo"
        assert a["locator"].startswith(repo + ":") and a["locator"].endswith(".mp3")
        assert a["licence"]["status"] == wanted.get(lic["commercial_use"], "unknown")
        assert a["tool_data"]["licensing"] == lic                     # every licensing field, untouched
        assert a["licence"]["attribution"] == (lic["attribution"] or None)
        # the size and the hash are the catalog's own record of the file, not read from a file
        files = {f["name"]: f for f in tracks[tid]["files"]}
        main = files[a["locator"].split(":", 1)[1]]
        assert (a["bytes"], a["sha256"]) == (main["bytes"], main["sha256"])
        # nothing that could be audio: no long blob, no data: address, only short text and numbers
        for text in strings(a):
            assert len(text) < 2000 and not text.startswith("data:")
    credited = [a for a in music.values() if a["licence"]["status"] == "cc_by"]
    assert len(credited) == 2 and all(a["licence"]["attribution"] and "attribution_required" in a["flags"] for a in credited)


def small_tree(tmp_path: Path) -> Path:
    """A tiny stand-in checkout: one catalogued track whose audio is here, one with no licensing
    recorded, one uncatalogued file, one Iro clip, one plate that was fetched."""
    root = tmp_path / "checkout"
    write_json(root / "tools" / "music_library" / "catalog.json", {
        "release": {"repo": "someone/audio", "tag": "v1"},
        "tracks": [
            {"id": "t-1", "title": "First", "artist": "Somebody", "category_key": "calm", "mood": ["soft"],
             "files": [{"name": "first.mp3", "bytes": 111, "sha256": "a" * 64, "seconds": 12.5, "variant": "clip"}],
             "recommended_segment": {"file": "first.mp3", "start": 0, "seconds": 12.5, "speed": 1},
             "licensing": {"status": "CC BY 4.0", "commercial_use": "cleared_with_attribution",
                           "attribution": "First by Somebody (CC BY 4.0)", "attribution_required": True},
             "source": {"acquisition_source": "YouTube audio library", "original_source_url": "https://example.com/first"}},
            {"id": "t-2", "files": [{"name": "second.mp3"}]},
        ]})
    music = root / "assets" / "music"
    music.mkdir(parents=True)
    (music / "first.mp3").write_bytes(b"AUDIO-ONE" * 50)
    (music / "mine.mp3").write_bytes(b"AUDIO-MINE" * 50)
    write_json(root / "assets" / "iro-4.0" / "demo-library" / "catalog.json", {
        "library": "Demo", "clips": [{"id": "quiz", "file": "clips/quiz.mp4", "title": "A quiz", "duration": 3.0,
                                      "resolution": "1080x1920", "flags": ["simulated score", "sample names"]},
                                     {"id": "gone", "file": "clips/gone.mp4", "title": "Not here"}]})
    clips = root / "assets" / "iro-4.0" / "demo-library" / "clips"
    clips.mkdir(parents=True)
    (clips / "quiz.mp4").write_bytes(b"VIDEO" * 10)
    write_json(root / "tools" / "handheld" / "plates.json", {"plates": {
        "desk": {"file": "assets/handheld/plates/desk.mp4", "source": "https://example.com/page",
                 "asset": "https://example.com/desk.mp4", "license": "Some Stock License (free)", "setting": "A desk"},
        "nolicence": {"file": "assets/handheld/plates/none.mp4", "source": "https://example.com/other"}}})
    plates = root / "assets" / "handheld" / "plates"
    plates.mkdir(parents=True)
    (plates / "desk.mp4").write_bytes(b"PLATE" * 10)
    return root


def test_the_audio_is_never_read_and_unknown_stays_unknown(tool, tmp_path, monkeypatch):
    root = small_tree(tmp_path)
    monkeypatch.setattr(tool, "ROOT", root)
    opened: list[str] = []
    real_open = open

    def watching_open(file, *args, **kwargs):
        opened.append(str(file))
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr("builtins.open", watching_open)
    made = tool.build(hashing=True, probing=True)
    monkeypatch.undo()
    assert not [p for p in opened if p.lower().endswith(".mp3")], "an audio file was opened"

    assert tool.validate(made) == []
    assets = by_id(made)
    first = assets["vidgen:music/t-1"]
    assert first["sha256"] == "a" * 64 and first["bytes"] == 111          # the catalog's record, not the file here
    assert first["sha256"] != hashlib.sha256(b"AUDIO-ONE" * 50).hexdigest()
    assert first["licence"] == {"status": "cc_by", "name": "CC BY 4.0", "attribution": "First by Somebody (CC BY 4.0)",
                                "notes": None}
    assert first["locator"] == "someone/audio:first.mp3" and first["storage"] == "private_repo" and first["path"] is None
    assert first["source"] == {"origin": "youtube", "url": "https://example.com/first", "creator": "Somebody"}

    second = assets["vidgen:music/t-2"]                                     # nothing recorded: nothing claimed
    assert second["title"] is None and second["bytes"] is None and second["sha256"] is None
    assert second["duration_seconds"] is None
    assert second["licence"] == {"status": "unknown", "name": None, "attribution": None, "notes": None}
    assert second["source"] == {"origin": "unknown", "url": None, "creator": None}

    mine = assets["vidgen:music-local/mine-mp3"]                            # on this computer, not in the catalog
    assert mine["storage"] == "local_only" and mine["path"] is None and mine["sha256"] is None
    assert mine["locator"] == "local:assets/music/mine.mp3" and mine["licence"]["status"] == "unknown"

    quiz = assets["vidgen:iro4-demo/quiz"]
    assert quiz["kind"] == "app_clip" and quiz["flags"] == ["simulated_score", "sample_names"]
    assert quiz["licence"]["status"] == "unknown"                           # never assumed to be owned
    assert quiz["sha256"] == hashlib.sha256(b"VIDEO" * 10).hexdigest() and quiz["bytes"] == 50
    assert (quiz["duration_seconds"], quiz["width"], quiz["height"]) == (3.0, 1080, 1920)
    assert "vidgen:iro4-demo/gone" not in assets                            # listed in the catalog, file not here

    desk = assets["vidgen:handheld-plate/desk"]
    assert desk["kind"] == "handheld_footage" and desk["storage"] == "external" and desk["path"] is None
    assert desk["locator"] == "https://example.com/desk.mp4" and desk["source"]["origin"] == "stock"
    assert desk["licence"]["status"] == "licensed" and desk["licence"]["name"] == "Some Stock License"
    assert desk["tool_data"]["fetched"] is True and desk["sha256"] == hashlib.sha256(b"PLATE" * 10).hexdigest()
    bare = assets["vidgen:handheld-plate/nolicence"]
    assert bare["licence"]["status"] == "unknown" and bare["tool_data"]["fetched"] is False and bare["bytes"] is None

    for a in made["assets"]:
        assert a["licence"]["status"] != "owned", a["asset_id"]
    for text in strings(made):
        assert str(tmp_path) not in text


def test_nothing_in_the_real_catalog_is_called_owned(manifest):
    statuses = {a["licence"]["status"] for a in manifest["assets"]}
    assert "owned" not in statuses and "unknown" in statuses
    for a in manifest["assets"]:
        if a["asset_id"].startswith(("vidgen:iro4-", "vidgen:app-screens/", "vidgen:mascot-4.0/", "vidgen:brand/")):
            assert a["licence"]["status"] == "unknown", a["asset_id"]


# ----------------------------------------------------------- what is covered ----

def test_the_demo_library_keeps_the_catalogs_flags(tool, manifest):
    catalog = json.loads((ROOT / "assets" / "iro-4.0" / "demo-library" / "catalog.json").read_text(encoding="utf-8"))
    assets = by_id(manifest)
    seen = set()
    for clip in catalog["clips"]:
        a = assets[f"vidgen:iro4-demo/{clip['id']}"]
        place = "assets/iro-4.0/demo-library/clips/" + Path(clip["file"]).name
        assert a["kind"] == "app_clip" and a["storage"] == storage_here(tool, place)
        assert a["tool_data"]["catalog_flags"] == clip["flags"] and len(a["flags"]) >= len(clip["flags"])
        assert a["tool_data"]["ugc_id"] == "lib/" + Path(clip["file"]).name
        seen.update(a["flags"])
    assert {"fixture_ai_output", "simulated_score", "sample_names", "seeded_progress"} <= seen


def test_creators_and_voices_are_the_ones_claude_md_records(tool, manifest):
    notes = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assets = by_id(manifest)
    for c in tool.CREATORS:
        assert c["voice_id"] in notes
        if c["persona"]:
            assert f"`{c['persona']}`" in notes
        actor = assets[f"vidgen:actor/{c['id']}"]
        assert actor["kind"] == "actor" and actor["tool_data"]["volumereel_persona"] == c["persona"]
        assert actor["bytes"] is None and actor["sha256"] is None and actor["path"] is None      # ids only
        voice = assets[f"vidgen:voice/elevenlabs-{c['voice_id']}"]
        assert voice["kind"] == "voice" and voice["licence"]["status"] == "unknown"
    assert assets["vidgen:actor/official"]["tool_data"]["volumereel_persona"] is None


def test_templates_presets_and_brand_are_listed(manifest):
    assets = by_id(manifest)
    for f in (ROOT / "assets" / "ugc-templates").glob("*.json"):
        assert assets[f"vidgen:ugc-template/{f.stem}"]["kind"] == "template"
    wall = assets["vidgen:ugc-template/mei-wall-of-text"]["tool_data"]
    assert wall["format"] == "wall_of_text" and wall["wall_characters"] > 100
    plain = assets["vidgen:ugc-template/iro-gameplay-montage"]["tool_data"]
    assert plain["format"] == "hook_demo" and plain["wall_characters"] is None
    import ugc_text
    for preset in ugc_text.PRESETS:
        assert assets[f"vidgen:text-preset/{preset}"]["kind"] == "overlay_preset"
    assert assets["vidgen:brand/iro"]["kind"] == "brand"
    kinds = {a["kind"] for a in manifest["assets"]}
    assert {"app_clip", "actor", "voice", "audio", "template", "brand", "overlay_preset", "handheld_footage"} <= kinds


def test_hashing_real_files_and_the_size_limit(tool, monkeypatch):
    b = tool.Builder(hashing=True, probing=False)
    icon = ROOT / "assets" / "iro.png"
    assert b.sha256(icon) == hashlib.sha256(icon.read_bytes()).hexdigest()
    monkeypatch.setattr(tool, "HASH_MAX_BYTES", 10)
    assert b.sha256(icon) is None                                   # over the limit: null, not an error
    assert tool.Builder(hashing=False, probing=False).sha256(icon) is None


# ------------------------------------------------------------------ the command ----

def test_the_default_prints_a_summary_and_writes_nothing(tool, monkeypatch, capsys, tmp_path, growth_os_server):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GROWTH_OS_URL", growth_os_server.url)        # set, and still nothing is sent without --send
    monkeypatch.setenv("GROWTH_OS_TOKEN", "test-token")
    assert tool.main(["--no-hash", "--no-probe"]) == 0
    out = capsys.readouterr().out
    assert "by kind:" in out and "by licence status:" in out and "audio" in out and "unknown" in out
    assert list(tmp_path.iterdir()) == [] and growth_os_server.requests == []


def test_out_writes_the_manifest_where_asked(tool, tmp_path, capsys):
    out = tmp_path / "deep" / "manifest.json"
    assert tool.main(["--no-hash", "--no-probe", "--out", str(out)]) == 0
    written = json.loads(out.read_text(encoding="utf-8"))
    assert tool.validate(written) == [] and len(written["assets"]) > 300
    assert all(a["sha256"] is None for a in written["assets"] if a["kind"] != "audio")
    assert "wrote" in capsys.readouterr().out


def test_send_posts_batches_of_200(tool, manifest, monkeypatch, growth_os_server):
    monkeypatch.setenv("GROWTH_OS_URL", growth_os_server.url)
    monkeypatch.setenv("GROWTH_OS_TOKEN", "test-token")
    assert tool.send(manifest) is True
    sent = growth_os_server.requests
    total = len(manifest["assets"])
    assert len(sent) == (total + 199) // 200
    assert all(r["path"] == "/api/v1/assets/import" and r["auth"] == "Bearer test-token" for r in sent)
    assert all(list(r["body"]) == ["schema", "source", "assets"] and len(r["body"]["assets"]) <= 200 for r in sent)
    assert all(r["body"]["schema"] == "growth-os.assets/v1" and r["body"]["source"] == "vidgen" for r in sent)
    assert [a["asset_id"] for r in sent for a in r["body"]["assets"]] == [a["asset_id"] for a in manifest["assets"]]


def test_a_failed_send_is_a_warning_not_an_error(tool, monkeypatch, capsys, growth_os_server):
    assert tool.main(["--no-hash", "--no-probe", "--send"]) == 0               # not configured
    assert "not sent" in capsys.readouterr().err
    monkeypatch.setenv("GROWTH_OS_URL", growth_os_server.url)
    monkeypatch.setenv("GROWTH_OS_TOKEN", "test-token")
    growth_os_server.answers = [(400, {"error": "no"})] * 10
    assert tool.main(["--no-hash", "--no-probe", "--send"]) == 0
    err = capsys.readouterr().err
    assert "warning" in err and "test-token" not in err
    monkeypatch.setenv("GROWTH_OS_URL", "http://127.0.0.1:9")                   # nothing listens there
    assert tool.main(["--no-hash", "--no-probe", "--send"]) == 0
    assert "warning" in capsys.readouterr().err
