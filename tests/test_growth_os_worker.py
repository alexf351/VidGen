"""The local render worker (tools/growth_os_worker.py, contract growth-os.render-job/v1) against
a stand-in Growth OS on this computer. Offline: the make functions are replaced where a real one
would need a service, and one test makes a real video with ffmpeg alone."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

from conftest import HAVE_FFMPEG, ROOT, write_json

from growth_os import creative_meta as cm
from test_growth_os_creative_meta import ugc_video

CLIP = "lib/combo-three-light.mp4"
HAVE_CLIP = (ROOT / "assets/iro-4.0/demo-library/clips/combo-three-light.mp4").is_file()
MIA = "NCXuWNJQQvNzPsNoESwl"
LINE = "this app finally made AI click for me"
CLAIM = "/api/v1/render-jobs/claim"

pytestmark = pytest.mark.skipif(not HAVE_CLIP, reason="needs the Iro 4.0 clips")


def piece(**more) -> dict:
    return {"type": "demo", "file": CLIP, "start": 0, "seconds": 0.6,
            "overlays": [{"text": "three in a row", "preset": "tiktok_classic", "y": 0.25}], **more}


def ugc_job(job_id: str = "job_101", **more) -> dict:
    return {"job_id": job_id, "kind": "ugc",
            "spec": {"name": "worker check", "persona": "", "music": {"track": ""}, "timeline": [piece()]},
            "source": {"finding_id": "find_77", "concept_id": "con_9"}, "requested_by": "growth-os", **more}


@pytest.fixture
def worker(monkeypatch, outdir):
    spec = importlib.util.spec_from_file_location("growth_os_worker", ROOT / "tools" / "growth_os_worker.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "load_env", lambda: None)          # the machine's .env is never read by a test
    return mod


@pytest.fixture
def connected(monkeypatch, growth_os_server):
    monkeypatch.setenv("GROWTH_OS_URL", growth_os_server.url)
    monkeypatch.setenv("GROWTH_OS_TOKEN", "test-token")
    return growth_os_server


@pytest.fixture
def working(monkeypatch, connected):
    monkeypatch.setenv("GROWTH_OS_WORKER_ENABLED", "1")
    return connected


@pytest.fixture
def fake_make(monkeypatch, outdir, tiny_mp4):
    """ugc.make replaced by one that leaves a made video and its record the way the real one
    does, and remembers what it was called with."""
    import ugc
    calls: list[dict] = []

    def make(spec, render=True, log=print):
        calls.append({"spec": spec, "render": render})
        video_id = ugc_video(outdir, tiny_mp4, f"20261209-10150{len(calls)}-worker-check")
        cm.note_ugc_spec(video_id, spec)
        cm.ugc_finished(video_id)
        return {"id": video_id, "made": True, "folder": str(outdir / "_ugc" / video_id)}

    monkeypatch.setattr(ugc, "make", make)
    return calls


def statuses(server) -> list[dict]:
    return [r for r in server.requests if r["path"].endswith("/status")]


# ------------------------------------------------------------ off by default ----

def test_it_is_a_dry_run_unless_enabled(worker, monkeypatch, capsys, fake_make):
    from growth_os import client

    def no_network(*args, **kwargs):
        raise AssertionError("a dry run reached for the network")
    monkeypatch.setattr(client, "post_json", no_network)
    assert worker.main([]) == 0                                   # nothing set at all
    out = capsys.readouterr().out
    assert "dry run" in out and "not both set" in out
    monkeypatch.setenv("GROWTH_OS_URL", "https://growth-os.example")
    monkeypatch.setenv("GROWTH_OS_TOKEN", "test-token")
    assert worker.main(["--once"]) == 0                           # configured, still not enabled: claims nothing
    out = capsys.readouterr().out
    assert "does not claim" in out and "growth-os.example" in out and "test-token" not in out
    for value in ("0", "true", "yes", ""):                        # only "1" switches it on
        monkeypatch.setenv("GROWTH_OS_WORKER_ENABLED", value)
        assert worker.main(["--once"]) == 0
    monkeypatch.setenv("GROWTH_OS_WORKER_ENABLED", "1")
    assert worker.main(["--once", "--dry-run"]) == 0              # --dry-run wins over the switch
    assert fake_make == []


def test_a_dry_run_against_a_test_server_checks_and_makes_nothing(worker, connected, capsys, fake_make, outdir):
    connected.answers = [(200, ugc_job())]
    assert worker.main(["--once", "--worker-name", "bench-1"]) == 0
    out = capsys.readouterr().out
    assert "would run: ugc.make(spec, render=True)" in out and "job job_101 (ugc)" in out
    assert "spoken lines: 0" in out and "music: none" in out
    assert connected.paths() == [CLAIM]                           # asked once, reported nothing
    assert connected.requests[0]["body"] == {"worker": "bench-1", "capabilities": ["ugc", "story"]}
    assert connected.requests[0]["auth"] == "Bearer test-token"
    assert fake_make == [] and not (outdir / "_growth_os").exists()
    connected.answers = [(200, ugc_job(spec={"timeline": [piece()], "post": True}))]
    assert worker.main(["--once"]) == 1                           # a refusal shows in a dry run too
    assert "refused (asks_to_post)" in capsys.readouterr().out
    connected.answers = [(204, None)]
    assert worker.main([]) == 0 and "no job is waiting" in capsys.readouterr().out


def test_a_job_file_is_checked_and_never_made(worker, monkeypatch, tmp_path, capsys, fake_make):
    monkeypatch.setenv("GROWTH_OS_WORKER_ENABLED", "1")
    good = tmp_path / "job.json"
    write_json(good, ugc_job())
    assert worker.main(["--job", str(good)]) == 0
    bare = tmp_path / "spec.json"                                 # a plain ugc.make spec works too
    write_json(bare, {"name": "x", "music": {"track": ""}, "timeline": [piece()]})
    assert worker.main(["--job", str(bare)]) == 0
    write_json(bare, {"timeline": [piece(file="lib/no-such-clip.mp4")]})
    assert worker.main(["--job", str(bare)]) == 1
    assert "refused (invalid_spec)" in capsys.readouterr().out
    assert worker.main(["--job", str(tmp_path / "missing.json")]) == 1
    assert fake_make == []


# ----------------------------------------------------- claim, make, report ----

def test_claim_make_report(worker, working, fake_make, outdir, capsys):
    working.answers = [(200, ugc_job())]
    assert worker.main(["--once", "--worker-name", "bench-1"]) == 0
    assert len(fake_make) == 1 and fake_make[0]["render"] is True
    spec = fake_make[0]["spec"]
    job_spec = ugc_job()["spec"]
    assert {k: spec[k] for k in job_spec} == job_spec             # the job's spec, as it came
    assert spec["growth_os"] == {"finding_id": "find_77", "concept_id": "con_9", "production_id": "vidgen-job-job-101"}

    assert working.paths() == [CLAIM, "/api/v1/render-jobs/job_101/status", "/api/v1/productions",
                               "/api/v1/render-jobs/job_101/status"]
    running, done = (r["body"] for r in statuses(working))
    assert running["status"] == "running" and running["worker"] == "bench-1" and "production" not in running
    assert done["status"] == "succeeded" and done["schema"] == "growth-os.render-job/v1" and done["code"] is None
    record = done["production"]
    assert record["schema"] == "growth-os.creative/v1" and record["production_id"] == "vidgen-job-job-101"
    assert record["source"]["finding_id"] == "find_77" and record["source"]["concept_id"] == "con_9"
    assert done["local_path"] == record["outputs"][0]["path"] and done["local_path"].startswith("runs/_ugc/")
    # the video itself is never sent: no request carries more than the record
    video = next((outdir / "_ugc").glob("*/final.mp4"))
    assert record["outputs"][0]["sha256"] == hashlib.sha256(video.read_bytes()).hexdigest()
    for r in working.requests:
        text = json.dumps(r["body"])
        assert str(outdir) not in text and len(text) < 20_000
        assert r["auth"] == "Bearer test-token"
    kept = json.loads((outdir / "_growth_os" / "worker_jobs.json").read_text(encoding="utf-8"))
    assert kept["job_101"]["status"] == "succeeded" and kept["job_101"]["reported"] is True
    assert "test-token" not in capsys.readouterr().out


def test_a_job_handed_out_twice_is_made_once(worker, working, fake_make):
    working.answers = [(200, ugc_job())]
    assert worker.main(["--once"]) == 0
    first = statuses(working)[-1]["body"]
    working.answers = [(200, ugc_job())]                          # the same job again (a lease that ran out)
    assert worker.main(["--once"]) == 0
    assert len(fake_make) == 1
    again = statuses(working)[-1]["body"]
    assert again["status"] == "succeeded" and again["production"] == first["production"]


def test_no_job_is_not_an_error(worker, working, fake_make):
    working.answers = [(204, None)]
    assert worker.main(["--once"]) == 0
    working.answers = [(200, {"job": None})]
    assert worker.main(["--once"]) == 0
    assert fake_make == [] and statuses(working) == []


@pytest.mark.skipif(not HAVE_FFMPEG, reason="needs ffmpeg")
def test_a_real_video_through_the_worker(worker, working, outdir):
    """The real ugc.make (ffmpeg only: one app clip, no reaction, no voice, no music)."""
    working.answers = [(200, ugc_job("job-real-1"))]
    assert worker.main(["--once"]) == 0
    done = statuses(working)[-1]["body"]
    assert done["status"] == "succeeded"
    video = outdir / Path(done["local_path"]).relative_to("runs")
    assert video.is_file() and video.stat().st_size > 1000
    assert done["production"]["variables"]["hook_text"] == "three in a row"
    assert done["production"]["outputs"][0]["bytes"] == video.stat().st_size
    assert done["production"]["cost"]["items"] == []


@pytest.mark.skipif(not HAVE_FFMPEG, reason="needs ffmpeg")
def test_a_real_wall_of_text_video_through_the_worker(worker, working, outdir):
    """The real ugc.make for a Wall of Text (ffmpeg only: the text over one repeating clip)."""
    text = "Nobody told me studying could feel like this.\n\nThree in a row, then four. I kept going."
    working.answers = [(200, ugc_job("job-wall-1", spec={
        "name": "Worker wall", "format": "wall_of_text", "duration": 5, "wall": {"text": text},
        "timeline": [piece(seconds=None, loop="pingpong", overlays=[])], "music": {"track": ""}}))]
    assert worker.main(["--once"]) == 0
    done = statuses(working)[-1]["body"]
    assert done["status"] == "succeeded", done
    video = outdir / Path(done["local_path"]).relative_to("runs")
    assert video.is_file() and video.stat().st_size > 1000
    v = done["production"]["variables"]
    assert v["format"] == "ugc_wall_of_text" and v["hook_text"] == text and v["caption_style"] == "wall_of_text"
    assert 4.5 <= v["duration_seconds"] <= 5.5
    wall = done["production"]["tool_data"]["wall"]
    assert wall["text"] == text and wall["loop"] == "pingpong" and wall["size"] > 0
    assert done["production"]["cost"]["items"] == []


# ------------------------------------------------------------- what is refused ----

@pytest.mark.parametrize("change", [
    {"post": True},
    {"spec": {"timeline": [piece()], "schedule": "2026-12-10T09:00:00Z"}},
    {"spec": {"timeline": [piece()], "growth_os": {"postbridge": {"social_accounts": [1]}}}},
    {"spec": {"timeline": [piece(publish=True)]}},
    {"after": {"Post-Bridge": {"caption": "x"}}},
    {"spec": {"timeline": [piece()], "music_ok": True}},
])
def test_a_job_that_asks_to_post_is_refused(worker, working, fake_make, change):
    working.answers = [(200, ugc_job(**change))]
    assert worker.main(["--once"]) == 1
    assert fake_make == []
    sent = statuses(working)
    assert len(sent) == 1 and sent[0]["body"]["status"] == "failed" and sent[0]["body"]["code"] == "asks_to_post"
    assert "never post" in sent[0]["body"]["message"]


def test_the_worker_never_loads_the_posting_code(worker):
    source = (ROOT / "tools" / "growth_os_worker.py").read_text(encoding="utf-8")
    assert "import postbridge" not in source and "from postbridge" not in source and "server" not in \
        [line.split()[1] for line in source.splitlines() if line.strip().startswith(("import ", "from "))]
    # and nothing that exists today imports or starts the worker, but for the update command: it
    # takes the worker's lock, reads its job list and runs its --check, and never sets it to work
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "*.py", "*.sh", "*.json", "*.yaml", "*.toml"],
                             capture_output=True, text=True).stdout.split()
    update = "tools/growth_os_worker_update.py"
    users = [p for p in tracked if "growth_os_worker" in (ROOT / p).read_text(encoding="utf-8", errors="replace")
             and not p.startswith("tests/") and p != "tools/growth_os_worker.py"]
    assert users in ([], [update])
    updater = (ROOT / update).read_text(encoding="utf-8")
    assert "GROWTH_OS_WORKER_ENABLED" not in updater and "work_once" not in updater and "import postbridge" not in updater
    runs = [line for line in updater.splitlines() if '"growth_os_worker.py"' in line and "subprocess" in line]
    assert runs and all('"--check"' in line for line in runs)


def spoken_job(job_id="job_say", **more) -> dict:
    job = ugc_job(job_id, **more)
    job["spec"]["timeline"] = [piece(say={"text": LINE, "voice": MIA})]
    return job


def test_a_spoken_line_needs_the_owners_approval(worker, working, fake_make):
    working.answers = [(200, spoken_job())]
    assert worker.main(["--once"]) == 1
    body = statuses(working)[-1]["body"]
    assert fake_make == [] and body["status"] == "failed" and body["code"] == "spend_not_approved"
    assert str(len(LINE)) in body["message"] and "approved_spend" in body["message"]

    for almost in ("true", 1, "yes"):                             # only a real true counts
        working.answers = [(200, spoken_job(f"job_say_{almost}", approved_spend=almost))]
        assert worker.main(["--once"]) == 1
    assert fake_make == []

    working.answers = [(200, spoken_job("job_say_ok", approved_spend=True))]
    assert worker.main(["--once"]) == 0
    assert len(fake_make) == 1 and fake_make[0]["spec"]["timeline"][0]["say"]["text"] == LINE


def test_the_spend_cap_holds_even_with_approval(worker, working, fake_make, monkeypatch):
    working.answers = [(200, spoken_job("job_cap_1", approved_spend=True, spend_cap={"elevenlabs_characters": 10}))]
    assert worker.main(["--once"]) == 1
    assert statuses(working)[-1]["body"]["code"] == "over_spend_cap"
    monkeypatch.setenv("GROWTH_OS_WORKER_MAX_CHARS", "20")       # the worker's own ceiling
    working.answers = [(200, spoken_job("job_cap_2", approved_spend=True, spend_cap={"elevenlabs_characters": 5000}))]
    assert worker.main(["--once"]) == 1
    assert statuses(working)[-1]["body"]["code"] == "over_spend_cap" and fake_make == []
    monkeypatch.setenv("GROWTH_OS_WORKER_MAX_CHARS", "2000")
    working.answers = [(200, spoken_job("job_cap_3", approved_spend=True, spend_cap={"elevenlabs_characters": 100}))]
    assert worker.main(["--once"]) == 0 and len(fake_make) == 1


def test_a_line_already_spoken_costs_nothing(worker, working, fake_make, outdir):
    key = hashlib.sha1(f"{MIA}|{LINE}".encode()).hexdigest()[:16]
    cached = outdir / "_ugc" / "_voices" / f"{key}.mp3"
    cached.parent.mkdir(parents=True)
    cached.write_bytes(b"x" * 2000)
    working.answers = [(200, spoken_job("job_cached"))]
    assert worker.main(["--once"]) == 0 and len(fake_make) == 1


def test_a_template_s_own_settings_are_checked_too(worker):
    check = worker.check_job({"job_id": "j1", "kind": "ugc", "spec": {"template": "iro-gameplay-montage",
                                                                       "music": {"track": ""}}})
    assert check["ok"], check["reasons"]
    assert worker.check_job({"job_id": "j2", "kind": "ugc", "spec": {"template": "no-such-template"}})["code"] == "invalid_spec"


def test_a_wall_of_text_job_is_checked_like_ugc_make_reads_it(worker):
    text = "I stopped saying almost done.\n\nI started saying exactly where things stood. " * 6
    check = worker.check_job({"job_id": "w1", "kind": "ugc", "spec": {"template": "mei-wall-of-text"}})
    assert check["ok"], check["reasons"]                                  # the template's own text
    assert any(line.startswith("wall of text: ") for line in check["plan"])
    own = worker.check_job({"job_id": "w2", "kind": "ugc", "spec": {
        "template": "mei-wall-of-text", "wall": {"text": text}, "duration": 12}})
    assert own["ok"], own["reasons"]
    assert any(f"{len(text.strip())} characters" in line and "shown for 12 s" in line for line in own["plan"])
    bare = worker.check_job({"job_id": "w3", "kind": "ugc", "spec": {
        "format": "wall_of_text", "persona": "mina", "wall": {"text": text},
        "timeline": [{"type": "reaction", "clip": "mina-tired-633", "loop": "pingpong"}]}})
    assert bare["ok"], bare["reasons"]
    for spec, reason in [
        ({"template": "mei-wall-of-text", "wall": {"text": ""}}, "write the text"),
        ({"template": "mei-wall-of-text", "wall": "a story"}, "wall must be a block"),
        ({"template": "mei-wall-of-text", "wall": {"text": "x" * 2201}}, None),       # over the 2,200 limit
        ({"template": "mei-wall-of-text", "duration": 900}, None),
        ({"timeline": [piece()], "format": "wall_of_fame"}, "the format must be one of"),
    ]:
        check = worker.check_job({"job_id": "w", "kind": "ugc", "spec": spec})
        assert not check["ok"] and check["code"] == "invalid_spec", spec
        if reason:
            assert any(reason in r for r in check["reasons"]), check["reasons"]


def test_a_piece_s_playback_speed_passes_and_is_checked_by_ugc(worker):
    """A piece's "speed" rides in the timeline, so the worker takes it as ugc.clean does."""
    fast = worker.check_job({"job_id": "s1", "kind": "ugc", "spec": {"timeline": [{**piece(), "speed": 2}]}})
    assert fast["ok"], fast["reasons"]
    too_fast = worker.check_job({"job_id": "s2", "kind": "ugc", "spec": {"timeline": [{**piece(), "speed": 9}]}})
    assert not too_fast["ok"] and too_fast["code"] == "invalid_spec"
    assert any("speed" in r for r in too_fast["reasons"]), too_fast["reasons"]


