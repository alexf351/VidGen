"""The Growth OS creative metadata record (growth_os/creative_meta.py, contract
growth-os.creative/v1): built from saved state for a UGC video and a story video, unknown stays
null, nothing secret or absolute in it, a stable id whose revision counts up, and a failure that
never fails a render. All offline."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

from conftest import HAVE_FFMPEG, ROOT, write_json

from growth_os import creative_meta as cm

CONTRACT_KEYS = ["schema", "production_id", "revision", "tool", "tool_version", "kind", "workspace", "created_at",
                 "title", "agent", "variables", "cost", "source", "intended", "outputs", "flags", "tool_data"]
VARIABLE_KEYS = ["hook_text", "hook_type", "format", "template_id", "persona", "voice", "gameplay_footage",
                 "app_clips", "audio", "caption_style", "caption", "duration_seconds", "slide_count",
                 "aspect_ratio", "language"]
MIA = "NCXuWNJQQvNzPsNoESwl"                      # CLAUDE.md: Mei's voice
SNITCH = "34_sneaky_snitch_clip.mp3"              # tools/music_library/catalog.json: vgal-034-sneaky-snitch
LIB_CLIP = "lib/duel-win-dark.mp4"                # flagged "simulated score" and "sample names" in the catalog
SAY = "this app finally made AI click for me"


# ----------------------------------------------------------------- fixtures ----

def ugc_video(outdir: Path, mp4: bytes, video_id: str = "20261209-101500-mei-quiz", posts=None) -> str:
    """A made UGC video on disk the way ugc.py leaves it: meta.json, made.json, final.mp4."""
    folder = outdir / "_ugc" / video_id
    timeline = [{"type": "demo", "file": LIB_CLIP, "start": 0.0, "seconds": 2.0, "layout": "full", "actor_audio": False,
                 "overlays": [{"text": "Learn AI like a game", "preset": "tiktok_classic", "y": 0.2}]}]
    meta = {"id": video_id, "name": "Mei quiz", "created": video_id[:15], "persona": "", "timeline": timeline}
    if posts is not None:
        meta["posts"] = posts
    write_json(folder / "meta.json", meta)
    import ugc
    key = ugc._key(ugc.clean(meta)[0])                 # made from these very settings: not stale
    write_json(folder / "made.json", {"key": key, "seconds": 0.5, "at": "2026-12-09 10:15:30"})
    (folder / "final.mp4").write_bytes(mp4)
    return video_id


def full_state(video_id: str) -> dict:
    """What ugc.state() returns for a video with a reaction hook, a spoken line, a flagged app
    clip and a CC BY track. Given as fixture state: the music library and the reaction clips are
    not on a test machine."""
    return {
        "id": video_id, "name": "Mei reaction: quiz yourself", "created": video_id[:15], "persona": "mina",
        "timeline": [
            {"type": "reaction", "clip": "mina-surprise-09", "start": 0.0, "seconds": 2.6, "layout": "full",
             "actor_audio": False, "say": {"text": SAY, "voice": MIA, "at": 0.0},
             "overlays": [{"text": "second line", "preset": "snapchat_classic", "y": 0.3, "start": 1.2, "end": None},
                          {"text": "POV you finally understand the chapter", "preset": "tiktok_classic", "y": 0.13,
                           "start": 0.0, "end": 1.2}]},
            {"type": "demo", "file": LIB_CLIP, "start": 0.0, "seconds": 4.0, "layout": "full", "actor_audio": False,
             "overlays": [{"text": "quiz yourself", "preset": "tiktok_classic", "y": 0.6, "start": 0.0, "end": None}]},
            {"type": "demo", "file": LIB_CLIP, "start": 4.0, "seconds": 2.0, "layout": "full", "actor_audio": False,
             "overlays": []},
        ],
        "music": {"track": SNITCH, "level": 0.18, "start": 0.0, "loop": True, "fade_in": 0.3, "fade_out": 0.8,
                  "duck": True, "duck_level": 0.45},
        "mix": {"voice": 1.0, "actor": 0.8},
        "music_info": {"id": "vgal-034-sneaky-snitch", "title": "Sneaky Snitch", "artist": "Kevin MacLeod"},
        "music_rights": {"track": SNITCH, "title": "Sneaky Snitch", "class": "cleared",
                         "label": "Cleared for commercial use, with credit", "credit": "Sneaky Snitch by Kevin MacLeod",
                         "issues": [], "review": False},
        "music_pick": None, "warnings": ["credit the music in the caption"], "problems": [], "missing": [],
        "made": True, "stale": False, "seconds": 8.6, "error": None, "posts": [], "post_error": None,
    }


def story_run(outdir: Path, mp4: bytes, run_id: str = "20261103-201530-a-laid-off-line-cook", music=None) -> Path:
    """A finished run the way the run.json pipeline leaves it."""
    run = outdir / run_id
    meta = {"run_id": run_id, "premise": "A laid-off line cook opens a food truck", "format": "pixar_arc",
            "created_at": "2026-11-03T20:15:30", "ready_script": "the_livestream"}
    if music is not None:
        meta["music"] = music
    write_json(run / "run.json", meta)
    write_json(run / "script.json", {"title": "The food truck", "premise": meta["premise"], "characters": [], "shots": [
        {"n": 1, "vo_line": "Nobody came on day one.", "speaker": "narrator", "characters": [], "image_prompt": "a truck"},
        {"n": 2, "app_screen": "assets/screens/streak.jpg", "vo_line": "", "characters": [], "image_prompt": ""},
        {"n": 3, "card": "SEARCH IRO AI", "vo_line": "", "characters": [], "image_prompt": ""}]})
    write_json(run / "audio" / "1.json", {"shot": 1, "speaker": "narrator", "voice_id": "21m00Tcm4TlvDq8ikWAM",
                                           "text": "Nobody came on day one.", "characters": 23, "duration": 1.6, "words": []})
    (run / "final.mp4").write_bytes(mp4)
    return run


def no_leaks(record: dict, *paths) -> None:
    text = json.dumps(record)
    for p in (ROOT, Path.home(), *paths):
        assert str(p) not in text, f"an absolute path ({p}) is in the record"
    assert not re.search(r'"(/|[A-Za-z]:\\\\)[^"]*"', text), "a value looks like an absolute path"
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text), "an e-mail address is in the record"
    for word in ("token", "secret", "api_key", "apikey", "authorization", "bearer"):
        assert word not in text.lower(), f"{word!r} is in the record"


# ------------------------------------------------------- the record: a UGC video ----

def test_ugc_record_from_fixture_state(outdir, tiny_mp4):
    vid = ugc_video(outdir, tiny_mp4)
    cm.write_note(outdir / "_ugc" / vid, {"template_id": "mei-snapchat-lesson"})
    voices = outdir / "_ugc" / "_voices"
    voices.mkdir(parents=True)
    key = hashlib.sha1(f"{MIA}|{SAY}".encode()).hexdigest()[:16]
    started = time.time() - 5
    (voices / f"{key}.mp3").write_bytes(b"spoken during this render")

    record, output = cm.ugc_record(vid, full_state(vid), started)

    assert list(record) == CONTRACT_KEYS
    assert list(record["variables"]) == VARIABLE_KEYS
    assert record["schema"] == "growth-os.creative/v1" and record["tool"] == "vidgen" and record["kind"] == "video"
    assert re.fullmatch(r"[a-z0-9-]{8,120}", record["production_id"]) and record["production_id"].startswith("vidgen-2026-12-09-ugc-")
    assert record["revision"] == 1 and record["workspace"] == "iro"
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", record["created_at"])
    assert record["title"] == "Mei reaction: quiz yourself"
    v = record["variables"]
    assert v["hook_text"] == "POV you finally understand the chapter"       # the overlay that shows first
    assert v["format"] == "ugc_reaction" and v["template_id"] == "mei-snapchat-lesson"
    assert v["persona"] == "mei"
    assert v["voice"] == {"provider": "elevenlabs", "voice_id": MIA, "name": "Mia"}
    assert v["app_clips"] == [LIB_CLIP]                                       # once, however often it is cut in
    assert v["audio"] == {"track_id": "vgal-034-sneaky-snitch", "title": "Sneaky Snitch", "artist": "Kevin MacLeod",
                          "licence": "CC BY", "level": 0.18}
    assert v["caption_style"] == "tiktok_classic" and v["duration_seconds"] == 8.6
    if HAVE_FFMPEG:
        assert v["aspect_ratio"] == "9:16"
    assert {"simulated_score", "sample_names", "music_credit_required"} <= set(record["flags"])
    price = cm._elevenlabs_price()
    assert record["cost"]["items"] == [{"service": "elevenlabs", "units": len(SAY), "unit": "characters",
                                        "amount_usd": round(len(SAY) / 1000 * price, 4) if price is not None else None}]
    assert record["cost"]["estimated_usd"] == record["cost"]["items"][0]["amount_usd"]
    out = record["outputs"]
    assert out == [{"path": f"runs/_ugc/{vid}/final.mp4", "sha256": hashlib.sha256(tiny_mp4).hexdigest(),
                    "bytes": len(tiny_mp4), "mime": "video/mp4"}]
    td = record["tool_data"]
    assert td["pipeline"] == "ugc" and td["video_id"] == vid and td["volumereel_persona"] == "mina"
    assert td["reactions"] == ["mina-surprise-09"] and td["clips"][0]["flags"] == ["simulated score", "sample names"]
    assert td["music"]["licensing"]["commercial_use"] == "cleared_with_attribution"
    assert td["spoken_lines"][0]["paid_in_revision"] == 1
    assert output == outdir / "_ugc" / vid / "final.mp4"


def test_a_cached_spoken_line_is_not_counted_as_spent(outdir, tiny_mp4):
    vid = ugc_video(outdir, tiny_mp4)
    voices = outdir / "_ugc" / "_voices"
    voices.mkdir(parents=True)
    key = hashlib.sha1(f"{MIA}|{SAY}".encode()).hexdigest()[:16]
    old = voices / f"{key}.mp3"
    old.write_bytes(b"spoken last week")
    os.utime(old, (time.time() - 7 * 86400,) * 2)
    record, _ = cm.ugc_record(vid, full_state(vid), time.time())
    assert record["cost"] == {"estimated_usd": None, "items": []}
    assert record["tool_data"]["spoken_lines"][0]["paid_in_revision"] is None
    assert record["variables"]["voice"]["voice_id"] == MIA                    # it was still spoken


def test_ugc_record_from_saved_files_only(outdir, tiny_mp4):
    """No state handed in: everything comes from meta.json, made.json and the catalog."""
    vid = ugc_video(outdir, tiny_mp4)
    record, _ = cm.ugc_record(vid, rerender=False)
    v = record["variables"]
    assert v["hook_text"] == "Learn AI like a game" and v["format"] == "ugc" and v["persona"] == "official"
    assert v["audio"] == {"track_id": ""}                                     # made with no track, on purpose
    assert v["app_clips"] == [LIB_CLIP] and v["caption_style"] == "tiktok_classic"
    assert v["duration_seconds"] is not None
    assert "simulated_score" in record["flags"]


# ------------------------------------------------ the record: a Wall of Text video ----

WALL_TEXT = ("My group project partner told the professor I \"didn't really contribute.\" In front of the WHOLE "
             "class. I didn't argue. I just changed how I worked.\n\nBefore every check-in, I asked Claude one "
             "thing: \"Read this as my professor. What would you have to guess?\" Then I fixed every gap BEFORE "
             "I sent it.\n\nNow the same partner asks me to look over HER part before it goes in.")


def wall_video(outdir: Path, mp4: bytes, video_id: str = "20261209-203000-mei-wall") -> str:
    """A made Wall of Text video on disk the way ugc.py leaves it (template mei-wall-of-text)."""
    import ugc
    folder = outdir / "_ugc" / video_id
    meta = {"id": video_id, "name": "Mei: Wall of Text story", "created": video_id[:15], "persona": "mina",
            "format": "wall_of_text", "duration": 9,
            "timeline": [{"type": "reaction", "clip": "mina-tired-633", "start": 0, "seconds": None,
                          "loop": "pingpong", "overlays": []}],
            "wall": {"text": WALL_TEXT, "preset": "wall_of_text"}, "music": {"track": ""}}
    write_json(folder / "meta.json", meta)
    write_json(folder / "made.json", {"key": ugc._key(ugc.clean(meta)[0]), "seconds": 9.0, "at": "2026-12-09 20:30:40"})
    (folder / "final.mp4").write_bytes(mp4)
    return video_id


def test_wall_of_text_record_has_its_own_format(outdir, tiny_mp4):
    """Saved files only, through ugc.state(): the same path a render takes."""
    vid = wall_video(outdir, tiny_mp4)
    cm.write_note(outdir / "_ugc" / vid, {"template_id": "mei-wall-of-text"})
    record, output = cm.ugc_record(vid, rerender=False)

    assert list(record) == CONTRACT_KEYS and list(record["variables"]) == VARIABLE_KEYS
    v = record["variables"]
    assert v["format"] == "ugc_wall_of_text"                 # not ugc_reaction, though its one clip is a reaction
    assert v["template_id"] == "mei-wall-of-text" and v["persona"] == "mei"
    assert v["hook_text"] == WALL_TEXT[:160] and len(v["hook_text"]) == 160
    assert v["caption_style"] == "wall_of_text"
    assert v["voice"] is None and v["app_clips"] == [] and v["audio"] == {"track_id": ""}
    assert v["duration_seconds"] == 9.0
    td = record["tool_data"]
    assert td["pipeline"] == "ugc" and td["ugc_format"] == "wall_of_text" and td["reactions"] == ["mina-tired-633"]
    wall = td["wall"]
    assert wall["text"] == WALL_TEXT and wall["characters"] == len(WALL_TEXT)      # the whole text, paragraphs kept
    assert wall["preset"] == "wall_of_text" and wall["duration"] == 9 and wall["loop"] == "pingpong"
    assert isinstance(wall["size"], int) and wall["size"] > 0 and wall["lines"] > 3
    assert wall["reading_seconds"] > 0 and isinstance(wall["warnings"], list)
    assert record["cost"] == {"estimated_usd": None, "items": []}                  # no voice, nothing paid
    assert output == outdir / "_ugc" / vid / "final.mp4"
    no_leaks(record, outdir)


def test_wall_of_text_with_no_text_guesses_no_hook(outdir, tiny_mp4):
    vid = wall_video(outdir, tiny_mp4)
    state = {"id": vid, "name": "Empty wall", "persona": "mina", "format": "wall_of_text", "duration": 9,
             "timeline": [{"type": "reaction", "clip": "mina-tired-633", "overlays": []}],
             "wall": {"text": "", "preset": "wall_of_text"}, "wall_info": None, "made": True, "seconds": 9.0}
    record, _ = cm.ugc_record(vid, state, time.time())
    assert record["variables"]["format"] == "ugc_wall_of_text" and record["variables"]["hook_text"] is None
    assert record["tool_data"]["wall"]["text"] is None and record["tool_data"]["wall"]["characters"] is None


def test_hook_and_demo_keeps_its_labels(outdir, tiny_mp4):
    """A Hook + Demo video is labelled as before: `ugc_reaction` with a reaction first, else `ugc`."""
    vid = ugc_video(outdir, tiny_mp4)
    record, _ = cm.ugc_record(vid, rerender=False)
    assert record["variables"]["format"] == "ugc" and record["tool_data"]["wall"] is None
    assert record["tool_data"]["ugc_format"] == "hook_demo"
    record, _ = cm.ugc_record(vid, full_state(vid), time.time())                  # a state with no "format" at all
    assert record["variables"]["format"] == "ugc_reaction" and record["tool_data"]["wall"] is None
    explicit = {**full_state(vid), "format": "hook_demo", "wall": {"text": "left over", "preset": "wall_of_text"}}
    record, _ = cm.ugc_record(vid, explicit, time.time())
    assert record["variables"]["format"] == "ugc_reaction"
    assert record["variables"]["hook_text"] == "POV you finally understand the chapter"


def test_each_piece_keeps_its_playback_speed(outdir, tiny_mp4):
    """A piece's "speed" (ugc.py, 0.5-4, left out at 1x) is kept per piece, with how long it plays."""
    vid = ugc_video(outdir, tiny_mp4)
    state = full_state(vid)
    state["timeline"][0]["speed"] = 2.0                       # the first piece, twice as fast
    state["timeline"][-1]["seconds"] = 3.0
    state["timeline"][-1]["speed"] = 0.75
    record, _ = cm.ugc_record(vid, state, time.time())
    pieces = record["tool_data"]["pieces"]
    assert pieces[0]["speed"] == 2.0 and pieces[-1]["speed"] == 0.75
    assert pieces[-1]["seconds"] == 3.0 and pieces[-1]["plays_seconds"] == 4.0   # 3 s of clip at 0.75x
    first = state["timeline"][0].get("seconds")
    assert pieces[0]["plays_seconds"] == (None if first is None else round(first / 2.0, 3))
    for piece, spec in zip(pieces[1:-1], state["timeline"][1:-1]):               # untouched pieces: 1x, said so
        assert piece["speed"] == 1.0 and piece["plays_seconds"] == spec.get("seconds")
    plain, _ = cm.ugc_record(vid, full_state(vid), time.time())
    assert all(p["speed"] == 1.0 for p in plain["tool_data"]["pieces"])
    no_leaks(record, outdir)


