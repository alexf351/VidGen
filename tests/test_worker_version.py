"""The worker says which code it runs, checks itself (--check), and can look for updates between
jobs (off unless GROWTH_OS_WORKER_AUTO_UPDATE is set). None of these tests needs the footage:
the job check and the make function are replaced, Growth OS is the stand-in on this computer,
and every git repository is the test's own."""
from __future__ import annotations

import pytest

from conftest import HAVE_FFMPEG, HAVE_GIT, Checkouts, git, load_tool

from test_growth_os_creative_meta import ugc_video

CLAIM = "/api/v1/render-jobs/claim"


@pytest.fixture
def worker(monkeypatch, outdir):
    mod = load_tool("growth_os_worker")
    monkeypatch.setattr(mod, "load_env", lambda: None)          # the machine's .env is never read by a test
    return mod


@pytest.fixture
def working(monkeypatch, growth_os_server):
    monkeypatch.setenv("GROWTH_OS_URL", growth_os_server.url)
    monkeypatch.setenv("GROWTH_OS_TOKEN", "test-token")
    monkeypatch.setenv("GROWTH_OS_WORKER_ENABLED", "1")
    return growth_os_server


@pytest.fixture
def any_job(worker, monkeypatch, outdir, tiny_mp4):
    """A job that passes the check and is "made" without footage: the check and the make
    function are stand-ins, the reports are the worker's own."""
    monkeypatch.setattr(worker, "check_job", lambda job, capabilities=None: {
        "ok": True, "code": None, "reasons": [], "plan": [], "kind": "ugc", "job_id": job["job_id"],
        "spec": {"name": "x"}, "call": "stand-in"})

    def make(spec):
        video_id = ugc_video(outdir, tiny_mp4, "20261209-121500-version-check")
        return outdir / "_ugc" / video_id / "final.mp4", video_id
    monkeypatch.setitem(worker.MAKERS, "ugc", make)
    return {"job_id": "job_v1", "kind": "ugc", "spec": {"name": "x"}}


def bodies(server, ending: str) -> list[dict]:
    return [r["body"] for r in server.requests if r["path"].endswith(ending)]


# ------------------------------------------------------------ which code is this ----

def test_every_start_says_which_code_runs(worker, capsys):
    assert worker.main([]) == 0                                   # a dry run
    out = capsys.readouterr().out
    info = worker.version_info()
    assert f"worker version {worker.WORKER_VERSION}" in out and "growth-os.render-job/v1" in out
    if info["commit"]:
        assert info["short"] in out and len(info["commit"]) >= 40
    assert worker.main(["--version"]) == 0
    line = capsys.readouterr().out.strip()
    assert line.startswith("VidGen ") and "[worker]" not in line and line.count("\n") == 0


def test_the_running_report_carries_the_version_in_a_field_growth_os_stores(worker, working, any_job):
    """Growth OS keeps a report's message (progress.message, shown on the queue page) and
    nothing else of the worker's, so that is where the version goes."""
    working.answers = [(200, any_job)]
    assert worker.main(["--once", "--worker-name", "bench-1"]) == 0
    claim = bodies(working, "/claim")[0]
    assert set(claim) == {"worker", "capabilities"}               # the claim is what it always was
    running, done = bodies(working, "/status")
    label = worker.checkout.label(worker.version_info())
    assert running["message"] == f"rendering on this computer ({label}, worker {worker.WORKER_VERSION})"
    assert set(running) == {"schema", "worker", "status", "message", "code"}
    assert set(done) == {"schema", "worker", "status", "message", "code", "production", "local_path"}
    assert done["message"] == "made"


def test_the_version_as_a_field_only_when_switched_on(worker, working, any_job, monkeypatch):
    monkeypatch.setenv("GROWTH_OS_WORKER_SEND_INFO", "1")
    working.answers = [(200, any_job)]
    assert worker.main(["--once"]) == 0
    info = worker.version_info()
    expected = {"commit": info["commit"], "dirty": info["dirty"], "branch": info["branch"], "layout": info["layout"],
                "worker_version": worker.WORKER_VERSION, "update": None}
    assert bodies(working, "/claim")[0]["worker_info"] == expected
    assert all(b["worker_info"] == expected for b in bodies(working, "/status"))
    for value in ("0", "true", ""):                               # only "1" switches it on
        monkeypatch.setenv("GROWTH_OS_WORKER_SEND_INFO", value)
        assert worker.worker_info() is None