@pytest.mark.parametrize("job, code", [
    ({"job_id": "j", "kind": "ugc", "spec": {"timeline": [piece()], "render_with": "rm -rf"}}, "invalid_spec"),
    ({"job_id": "j", "kind": "ugc", "spec": {"timeline": []}}, "invalid_spec"),
    ({"job_id": "j", "kind": "ugc", "spec": {"timeline": [piece(file="../../etc/passwd")]}}, "invalid_spec"),
    ({"job_id": "j", "kind": "ugc", "spec": {"timeline": [piece()], "music": {"track": "no_such_track.mp3"}}}, "invalid_spec"),
    ({"job_id": "j", "kind": "ugc", "spec": "python tools/ugc_make.py"}, "invalid_spec"),
    ({"job_id": "j", "kind": "contrast", "spec": {}}, "unsupported_kind"),
    ({"job_id": "j; rm -rf ~", "kind": "ugc", "spec": {"timeline": [piece()]}}, "invalid_job"),
    ({"kind": "ugc", "spec": {"timeline": [piece()]}}, "invalid_job"),
    ("not a job", "invalid_job"),
])
def test_what_the_make_functions_would_not_accept_is_refused(worker, job, code):
    check = worker.check_job(job)
    assert not check["ok"] and check["code"] == code and check["reasons"]