# ----------------------------------------------------- the record: a story video ----

def test_story_record_from_fixture_run(outdir, tiny_mp4):
    import common
    run = story_run(outdir, tiny_mp4, music={"track": ""})
    config = common.load_config(local_path=None)
    common.RUNS_DIR = outdir                                                  # load_config pointed it at runs/ again

    record, output = cm.story_record(run, config)

    assert list(record) == CONTRACT_KEYS and list(record["variables"]) == VARIABLE_KEYS
    assert record["production_id"].startswith("vidgen-2026-11-03-story-a-laid-off-line-cook-")
    assert record["title"] == "The food truck" and record["revision"] == 1
    v = record["variables"]
    assert v["hook_text"] == "Nobody came on day one."
    assert v["format"] == "pixar_arc" and v["template_id"] == "the_livestream"
    assert v["persona"] is None and v["gameplay_footage"] is None
    assert v["voice"] == {"provider": "elevenlabs", "voice_id": "21m00Tcm4TlvDq8ikWAM", "name": None}
    assert v["app_clips"] == ["assets/screens/streak.jpg"]
    assert v["audio"] == {"track_id": ""}
    assert v["caption_style"] == "format"
    voice = [i for i in record["cost"]["items"] if i["unit"] == "characters"]
    assert voice == [{"service": "elevenlabs", "units": 23, "unit": "characters",
                      "amount_usd": round(23 / 1000 * float(config["elevenlabs"]["cost_per_1k_chars"]), 4)}]
    assert record["cost"]["estimated_usd"] == round(sum(i["amount_usd"] for i in record["cost"]["items"]), 4)
    assert record["outputs"][0]["path"] == f"runs/{run.name}/final.mp4"
    assert record["tool_data"]["pipeline"] == "story" and record["tool_data"]["shots"] == 3
    assert output == run / "final.mp4"