@pytest.mark.skipif(not HAVE_GIT, reason="needs git")
def test_the_version_is_the_checkouts_in_the_growth_os_layout_too(worker, monkeypatch, tmp_path):
    repos = Checkouts(tmp_path, "vidgen")
    monkeypatch.setattr(worker, "ROOT", repos.vidgen)
    info = worker.version_info(fresh=True)
    assert info["commit"] == repos.head() and info["layout"] == "subfolder" and info["folder"] == "vidgen"
    assert "the folder vidgen/ of another repository" in worker.version_line(info)
    assert "no local changes" in worker.version_line(info)


# ------------------------------------------------------------------- --check ----

def test_check_asks_nothing_and_makes_nothing(worker, monkeypatch, capsys, outdir):
    from growth_os import client

    def no_network(*args, **kwargs):
        raise AssertionError("--check reached for the network")
    monkeypatch.setattr(client, "post_json", no_network)
    monkeypatch.setenv("GROWTH_OS_URL", "https://growth-os.example")
    monkeypatch.setenv("GROWTH_OS_TOKEN", "test-token")
    monkeypatch.setenv("GROWTH_OS_WORKER_ENABLED", "1")           # even switched on, --check only checks
    before = sorted(p.name for p in outdir.iterdir())
    rc = worker.main(["--check"])
    out = capsys.readouterr().out
    assert rc == (0 if HAVE_FFMPEG else 1)
    assert "a job that asks to post" in out and "a story job without approval" in out and "NOT refused" not in out
    assert f"worker version {worker.WORKER_VERSION}" in out and "growth-os.example" in out and "test-token" not in out
    assert ("check passed" in out) == HAVE_FFMPEG
    assert sorted(p.name for p in outdir.iterdir()) == before     # no lock, no job list, no video


def test_check_fails_when_a_safety_refusal_is_broken(worker, monkeypatch, capsys):
    """The reason the update runs --check: new code that lets a posting job through must not pass."""
    monkeypatch.setattr(worker, "posting_fields", lambda value, where="job": [])
    assert worker.main(["--check"]) == 1
    out = capsys.readouterr().out
    assert "FAIL  a job that asks to post" in out and "check FAILED" in out


def test_check_fails_on_a_module_that_does_not_load(worker, monkeypatch, capsys):
    real = worker.importlib.import_module

    def broken(name, *args, **kwargs):
        if name == "ugc_text":
            raise SyntaxError("invalid syntax")
        return real(name, *args, **kwargs)
    monkeypatch.setattr(worker.importlib, "import_module", broken)
    assert worker.main(["--check"]) == 1
    assert "FAIL  import ugc_text" in capsys.readouterr().out


def test_check_reports_missing_media_as_a_note_not_a_failure(worker, monkeypatch, capsys):
    class Missing:
        @staticmethod
        def status(folder):
            return {"listed": 3, "present": 1, "missing": ["a.mp4", "b.mp4"], "wrong_size": [],
                    "groups": {"app-clips": {"title": "Iro 4.0 app clips", "used_by": "UGC videos", "listed": 3, "missing": 2}}}
    monkeypatch.setattr(worker, "_tool", lambda name: Missing)
    rc = worker.main(["--check", "--capabilities", "ugc"])
    out = capsys.readouterr().out
    assert "WARN  media: Iro 4.0 app clips" in out and "2 of 3 files are not here" in out
    assert rc == (0 if HAVE_FFMPEG else 1)


# ----------------------------------------------------- updates, between jobs ----

class FakeUpdate:
    """tools/growth_os_worker_update.py as the worker uses it: look() and update()."""
    OK, CHECK_FAILED = 0, 4

    def __init__(self, state="behind", result=None):
        self.seen = {"state": state, "local": "a" * 40, "theirs": "b" * 40, "remote": "origin", "ref": "main", "reason": None}
        self.result = result or {"code": 0, "updated": True}
        self.looks, self.updates = 0, []

    def look(self, root):
        self.looks += 1
        return dict(self.seen)

    def update(self, root, **kwargs):
        self.updates.append(kwargs)
        return dict(self.result)