def test_a_worker_that_only_takes_ugc(worker):
    job = {"job_id": "s1", "kind": "story", "approved_spend": True, "spec": {"format": "pixar_arc", "premise": "A cook"}}
    assert worker.check_job(job)["ok"]
    assert worker.check_job(job, capabilities=("ugc",))["code"] == "unsupported_kind"


# ------------------------------------------------------------------------ story ----

def story_job(job_id="job_story", **more) -> dict:
    return {"job_id": job_id, "kind": "story", "source": {"finding_id": "find_5"},
            "spec": {"premise": "A laid-off line cook opens a food truck", "format": "pixar_arc", "captions": "classic"},
            **more}


def test_a_story_job_needs_approval_and_calls_the_existing_entry_points(worker, working, monkeypatch, outdir, tiny_mp4):
    import commands
    import common
    calls: list = []

    def create_new_run(premise, config, log=print, engine=None, captions=None, screens=None, ready=None, length=None):
        calls.append(("create", premise, config["format"]["name"], engine, captions, screens, ready, length))
        run = outdir / "20261209-120000-a-laid-off-line-cook"
        write_json(run / "run.json", {"run_id": run.name, "premise": premise, "format": config["format"]["name"],
                                      "created_at": "2026-12-09T12:00:00"})
        return run

    def execute_new(run_dir, config, dry_run=False):
        calls.append(("execute", run_dir.name, dry_run))
        write_json(run_dir / "script.json", {"title": "The food truck", "characters": [], "shots": []})
        (run_dir / "final.mp4").write_bytes(tiny_mp4)
        cm.story_finished(run_dir, config)

    monkeypatch.setattr(commands, "create_new_run", create_new_run)
    monkeypatch.setattr(commands, "execute_new", execute_new)
    monkeypatch.setattr(common, "load_config", lambda format_name=None, cast=None, **k: {"format": {"name": format_name},
                                                                                         "cast": cast})
    working.answers = [(200, story_job())]
    assert worker.main(["--once"]) == 1                           # no approval: nothing is created
    assert calls == [] and statuses(working)[-1]["body"]["code"] == "spend_not_approved"

    working.answers = [(200, story_job("job_story_ok", approved_spend=True))]
    assert worker.main(["--once"]) == 0
    assert calls == [("create", "A laid-off line cook opens a food truck", "pixar_arc", None, "classic", [], None, None),
                     ("execute", "20261209-120000-a-laid-off-line-cook", False)]
    done = statuses(working)[-1]["body"]
    assert done["status"] == "succeeded" and done["production"]["kind"] == "video"
    assert done["production"]["production_id"] == "vidgen-job-job-story-ok"
    assert done["production"]["source"]["finding_id"] == "find_5"
    assert done["local_path"] == "runs/20261209-120000-a-laid-off-line-cook/final.mp4"


