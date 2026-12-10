"""Which code a worker runs (growth_os/checkout.py) and the update command
(tools/growth_os_worker_update.py), in both layouts: VidGen as its own repository, and VidGen as
the folder vidgen/ of another one. Every repository is made inside the test's own temporary
folder; no network, no pip, nothing rendered."""
from __future__ import annotations

import json
import subprocess
import threading

import pytest

from conftest import HAVE_GIT, Checkouts, commit_files, git, load_tool

from growth_os import checkout

pytestmark = pytest.mark.skipif(not HAVE_GIT, reason="needs git")

LAYOUTS = pytest.mark.parametrize("folder", ["", "vidgen"], ids=["own-repository", "growth-os-folder"])


@pytest.fixture
def tool(monkeypatch):
    mod = load_tool("growth_os_worker_update")
    monkeypatch.setattr(mod, "LOCK_PAUSE", 0.05)
    return mod


@pytest.fixture
def worker(monkeypatch, outdir):
    mod = load_tool("growth_os_worker")
    monkeypatch.setattr(mod, "load_env", lambda: None)
    return mod


class Run:
    """One update with pip and the self-check replaced, and what they were called with."""

    def __init__(self, tool, worker, repos: Checkouts, capsys):
        self.tool, self.worker, self.repos, self.capsys = tool, worker, repos, capsys
        self.installed, self.checked = [], []
        self.pip_ok = self.check_ok = True

    def __call__(self, **more) -> dict:
        def install(path):
            self.installed.append(path.relative_to(self.repos.vidgen).as_posix())
            return self.pip_ok

        def check(root):
            self.checked.append(root)
            return self.check_ok
        result = self.tool.update(self.repos.vidgen, install=install, check=check, worker=self.worker, **more)
        self.out = self.capsys.readouterr().out
        return result


@pytest.fixture
def run(tool, worker, tmp_path, capsys, request):
    folder = request.node.callspec.params.get("folder", "") if hasattr(request.node, "callspec") else ""
    return Run(tool, worker, Checkouts(tmp_path / "repos", folder), capsys)


# ------------------------------------------------------------ which code is this ----