def test_it_never_looks_for_updates_unless_asked(worker, monkeypatch):
    def never(name):
        raise AssertionError("the update tool was loaded although the setting is off")
    monkeypatch.setattr(worker, "_tool", never)
    assert worker.auto_update_mode() == "" and worker.between_jobs() is None
    for value in ("1", "yes", "on", "true"):                      # only notify and apply mean something
        monkeypatch.setenv("GROWTH_OS_WORKER_AUTO_UPDATE", value)
        assert worker.between_jobs() is None
    assert worker.stamp().endswith(f"worker {worker.WORKER_VERSION}")


def test_notify_says_it_once_and_in_the_next_report(worker, working, any_job, monkeypatch, capsys):
    fake = FakeUpdate("behind")
    monkeypatch.setattr(worker, "_tool", lambda name: fake)
    monkeypatch.setenv("GROWTH_OS_WORKER_AUTO_UPDATE", "notify")
    assert worker.between_jobs() is None and fake.updates == []   # it tells; it changes nothing
    out = capsys.readouterr().out
    assert out.count("update available") == 1 and "origin/main is at bbbbbbb" in out and "growth_os_worker_update.py" in out
    assert worker.between_jobs() is None and fake.looks == 1      # not again before the interval is over
    worker._UPDATE["at"] = None
    assert worker.between_jobs() is None and fake.looks == 2
    assert "update available" not in capsys.readouterr().out      # the same commit: not said twice
    working.answers = [(200, any_job)]
    assert worker.work_once("bench-1", worker.CAPABILITIES) == 0
    assert bodies(working, "/status")[0]["message"].endswith("; update available: bbbbbbb)")
    fake.seen["state"] = "current"                                # updated by hand since: the notice goes
    worker._UPDATE["at"] = None
    worker.between_jobs()
    assert "update available" not in worker.stamp()


def test_the_interval_has_a_floor(worker, monkeypatch):
    fake = FakeUpdate("current")
    monkeypatch.setattr(worker, "_tool", lambda name: fake)
    monkeypatch.setenv("GROWTH_OS_WORKER_AUTO_UPDATE", "notify")
    monkeypatch.setenv("GROWTH_OS_WORKER_UPDATE_MINUTES", "0")    # asked for "always": still at most every 5 minutes
    clock = [1000.0]
    monkeypatch.setattr(worker.time, "monotonic", lambda: clock[0])
    worker.between_jobs()
    clock[0] += 299
    worker.between_jobs()
    assert fake.looks == 1
    clock[0] += 2
    worker.between_jobs()
    assert fake.looks == 2


def test_apply_updates_between_jobs_and_asks_for_a_restart(worker, monkeypatch, capsys):
    fake = FakeUpdate("behind", {"code": 0, "updated": True})
    monkeypatch.setattr(worker, "_tool", lambda name: fake)
    monkeypatch.setenv("GROWTH_OS_WORKER_AUTO_UPDATE", "apply")
    assert worker.between_jobs(("ugc",)) == "restart"
    assert fake.updates[0]["have_lock"] is True and fake.updates[0]["capabilities"] == ("ugc",)
    assert "updating now, between jobs" in capsys.readouterr().out


def test_apply_stops_the_worker_when_the_new_code_fails_its_check(worker, monkeypatch):
    fake = FakeUpdate("behind", {"code": 4, "updated": True})
    monkeypatch.setattr(worker, "_tool", lambda name: fake)
    monkeypatch.setenv("GROWTH_OS_WORKER_AUTO_UPDATE", "apply")
    assert worker.between_jobs() == "stop"