@pytest.mark.parametrize("spec", [
    {"format": "no_such_format", "premise": "x"},
    {"format": "pixar_arc"},
    {"format": "pixar_arc", "premise": "x", "captions": "sparkles"},
    {"format": "pixar_arc", "premise": "x", "engine": "shell"},
    {"format": "pixar_arc", "ready_script": "no_such_script"},
    {"format": "pixar_arc", "premise": "x", "steps": ["script"]},
])
def test_a_story_spec_is_checked(worker, spec):
    check = worker.check_job({"job_id": "s", "kind": "story", "approved_spend": True, "spec": spec})
    assert check["code"] == "invalid_spec", check


# ----------------------------------------------------------- when things fail ----

def test_a_failed_render_is_reported_and_not_tried_again(worker, working, monkeypatch, outdir):
    import ugc
    from common import StepError
    tries = []

    def make(spec, render=True, log=print):
        tries.append(1)
        raise StepError(f"ffmpeg failed in {outdir}/_ugc/somewhere")

    monkeypatch.setattr(ugc, "make", make)
    working.answers = [(200, ugc_job("job_bad"))]
    assert worker.main(["--once"]) == 1
    body = statuses(working)[-1]["body"]
    assert body["status"] == "failed" and body["code"] == "render_failed" and "ffmpeg failed" in body["message"]
    assert str(outdir) not in body["message"]                     # no folder of this computer in a report
    working.answers = [(200, ugc_job("job_bad"))]
    assert worker.main(["--once"]) == 1 and tries == [1]          # handed out again: reported, not re-made
    assert statuses(working)[-1]["body"]["code"] == "render_failed"