def test_story_music_from_the_library_carries_its_licence(outdir, tiny_mp4, tmp_path, monkeypatch):
    import common
    import music
    fake = tmp_path / "music"
    fake.mkdir()
    (fake / "03_electric_youth.mp3").write_bytes(b"")                         # a name from the catalog; no audio needed
    monkeypatch.setattr(music, "MUSIC_DIR", fake)
    monkeypatch.setattr(music, "INDEX", fake / "index.json")
    run = story_run(outdir, tiny_mp4, music={"track": "03_electric_youth.mp3", "level": 0.1})
    config = common.load_config(local_path=None)
    common.RUNS_DIR = outdir
    record, _ = cm.story_record(run, config)
    audio = record["variables"]["audio"]
    assert audio["track_id"] == "vgal-003-electric-youth" and audio["licence"] == "not_cleared" and audio["level"] == 0.1
    assert "music_not_cleared" in record["flags"]
    assert record["tool_data"]["music"]["licensing"]["commercial_use"] == "not_cleared"


def test_cost_rows_become_items():
    config = {"providers": {"images": "sume", "video": "fal"}}
    rows = [("images (12 keyframes + 2 sheets), 1 of yours", 0.546), ("video (5 clips x 4s)", 1.12),
            ("talking (2 clips, 9s)", 0.51), ("voice (480 chars)", 0.1056), ("review (Claude checks)", 0.07),
            ("something new (3)", 0.5), ("video (0 clips x 4s)", 0.0)]
    items = cm._cost_items_from_rows(rows, config)
    assert items[0] == {"service": "sume", "units": 14, "unit": "images", "amount_usd": 0.546}
    assert items[1] == {"service": "fal", "units": 20, "unit": "seconds", "amount_usd": 1.12}
    assert items[2]["service"] == "fal" and items[2]["units"] == 9.0
    assert items[3] == {"service": "elevenlabs", "units": 480, "unit": "characters", "amount_usd": 0.1056}
    assert items[4] == {"service": "anthropic", "units": None, "unit": None, "amount_usd": 0.07}
    assert items[5] == {"service": "something new", "units": None, "unit": None, "amount_usd": 0.5}
    assert len(items) == 6                                                    # the empty row is left out