def test_apply_carries_on_when_the_update_is_refused_and_does_not_try_again(worker, monkeypatch, capsys):
    fake = FakeUpdate("behind", {"code": 1, "updated": False})
    monkeypatch.setattr(worker, "_tool", lambda name: fake)
    monkeypatch.setenv("GROWTH_OS_WORKER_AUTO_UPDATE", "apply")
    assert worker.between_jobs() is None
    assert "keeps running the code it has" in capsys.readouterr().err
    worker._UPDATE["at"] = None
    assert worker.between_jobs() is None and len(fake.updates) == 1          # the same commit is not tried twice
    fake.seen["theirs"] = "c" * 40                                           # the remote moved: try again
    worker._UPDATE["at"] = None
    worker.between_jobs()
    assert len(fake.updates) == 2


def test_a_checkout_with_commits_of_its_own_is_only_told(worker, monkeypatch, capsys):
    fake = FakeUpdate("differs")
    monkeypatch.setattr(worker, "_tool", lambda name: fake)
    monkeypatch.setenv("GROWTH_OS_WORKER_AUTO_UPDATE", "apply")
    assert worker.between_jobs() is None and fake.updates == []
    assert "commits of its own" in capsys.readouterr().out


def test_the_loop_gives_the_lock_back_and_starts_again_after_an_update(worker, working, monkeypatch):
    steps = iter(["restart"])
    started = []

    def restart(argv):
        held = worker.hold_lock()                                 # free again: the new process can take it
        started.append((list(argv), held not in (None, False)))
        worker.release_lock(held)
        return 0
    monkeypatch.setattr(worker, "between_jobs", lambda capabilities=None: next(steps))
    monkeypatch.setattr(worker, "restart", restart)
    working.answers = [(204, None)]
    assert worker.main(["--worker-name", "bench-1", "--interval", "5"]) == 0
    assert started == [(["--worker-name", "bench-1", "--interval", "5"], True)]
    assert [r["path"] for r in working.requests] == [CLAIM]       # one pass, then the restart; no second ask


def test_the_loop_stops_with_its_own_exit_code_when_the_new_code_is_broken(worker, working, monkeypatch, capsys):
    monkeypatch.setattr(worker, "between_jobs", lambda capabilities=None: "stop")
    working.answers = [(204, None)]
    assert worker.main([]) == 4
    assert "failed its self-check" in capsys.readouterr().err
    held = worker.hold_lock()
    assert held not in (None, False)
    worker.release_lock(held)


def test_once_never_looks_for_updates(worker, working, monkeypatch):
    def never(capabilities=None):
        raise AssertionError("--once looked for an update")
    monkeypatch.setattr(worker, "between_jobs", never)
    monkeypatch.setenv("GROWTH_OS_WORKER_AUTO_UPDATE", "apply")
    working.answers = [(204, None)]
    assert worker.main(["--once"]) == 0


@pytest.mark.skipif(not HAVE_GIT, reason="needs git")
@pytest.mark.parametrize("folder", ["", "vidgen"], ids=["own-repository", "growth-os-folder"])
def test_apply_with_the_real_update_on_a_real_checkout(worker, monkeypatch, tmp_path, capsys, folder):
    """The whole path, nothing replaced but the place: the worker holds its lock, sees its checkout
    is behind, runs the real update (fetch, fast-forward, the check in a new process) and asks for
    a restart. The repositories carry a stand-in for the worker's --check."""
    repos = Checkouts(tmp_path, folder)
    monkeypatch.setattr(worker, "ROOT", repos.vidgen)
    monkeypatch.setenv("GROWTH_OS_WORKER_AUTO_UPDATE", "apply")
    held = worker.hold_lock()
    try:
        assert worker.between_jobs() is None                      # nothing new
        new = repos.publish({repos.inside("ugc.py"): "VERSION = 2\n"})
        worker._UPDATE["at"] = None
        assert worker.between_jobs() == "restart"
        assert repos.head() == new and worker.hold_lock() is False            # updated under the worker's own lock
        broken = repos.publish({repos.inside("tools/growth_os_worker.py"): "import sys\nsys.exit(1)\n"})
        worker._UPDATE["at"] = None
        assert worker.between_jobs() == "stop"
        assert repos.head() == broken and f"checkout --detach {new}" in capsys.readouterr().out
    finally:
        worker.release_lock(held)
    assert git(repos.work, "status", "--porcelain", "--untracked-files=no") == ""