def test_any_crash_in_the_make_function_is_a_failed_job_not_a_crash(worker, working, monkeypatch):
    import ugc
    monkeypatch.setattr(ugc, "make", lambda *a, **k: (_ for _ in ()).throw(SystemExit(3)))
    working.answers = [(200, ugc_job("job_exit"))]
    assert worker.main(["--once"]) == 1
    assert statuses(working)[-1]["body"]["status"] == "failed"


def test_growth_os_out_of_reach_does_not_crash(worker, monkeypatch, fake_make, capsys):
    from growth_os import client
    monkeypatch.setattr(client, "RETRY_WAIT", 0.0)
    monkeypatch.setenv("GROWTH_OS_WORKER_ENABLED", "1")
    assert worker.main(["--once"]) == 2                           # enabled, not configured
    monkeypatch.setenv("GROWTH_OS_URL", "http://127.0.0.1:9")    # nothing listens there
    monkeypatch.setenv("GROWTH_OS_TOKEN", "test-token")
    assert worker.main(["--once"]) == 2
    assert worker.main(["--once", "--dry-run"]) == 2
    err = capsys.readouterr().err
    assert "could not ask" in err and "test-token" not in err and fake_make == []


def test_a_start_that_is_not_taken_means_nothing_is_made(worker, working, fake_make):
    working.answers = [(200, ugc_job("job_lost")), (409, {"error": "lease lost"})]
    assert worker.main(["--once"]) == 2
    assert fake_make == []
    working.answers = [(200, ugc_job("job_lost"))]                # next time it is simply done
    assert worker.main(["--once"]) == 0 and len(fake_make) == 1