def no_git_command(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError("git")
    monkeypatch.setattr(checkout.subprocess, "run", missing)


@LAYOUTS
def test_the_commit_is_read_from_the_files_without_the_git_command(tmp_path, monkeypatch, folder):
    repos = Checkouts(tmp_path, folder)
    head = repos.head()
    git(repos.work, "pack-refs", "--all")                    # the branch now only in packed-refs
    git(repos.work, "worktree", "add", "-q", "-b", "side", str(tmp_path / "second"))
    no_git_command(monkeypatch)
    info = checkout.describe(repos.vidgen)
    assert info["commit"] == head and info["short"] == head[:7] and info["branch"] == "main"
    assert info["dirty"] is None                             # only git can say, and it is not there
    assert info["layout"] == ("subfolder" if folder else "standalone") and info["folder"] == folder
    assert info["top"] == repos.work.resolve()
    second = checkout.describe(tmp_path / "second" / folder if folder else tmp_path / "second")
    assert second["commit"] == head and second["branch"] == "side"      # a worktree: .git is a file there
    assert checkout.label(info) == f"VidGen {head[:7]}"


def test_a_detached_head_a_new_commit_and_no_checkout_at_all(tmp_path, monkeypatch):
    repos = Checkouts(tmp_path / "r")
    first = repos.head()
    second = commit_files(repos.work, {"ugc.py": "VERSION = 2\n"})
    assert checkout.describe(repos.work)["commit"] == second
    git(repos.work, "checkout", "-q", "--detach", first)
    info = checkout.describe(repos.work)
    assert info["commit"] == first and info["branch"] is None
    plain = tmp_path / "plain"
    plain.mkdir()
    nothing = checkout.describe(plain)
    assert nothing["layout"] == "no-git" and nothing["commit"] is None and nothing["dirty"] is None
    assert checkout.label(nothing) == "VidGen (commit unknown)"
    # files this cannot read: git is asked instead
    monkeypatch.setattr(checkout, "head_from_files", lambda found: (None, None))
    assert checkout.describe(repos.work)["commit"] == first


@LAYOUTS
def test_local_changes_count_only_for_tracked_files_inside_vidgen(tmp_path, folder):
    repos = Checkouts(tmp_path, folder)
    assert checkout.describe(repos.vidgen)["dirty"] is False
    (repos.vidgen / "assets").mkdir()
    (repos.vidgen / "assets" / "clip.mp4").write_bytes(b"media a checkout was given by hand")
    assert checkout.describe(repos.vidgen)["dirty"] is False          # untracked: not a change to the code
    if folder:
        (repos.work / "package.json").write_text("{\"changed\": true}\n", encoding="utf-8")
        assert checkout.describe(repos.vidgen)["dirty"] is False      # the web app's file, not VidGen's
    (repos.vidgen / "ugc.py").write_text("VERSION = 99\n", encoding="utf-8")
    info = checkout.describe(repos.vidgen)
    assert info["dirty"] is True and checkout.label(info).endswith("+changes")


# ------------------------------------------------------------------- the update ----

@LAYOUTS
def test_nothing_new_changes_nothing(run, folder):
    before = run.repos.head()
    result = run()
    assert result == {"code": 0, "updated": False, "previous": before, "current": before}
    assert "already up to date" in run.out and run.installed == [] and run.checked == []
    assert run(always_check=True)["code"] == 0 and len(run.checked) == 1       # --check: the check alone
    run.check_ok = False
    assert run(always_check=True)["code"] == run.tool.CHECK_FAILED


@LAYOUTS
def test_a_fast_forward_without_new_requirements_installs_nothing(run, outdir, folder):
    before = run.repos.head()
    new = run.repos.publish({run.repos.inside("ugc.py"): "VERSION = 2\n"})
    result = run()
    assert result == {"code": 0, "updated": True, "previous": before, "current": new}
    assert run.repos.head() == new and (run.repos.vidgen / "ugc.py").read_text() == "VERSION = 2\n"
    assert run.installed == [] and run.checked == [run.repos.vidgen.resolve()]
    assert "nothing to install" in run.out and f"{before[:7]} -> {new[:7]}" in run.out
    assert git(run.repos.work, "symbolic-ref", "--short", "HEAD") == "main"    # still on its branch
    note = json.loads((outdir / "_growth_os" / "worker_update.json").read_text(encoding="utf-8"))
    assert note["previous"] == before and note["current"] == new and note["ok"] is True
    held = run.worker.hold_lock()                            # the lock it took was given back
    assert held not in (None, False)
    run.worker.release_lock(held)


@LAYOUTS
def test_requirements_are_installed_only_when_vidgens_own_file_changed(run, folder):
    run.repos.publish({run.repos.inside("requirements.txt"): "PyYAML>=6.0\nPillow>=10.0\n",
                       run.repos.inside("requirements-dev.txt"): "pytest\n",
                       run.repos.inside("skills/x/requirements.txt"): "not-top-level\n"})
    assert run()["code"] == 0
    assert run.installed == ["requirements-dev.txt", "requirements.txt"] and len(run.checked) == 1


def test_another_projects_requirements_do_not_count(tmp_path, tool, worker, capsys):
    """In the Growth OS layout a commit that touches only the web app installs nothing."""
    run = Run(tool, worker, Checkouts(tmp_path / "repos", "vidgen"), capsys)
    new = run.repos.publish({"requirements.txt": "the web app's own\n", "package.json": "{\"v\": 2}\n"})
    assert run()["updated"] is True and run.repos.head() == new
    assert run.installed == [] and "nothing inside vidgen/ changes" in run.out and len(run.checked) == 1


@LAYOUTS
def test_local_changes_stop_the_update_and_are_kept(run, folder):
    before = run.repos.head()
    run.repos.publish({run.repos.inside("ugc.py"): "VERSION = 2\n"})
    mine = run.repos.vidgen / "ugc.py"
    mine.write_text("VERSION = 'mine'\n", encoding="utf-8")
    result = run()
    assert result["code"] == run.tool.REFUSED and result["updated"] is False
    assert run.repos.head() == before and mine.read_text() == "VERSION = 'mine'\n"
    assert "local changes" in run.out and "stash" in run.out and "Nothing was changed" in run.out
    assert run.installed == [] and run.checked == []
    assert run(dry_run=True)["code"] == run.tool.REFUSED     # a dry run says the same


@LAYOUTS
def test_commits_of_its_own_are_never_rebased_or_dropped(run, folder):
    theirs = run.repos.publish({run.repos.inside("ugc.py"): "VERSION = 2\n"})
    git(run.repos.work, "config", "user.name", "Test")
    git(run.repos.work, "config", "user.email", "test@example.invalid")
    mine = commit_files(run.repos.work, {run.repos.inside("notes.txt"): "a local commit\n"})
    result = run()
    assert result["code"] == run.tool.REFUSED and run.repos.head() == mine
    assert "not a fast-forward" in run.out and "1 commit(s)" in run.out
    assert f'git -C "{run.repos.work.resolve()}" merge {theirs[:12]}' in run.out and "Nothing was changed" in run.out
    assert run.checked == []


def test_a_checkout_that_is_ahead_has_nothing_to_do(run):
    git(run.repos.work, "config", "user.name", "Test")
    git(run.repos.work, "config", "user.email", "test@example.invalid")
    mine = commit_files(run.repos.work, {"notes.txt": "a local commit\n"})
    assert run() == {"code": 0, "updated": False, "previous": mine, "current": mine}
    assert "1 commit(s) ahead" in run.out


@LAYOUTS
def test_a_dry_run_changes_nothing(run, outdir, folder):
    before = run.repos.head()
    new = run.repos.publish({run.repos.inside("requirements.txt"): "PyYAML>=7\n"})
    result = run(dry_run=True)
    assert result["code"] == 0 and result["updated"] is False and run.repos.head() == before
    assert new[:7] in run.out and "Nothing was changed" in run.out
    assert run.installed == [] and run.checked == []
    # not even fetched: the new commit is not in the checkout, and no lock or note was made
    assert subprocess.run(["git", "-C", str(run.repos.work), "cat-file", "-e", new], capture_output=True).returncode != 0
    assert not (outdir / "_growth_os").exists()
    git(run.repos.work, "fetch", "-q", "origin")             # once the commit is known, a dry run says what would change
    result = run(dry_run=True)
    assert result["code"] == 0 and run.repos.head() == before and "would install requirements.txt" in run.out


@LAYOUTS
def test_a_failed_check_prints_the_way_back_and_does_not_take_it(run, outdir, folder):
    before = run.repos.head()
    new = run.repos.publish({run.repos.inside("ugc.py"): "raise SystemExit('broken')\n",
                             run.repos.inside("requirements.txt"): "PyYAML>=7\n"})
    run.check_ok = False
    result = run()
    assert result["code"] == run.tool.CHECK_FAILED and result["updated"] is True
    assert run.repos.head() == new                           # it tells; it does not go back by itself
    back = f'git -C "{run.repos.work.resolve()}" checkout --detach {before}'
    assert back in run.out and "pip install -r" in run.out and "Nothing is thrown away" in run.out
    note = json.loads((outdir / "_growth_os" / "worker_update.json").read_text(encoding="utf-8"))
    assert note["ok"] is False and note["previous"] == before
    # the printed command does what it says, and the branch keeps the new commit
    git(run.repos.work, "checkout", "-q", "--detach", before)
    assert run.repos.head() == before and git(run.repos.work, "rev-parse", "main") == new
    assert (run.repos.vidgen / "ugc.py").read_text() == "VERSION = 1\n"
    # from there an update has to be told what to follow
    result = run()
    assert result["code"] == run.tool.REFUSED and "no branch is checked out" in run.out and run.repos.head() == before


def test_pip_failing_counts_like_a_failed_check(run):
    before = run.repos.head()
    run.repos.publish({"requirements.txt": "PyYAML>=7\n"})
    run.pip_ok = False
    result = run()
    assert result["code"] == run.tool.CHECK_FAILED and "pip could not install requirements.txt" in run.out
    assert f"checkout --detach {before}" in run.out and run.checked == []
    assert run(no_install=True)["code"] == 0                 # already there: nothing more to do


def test_no_install_leaves_pip_alone(run):
    run.repos.publish({"requirements.txt": "PyYAML>=7\n"})
    assert run(no_install=True)["code"] == 0
    assert run.installed == [] and "--no-install" in run.out and len(run.checked) == 1


def test_a_tag_or_another_branch_can_be_followed(run, monkeypatch):
    new = run.repos.publish({"ugc.py": "VERSION = 2\n"})
    git(run.repos.seed, "tag", "v2")
    git(run.repos.seed, "push", "-q", "origin", "v2")
    later = run.repos.publish({"ugc.py": "VERSION = 3\n"})
    assert run(ref="v2")["current"] == new and run.repos.head() == new          # the tag, not the branch's newest
    monkeypatch.setenv("GROWTH_OS_WORKER_UPDATE_REF", "main")
    assert run()["current"] == later
    assert run(ref="no-such-branch")["code"] == run.tool.UNREACHABLE and run.repos.head() == later
    assert run(ref="../x")["code"] == run.tool.REFUSED
    assert run(remote="nowhere")["code"] == run.tool.REFUSED and "no remote named nowhere" in run.out


def test_a_remote_that_cannot_be_reached_changes_nothing(run):
    before = run.repos.head()
    git(run.repos.work, "remote", "set-url", "origin", str(run.repos.work.parent / "gone.git"))
    result = run()
    assert result["code"] == run.tool.UNREACHABLE and run.repos.head() == before and "Nothing was changed" in run.out
    assert run(dry_run=True)["code"] == run.tool.UNREACHABLE


def test_a_folder_that_is_not_a_checkout(tool, worker, tmp_path, capsys):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert tool.update(plain, worker=worker)["code"] == tool.REFUSED
    assert "not a git checkout" in capsys.readouterr().out
    assert tool.look(plain)["state"] == "unknown"


def test_a_password_in_a_remote_address_is_never_printed(tool):
    said = tool.safe("fatal: unable to access 'https://alex:ghp_secret123@github.com/x/y.git/': 403")
    assert "ghp_secret123" not in said and "alex" not in said and "github.com/x/y.git" in said


# ---------------------------------------------------------- a worker is running ----

@LAYOUTS
def test_it_refuses_while_a_worker_holds_the_lock(run, folder):
    before = run.repos.head()
    run.repos.publish({run.repos.inside("ugc.py"): "VERSION = 2\n"})
    held = run.worker.hold_lock()
    assert held not in (None, False)
    try:
        result = run()
        assert result["code"] == run.tool.BUSY and run.repos.head() == before
        assert "a worker is running here" in run.out and "--wait" in run.out
        run.worker.remember("job_9", status="running", kind="ugc")
        assert run()["code"] == run.tool.BUSY and "making a video here right now (job job_9)" in run.out
        assert run(dry_run=True)["code"] == 0 and "A real update would refuse" in run.out
        assert run(wait=0.002)["code"] == run.tool.BUSY      # waited its 0.12 seconds, still held
    finally:
        run.worker.release_lock(held)
    assert run.repos.head() == before and run.checked == []


def test_with_wait_it_starts_when_the_worker_has_stopped(run):
    new = run.repos.publish({"ugc.py": "VERSION = 2\n"})
    held = run.worker.hold_lock()
    threading.Timer(0.3, lambda: run.worker.release_lock(held)).start()
    result = run(wait=0)                                      # 0: as long as it takes
    assert result["code"] == 0 and run.repos.head() == new and "waiting for it to stop" in run.out
    again = run.worker.hold_lock()                            # and it gave the lock back
    assert again not in (None, False)
    run.worker.release_lock(again)


def test_the_worker_itself_may_update_under_its_own_lock(run):
    new = run.repos.publish({"ugc.py": "VERSION = 2\n"})
    held = run.worker.hold_lock()
    try:
        assert run(have_lock=True)["updated"] is True and run.repos.head() == new
        assert run.worker.hold_lock() is False                # still the worker's: the update did not free it
    finally:
        run.worker.release_lock(held)


# ------------------------------------------------------- is this checkout behind? ----

@LAYOUTS
def test_look_asks_the_remote_and_fetches_nothing(tool, tmp_path, folder):
    repos = Checkouts(tmp_path, folder)
    first = repos.head()
    assert tool.look(repos.vidgen)["state"] == "current"
    new = repos.publish({repos.inside("ugc.py"): "VERSION = 2\n"})
    seen = tool.look(repos.vidgen)
    assert seen["state"] == "behind" and seen["theirs"] == new and seen["local"] == first
    assert (seen["remote"], seen["ref"]) == ("origin", "main")
    assert subprocess.run(["git", "-C", str(repos.work), "cat-file", "-e", new], capture_output=True).returncode != 0
    git(repos.work, "pull", "-q", "--ff-only")
    assert tool.look(repos.vidgen)["state"] == "current"
    git(repos.work, "config", "user.name", "Test")
    git(repos.work, "config", "user.email", "test@example.invalid")
    commit_files(repos.work, {repos.inside("notes.txt"): "mine\n"})
    assert tool.look(repos.vidgen)["state"] == "ahead"
    repos.publish({repos.inside("ugc.py"): "VERSION = 3\n"})
    assert tool.look(repos.vidgen)["state"] == "behind"      # not fetched yet: all it knows is "something new"
    git(repos.work, "fetch", "-q", "origin")
    assert tool.look(repos.vidgen)["state"] == "differs"
    git(repos.work, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    gone = tool.look(repos.vidgen)
    assert gone["state"] == "unknown" and "could not ask origin" in gone["reason"]


def test_the_real_self_check_is_the_workers_own_check_in_a_new_process(tool, worker, tmp_path, capsys):
    """Not replaced here: the repositories carry a stand-in tools/growth_os_worker.py, and the
    update runs it with --check the way it runs the real one."""
    repos = Checkouts(tmp_path)
    repos.publish({"ugc.py": "VERSION = 2\n"})
    assert tool.update(repos.vidgen, worker=worker, install=lambda p: True)["code"] == 0
    repos.publish({"tools/growth_os_worker.py": "import sys\nprint('check FAILED: stand-in')\nsys.exit(1)\n"})
    result = tool.update(repos.vidgen, worker=worker, install=lambda p: True)
    assert result["code"] == tool.CHECK_FAILED and "checkout --detach" in capsys.readouterr().out