# ------------------------------------------------------------ unknown stays null ----

def test_unknown_stays_null(outdir, tiny_mp4):
    run = story_run(outdir, tiny_mp4)
    story, _ = cm.story_record(run, config=None)                              # nothing but the saved files
    ugc_rec, _ = cm.ugc_record(ugc_video(outdir, tiny_mp4), rerender=False)
    other = outdir / "_lessons" / "a-lesson" / "final.mp4"
    other.parent.mkdir(parents=True)
    other.write_bytes(tiny_mp4)
    generic, _ = cm.generic_record(other)

    for record in (story, ugc_rec, generic):
        assert record["agent"] is None
        assert record["source"] == {"finding_id": None, "concept_id": None, "reference_urls": []}
        assert record["intended"] == {"platform": None, "account": None}
        v = record["variables"]
        for key in ("hook_type", "caption", "language", "slide_count", "gameplay_footage"):
            assert v[key] is None, key
        assert record["cost"]["estimated_usd"] is None
    assert story["variables"]["caption_style"] is None and story["variables"]["audio"] is None
    assert story["cost"]["items"] == [] and story["variables"]["persona"] is None
    assert ugc_rec["variables"]["voice"] is None and ugc_rec["variables"]["template_id"] is None
    assert all(generic["variables"][k] is None for k in VARIABLE_KEYS if k not in ("duration_seconds", "aspect_ratio"))
    assert generic["title"] is None and generic["flags"] == []