def test_a_report_that_does_not_get_through_is_sent_again_next_time(worker, working, fake_make, outdir):
    # claim, running, the record itself, then the final report fails twice (one retry)
    working.answers = [(200, ugc_job("job_late")), (200, {}), (200, {}), (503, {}), (503, {})]
    assert worker.main(["--once"]) == 2
    kept = json.loads((outdir / "_growth_os" / "worker_jobs.json").read_text(encoding="utf-8"))
    assert kept["job_late"]["status"] == "succeeded" and kept["job_late"]["reported"] is False
    assert len(fake_make) == 1
    working.answers = [(200, {}), (204, None)]                    # next pass: the kept report first, then a claim
    before = len(working.requests)
    assert worker.main(["--once"]) == 0
    late = working.requests[before:]
    assert [r["path"] for r in late] == ["/api/v1/render-jobs/job_late/status", CLAIM]
    assert late[0]["body"]["status"] == "succeeded" and late[0]["body"]["production"]["production_id"] == "vidgen-job-job-late"
    assert len(fake_make) == 1
    kept = json.loads((outdir / "_growth_os" / "worker_jobs.json").read_text(encoding="utf-8"))
    assert kept["job_late"]["reported"] is True


def test_a_long_render_keeps_saying_running(worker, working, monkeypatch, outdir, tiny_mp4):
    import time
    import ugc
    monkeypatch.setattr(worker, "HEARTBEAT", 0.05)

    def slow_make(spec, render=True, log=print):
        time.sleep(0.4)
        video_id = ugc_video(outdir, tiny_mp4, "20261209-101509-slow")
        return {"id": video_id, "made": True, "folder": str(outdir / "_ugc" / video_id)}

    monkeypatch.setattr(ugc, "make", slow_make)
    working.answers = [(200, ugc_job("job_slow"))]
    assert worker.main(["--once"]) == 0
    sent = [r["body"]["status"] for r in statuses(working)]
    assert sent[0] == "running" and sent[-1] == "succeeded" and sent.count("running") >= 3