def test_a_file_that_is_not_a_video_has_no_length_or_shape(outdir):
    vid = ugc_video(outdir, b"not a video at all")
    (outdir / "_ugc" / vid / "made.json").unlink()
    record, _ = cm.ugc_record(vid, rerender=False)
    assert record["variables"]["duration_seconds"] is None and record["variables"]["aspect_ratio"] is None


def test_a_track_outside_the_catalog_has_no_invented_details():
    audio, flags, licensing = cm._audio("my_own_song.mp3", 0.2, explicit_none=True)
    assert audio == {"track_id": None, "title": None, "artist": None, "licence": None, "level": 0.2}
    assert flags == ["music_not_in_catalog"] and licensing is None
    assert cm._audio("pixy_legacy.mp3", 0.1, True)[0]["artist"] is None       # the catalog says "unknown"
    assert cm._audio("", 0.1, explicit_none=False)[0] is None                 # no music known of
    assert cm._audio("", 0.1, explicit_none=True)[0] == {"track_id": ""}      # made without, on purpose


def test_only_stated_values_are_taken_from_a_spec(outdir, tiny_mp4, monkeypatch):
    vid = ugc_video(outdir, tiny_mp4)
    cm.write_note(outdir / "_ugc" / vid, {"growth_os": {
        "finding_id": "find_123", "concept_id": "con_9", "reference_urls": ["https://www.tiktok.com/@x/video/1", "not a url"],
        "hook_type": "pov", "platform": "tiktok", "account": "tryiro", "agent": "duet", "caption": "a caption",
        "language": "en", "production_id": "NOT VALID", "anything_else": "dropped"}})
    record, _ = cm.ugc_record(vid, rerender=False)
    assert record["source"] == {"finding_id": "find_123", "concept_id": "con_9",
                                "reference_urls": ["https://www.tiktok.com/@x/video/1"]}
    assert record["intended"] == {"platform": "tiktok", "account": "tryiro"} and record["agent"] == "duet"
    assert record["variables"]["hook_type"] == "pov" and record["variables"]["caption"] == "a caption"
    assert record["variables"]["language"] == "en"
    assert record["production_id"].startswith("vidgen-2026-12-09-ugc-")       # the invalid id was not used
    monkeypatch.setenv("GROWTH_OS_AGENT", "vidgen-agent")
    monkeypatch.setenv("GROWTH_OS_WORKSPACE", "other")
    record, _ = cm.ugc_record(vid, rerender=False)
    assert record["agent"] == "vidgen-agent" and record["workspace"] == "other"


# ------------------------------------------------- no secrets, no absolute paths ----

def test_no_secrets_or_absolute_paths(outdir, tiny_mp4, tmp_path, monkeypatch):
    monkeypatch.setenv("GROWTH_OS_TOKEN", "gos_live_SECRETVALUE")
    monkeypatch.setenv("ELEVENLABS_API_KEY", "sk_SECRETVALUE")
    vid = ugc_video(outdir, tiny_mp4)
    run = story_run(outdir, tiny_mp4)
    for record in (cm.ugc_record(vid, full_state(vid), time.time())[0], cm.story_record(run, None)[0]):
        no_leaks(record, tmp_path, outdir)
        assert "SECRETVALUE" not in json.dumps(record)
        assert not Path(record["outputs"][0]["path"]).is_absolute()


def test_a_path_is_never_absolute(outdir, tmp_path):
    assert cm.rel(ROOT / "assets" / "iro.png") == "assets/iro.png"
    assert cm.rel(outdir / "_ugc" / "x" / "final.mp4") == "runs/_ugc/x/final.mp4"      # an output folder outside the repo
    assert cm.rel(tmp_path / "elsewhere" / "clip.mp4") == "clip.mp4"


# ------------------------------------------------------ stable id, revision bump ----

def test_stable_id_and_revision_bump(outdir, tiny_mp4):
    vid = ugc_video(outdir, tiny_mp4)
    first = cm.ugc_finished(vid)
    sidecar = outdir / "_ugc" / vid / "final.mp4.growthos.json"
    assert json.loads(sidecar.read_text(encoding="utf-8")) == first
    assert sidecar.read_text(encoding="utf-8").startswith('{\n  "schema": "growth-os.creative/v1"')    # 2-space indent
    second = cm.ugc_finished(vid)
    assert (first["revision"], second["revision"]) == (1, 2)
    assert first["production_id"] == second["production_id"] == cm.derive_id("ugc", vid)
    sidecar.unlink()                                                          # the file beside the video is lost
    third = cm.ugc_finished(vid)
    assert third["production_id"] == first["production_id"] and third["revision"] == 3

    run = story_run(outdir, tiny_mp4)
    a, b = cm.story_finished(run), cm.story_finished(run)
    assert a["production_id"] == b["production_id"] and (a["revision"], b["revision"]) == (1, 2)
    assert a["production_id"] != first["production_id"]


def test_writing_it_again_for_the_same_file_is_not_a_new_revision(outdir, tiny_mp4):
    vid = ugc_video(outdir, tiny_mp4)
    made = cm.ugc_finished(vid)
    again, output = cm.ugc_record(vid, rerender=False)
    assert again["revision"] == made["revision"] == 1 and again["created_at"] == made["created_at"]
    output.write_bytes(tiny_mp4 + b"made again without the hook")
    changed, _ = cm.ugc_record(vid, rerender=False)
    assert changed["revision"] == 2 and changed["production_id"] == made["production_id"]


def test_a_spec_can_carry_the_production_id_across_folders(outdir, tiny_mp4):
    wanted = "vidgen-job-rj-0001"
    revisions = []
    for vid in ("20261209-101500-mei-quiz", "20261209-111500-mei-quiz"):
        ugc_video(outdir, tiny_mp4, vid)
        cm.write_note(outdir / "_ugc" / vid, {"growth_os": {"production_id": wanted}})
        record = cm.ugc_finished(vid)
        assert record["production_id"] == wanted
        revisions.append(record["revision"])
    assert revisions == [1, 2]


# --------------------------------------------- a failure never fails a render ----

def blocked_sidecar(folder: Path) -> None:
    """Make the record impossible to write: a folder sits where the file should go."""
    (folder / "final.mp4.growthos.json").mkdir(parents=True)


def test_sidecar_failure_is_one_warning_and_no_error(outdir, tiny_mp4, capsys):
    vid = ugc_video(outdir, tiny_mp4)
    blocked_sidecar(outdir / "_ugc" / vid)
    assert cm.ugc_finished(vid) is None
    err = capsys.readouterr()
    assert err.out == "" and err.err.count("\n") == 1 and err.err.startswith("[growth-os] warning: ")

    run = story_run(outdir, tiny_mp4)
    blocked_sidecar(run)
    assert cm.story_finished(run, None) is None
    assert cm.story_finished(outdir / "no-such-run", None) is None            # nothing there at all
    assert cm.ugc_finished("no-such-video") is None
    assert cm.ugc_posted("no-such-video", {"id": "p1"}) is None
    assert capsys.readouterr().err.count("[growth-os] warning: ") == 4