def test_records_switched_off_still_reports_a_record(worker, working, monkeypatch, outdir, tiny_mp4):
    import ugc
    monkeypatch.setenv("GROWTH_OS_META", "0")

    def make(spec, render=True, log=print):
        video_id = ugc_video(outdir, tiny_mp4, "20261209-101508-no-record")
        return {"id": video_id, "made": True, "folder": str(outdir / "_ugc" / video_id)}

    monkeypatch.setattr(ugc, "make", make)
    working.answers = [(200, ugc_job("job_off"))]
    assert worker.main(["--once"]) == 0
    done = statuses(working)[-1]["body"]
    assert done["status"] == "succeeded" and done["production"]["schema"] == "growth-os.creative/v1"
    assert not (outdir / "_ugc" / "20261209-101508-no-record" / "final.mp4.growthos.json").exists()


# ------------------------------------------------- one worker per output folder ----

def test_a_second_worker_in_the_same_folder_does_nothing(worker, working, fake_make, outdir, capsys):
    """Two workers on one computer would share the job list: the second would find the first
    one's job "running" there, take it for a crash and report it failed while it is being made."""
    working.answers = [(200, ugc_job())]
    first = worker.hold_lock()                               # the first worker, still working
    assert first not in (None, False)
    try:
        assert worker.main(["--once"]) == 3
        assert working.requests == [] and fake_make == []    # it asked for nothing and made nothing
        assert "another worker is already working in this output folder" in capsys.readouterr().err
        working.answers = [(204, None)]
        assert worker.main(["--dry-run"]) == 0               # a dry run makes nothing, so it needs no lock
    finally:
        worker.release_lock(first)
    working.answers = [(200, ugc_job())]
    assert worker.main(["--once"]) == 0                      # the first one is gone: the job is made
    assert len(fake_make) == 1 and (outdir / "_growth_os" / "worker.lock").is_file()
    working.answers = [(204, None)]
    assert worker.main(["--once"]) == 0                      # and the lock was given back when it finished


def test_a_worker_that_dies_gives_the_lock_back(worker, outdir):
    import sys
    import time
    code = ("import importlib.util, sys, time; sys.path.insert(0, sys.argv[1]); import common; from pathlib import Path; "
            "common.RUNS_DIR = Path(sys.argv[2]); "
            "spec = importlib.util.spec_from_file_location('w', sys.argv[1] + '/tools/growth_os_worker.py'); "
            "w = importlib.util.module_from_spec(spec); spec.loader.exec_module(w); "
            "held = w.hold_lock(); print('held' if held not in (None, False) else 'not held', flush=True); time.sleep(60)")
    other = subprocess.Popen([sys.executable, "-c", code, str(ROOT), str(outdir)], stdout=subprocess.PIPE, text=True)
    try:
        assert other.stdout.readline().strip() == "held"
        assert worker.hold_lock() is False                   # held by the other process
    finally:
        other.kill()
        other.wait()
    for _ in range(50):                                      # the system frees it when the process ends
        mine = worker.hold_lock()
        if mine is not False:
            break
        time.sleep(0.1)
    assert mine not in (None, False)
    worker.release_lock(mine)