def test_opt_out_writes_nothing(outdir, tiny_mp4, monkeypatch):
    monkeypatch.setenv("GROWTH_OS_META", "0")
    vid = ugc_video(outdir, tiny_mp4)
    run = story_run(outdir, tiny_mp4)
    assert cm.ugc_finished(vid) is None and cm.story_finished(run) is None
    cm.note_ugc_spec(vid, {"growth_os": {"finding_id": "f1"}})
    cm.note_ugc_template(vid, "mei-snapchat-lesson")
    assert cm.ugc_posted(vid, {"id": "p1"}) is None
    names = sorted(p.name for p in outdir.rglob("*") if p.is_file())
    assert names == ["1.json", "final.mp4", "final.mp4", "made.json", "meta.json", "run.json", "script.json"]


# ------------------------------------------------------- sending it (optional) ----

def test_nothing_is_sent_unless_both_variables_are_set(outdir, tiny_mp4, growth_os_server, monkeypatch):
    vid = ugc_video(outdir, tiny_mp4)
    cm.ugc_finished(vid)                                                      # neither set
    monkeypatch.setenv("GROWTH_OS_URL", growth_os_server.url)
    cm.ugc_finished(vid)                                                      # only the address
    monkeypatch.delenv("GROWTH_OS_URL")
    monkeypatch.setenv("GROWTH_OS_TOKEN", "gos_test_token")
    cm.ugc_finished(vid)                                                      # only the token
    assert growth_os_server.requests == []

    monkeypatch.setenv("GROWTH_OS_URL", growth_os_server.url + "/")
    record = cm.ugc_finished(vid)
    assert len(growth_os_server.requests) == 1
    sent = growth_os_server.requests[0]
    assert sent["path"] == "/api/v1/productions" and sent["auth"] == "Bearer gos_test_token"
    assert sent["type"] == "application/json" and sent["body"] == record and record["revision"] == 4


def test_one_retry_after_a_server_error(outdir, tiny_mp4, growth_os_server, monkeypatch, capsys):
    monkeypatch.setenv("GROWTH_OS_URL", growth_os_server.url)
    monkeypatch.setenv("GROWTH_OS_TOKEN", "gos_test_token")
    vid = ugc_video(outdir, tiny_mp4)
    growth_os_server.answers = [(503, {"error": "busy"}), (200, {"status": "created"})]
    assert cm.ugc_finished(vid) is not None
    assert len(growth_os_server.requests) == 2 and capsys.readouterr().err == ""

    growth_os_server.requests.clear()
    growth_os_server.answers = [(500, None), (500, None), (200, {"status": "created"})]
    assert cm.ugc_finished(vid) is not None                                   # still returns the record
    assert len(growth_os_server.requests) == 2                                # one retry, not two
    err = capsys.readouterr().err
    assert err.count("[growth-os] warning: ") == 1 and "gos_test_token" not in err

    growth_os_server.requests.clear()
    growth_os_server.answers = [(401, {"error": "bad token"})]
    assert cm.ugc_finished(vid) is not None
    assert len(growth_os_server.requests) == 1                                # a 4xx is not asked again
    assert (outdir / "_ugc" / vid / "final.mp4.growthos.json").is_file()


def test_a_dead_address_never_raises(outdir, tiny_mp4, monkeypatch, capsys):
    from growth_os import client
    monkeypatch.setattr(client, "RETRY_WAIT", 0.0)
    monkeypatch.setenv("GROWTH_OS_URL", "http://127.0.0.1:9")                 # nothing listens there
    monkeypatch.setenv("GROWTH_OS_TOKEN", "gos_test_token")
    vid = ugc_video(outdir, tiny_mp4)
    assert cm.ugc_finished(vid)["revision"] == 1
    assert cm.story_finished(story_run(outdir, tiny_mp4))["revision"] == 1
    err = capsys.readouterr().err
    assert err.count("[growth-os] warning: ") == 2 and "gos_test_token" not in err
    monkeypatch.setenv("GROWTH_OS_URL", "ftp://example.invalid")              # not an http address: treated as unset
    assert client.configured() is False and cm.send({"production_id": "x"}) is None


# --------------------------------------------------- the link to a published post ----

POST = {"id": "pb_555", "status": "scheduled", "scheduled_at": "2026-12-10T17:00:00Z", "dashboard_url": "https://x.invalid/p",
        "warnings": [], "tiktok_draft": True, "at": "2026-12-09 10:20:00",
        "accounts": [{"id": 7, "platform": "tiktok", "username": "tryiro"}, {"id": 8, "platform": "instagram", "username": "tryiro"}]}


def test_a_post_is_noted_beside_the_video(outdir, tiny_mp4, growth_os_server):
    vid = ugc_video(outdir, tiny_mp4, posts=[POST])
    made = cm.ugc_finished(vid)
    record = cm.ugc_posted(vid, POST)
    saved = json.loads((outdir / "_ugc" / vid / "final.mp4.growthos.json").read_text(encoding="utf-8"))
    assert saved == record and record["revision"] == made["revision"]        # a post is not a new render
    rows = record["tool_data"]["publications"]
    assert [(r["provider"], r["provider_post_id"], r["platform"], r["account"]) for r in rows] == [
        ("postbridge", "pb_555", "tiktok", "tryiro"), ("postbridge", "pb_555", "instagram", "tryiro")]
    assert rows[0]["status"] == "scheduled" and rows[0]["tiktok_draft"] is True
    assert "dashboard_url" not in json.dumps(record)
    assert growth_os_server.requests == []                                    # Growth OS is not configured


def test_a_post_is_linked_in_growth_os_when_configured(outdir, tiny_mp4, growth_os_server, monkeypatch):
    monkeypatch.setenv("GROWTH_OS_URL", growth_os_server.url)
    monkeypatch.setenv("GROWTH_OS_TOKEN", "gos_test_token")
    vid = ugc_video(outdir, tiny_mp4, posts=[POST])                           # no record yet: made before this existed
    record = cm.ugc_posted(vid, POST)
    pid = record["production_id"]
    assert growth_os_server.paths() == ["/api/v1/productions", f"/api/v1/productions/{pid}/publications",
                                        f"/api/v1/productions/{pid}/publications"]
    assert growth_os_server.requests[1]["body"] == {"provider": "postbridge", "provider_post_id": "pb_555",
                                                    "platform": "tiktok", "account": "tryiro"}
    assert all(r["auth"] == "Bearer gos_test_token" for r in growth_os_server.requests)


# ------------------------------------------------- tools/growth_os_meta.py ----

def cli(*args) -> int:
    import importlib.util
    spec = importlib.util.spec_from_file_location("growth_os_meta_cli", ROOT / "tools" / "growth_os_meta.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.main([str(a) for a in args])


def test_cli_writes_the_record_for_an_existing_video(outdir, tiny_mp4, capsys, monkeypatch):
    import common
    vid = ugc_video(outdir, tiny_mp4)
    video = outdir / "_ugc" / vid / "final.mp4"
    assert cli(video, "--print") == 0
    assert json.loads(capsys.readouterr().out)["variables"]["hook_text"] == "Learn AI like a game"
    assert not (video.parent / "final.mp4.growthos.json").exists()            # --print writes nothing

    assert cli(video, "--finding-id", "find_9") == 0
    record = json.loads((video.parent / "final.mp4.growthos.json").read_text(encoding="utf-8"))
    assert record["source"]["finding_id"] == "find_9" and record["revision"] == 1
    assert cli(video.parent / "meta.json") == 0                               # its saved state names it too
    assert json.loads((video.parent / "final.mp4.growthos.json").read_text(encoding="utf-8"))["revision"] == 1

    run = story_run(outdir, tiny_mp4)
    assert cli(run) == 0
    monkeypatch.setattr(common, "RUNS_DIR", outdir)
    story = json.loads((run / "final.mp4.growthos.json").read_text(encoding="utf-8"))
    assert story["variables"]["format"] == "pixar_arc" and story["outputs"][0]["path"] == f"runs/{run.name}/final.mp4"
    out = capsys.readouterr().out
    assert str(outdir) not in out and out.count("wrote ") == 3


def test_cli_takes_a_spec_only_with_its_video(outdir, tiny_mp4, tmp_path, capsys):
    vid = ugc_video(outdir, tiny_mp4)
    video = outdir / "_ugc" / vid / "final.mp4"
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"template": "mei-snapchat-lesson", "growth_os": {"concept_id": "con_4"}}), encoding="utf-8")
    assert cli(spec) == 1 and "--output" in capsys.readouterr().err
    assert cli(spec, "--output", video) == 0
    record = json.loads((video.parent / "final.mp4.growthos.json").read_text(encoding="utf-8"))
    assert record["variables"]["template_id"] == "mei-snapchat-lesson" and record["source"]["concept_id"] == "con_4"
    assert cli("no-such-video") == 1


def test_cli_will_not_describe_a_video_whose_settings_changed(outdir, tiny_mp4, capsys):
    vid = ugc_video(outdir, tiny_mp4)
    folder = outdir / "_ugc" / vid
    assert cli(folder) == 0                                                   # made from these very settings
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    meta["timeline"][0]["overlays"][0]["text"] = "a different hook"
    write_json(folder / "meta.json", meta)
    capsys.readouterr()
    assert cli(folder) == 1 and "changed after it was made" in capsys.readouterr().err
    assert cli(folder, "--allow-stale") == 0
    record = json.loads((folder / "final.mp4.growthos.json").read_text(encoding="utf-8"))
    assert "spec_changed_since_render" in record["flags"]
