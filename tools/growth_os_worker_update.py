"""Bring the VidGen code on this rendering computer up to date (docs/worker-update.md).

    python tools/growth_os_worker_update.py --dry-run      # say what would happen; change nothing
    python tools/growth_os_worker_update.py                # update, then check that it still works
    python tools/growth_os_worker_update.py --wait         # the same, once the running worker has stopped
    python tools/growth_os_worker_update.py --ref v1.4     # follow another branch, or a tag

It works where VidGen is its own checkout and where it is a folder of another repository
(Growth OS keeps it in vidgen/): the checkout is the nearest .git above VidGen's folder.

What it does, in this order, and stops at the first thing that is not right:

  1. A worker must not be running here. It takes the worker's own lock (one per output folder)
     and keeps it until it is done, so no render starts on half-updated code.
  2. Tracked files must have no local changes. It never discards a change.
  3. `git fetch <remote> <branch or tag>`. This is the only network call it makes, apart from
     pip in step 5.
  4. Only a fast-forward: `git merge --ff-only`. It never rebases, never resets, never forces.
     If this checkout has commits the remote does not have, it stops and says what to do.
  5. If a requirements*.txt in VidGen's folder changed, `pip install -r` it into the Python
     this command runs in. Not otherwise.
  6. The worker's self-check in a new process, so the new code checks itself
     (`python tools/growth_os_worker.py --check`: imports, ffmpeg, the safety refusals; it asks
     Growth OS nothing and makes nothing).
  7. If step 5 or 6 fails, it prints the exact command that goes back to the commit that ran
     before. It does not go back by itself.

The remote and the branch are, in this order: --remote / --ref, the variables
GROWTH_OS_WORKER_UPDATE_REMOTE / GROWTH_OS_WORKER_UPDATE_REF, the upstream of the branch that is
checked out, and last `origin` and that branch's own name.

Exit codes: 0 updated, or nothing to do; 1 refused (local changes, not a fast-forward, not on a
branch, not a git checkout); 2 git is missing or the remote could not be reached; 3 a worker is
running here; 4 updated, but the self-check failed (the way back is printed).

Nothing here renders, posts, or talks to Growth OS.
"""
from __future__ import annotations

import argparse
import fnmatch
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from growth_os import checkout  # noqa: E402

REMOTE_VAR = "GROWTH_OS_WORKER_UPDATE_REMOTE"
REF_VAR = "GROWTH_OS_WORKER_UPDATE_REF"
NOTE = ("_growth_os", "worker_update.json")
REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")
REMOTE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
OK, REFUSED, UNREACHABLE, BUSY, CHECK_FAILED = 0, 1, 2, 3, 4
FETCH_TIMEOUT = 300.0
LOOK_TIMEOUT = 30.0
CHECK_TIMEOUT = 300.0
LOCK_PAUSE = 5.0          # seconds between two looks at the lock while waiting for a worker to stop


class GitMissing(Exception):
    pass


def say(*parts) -> None:
    print("[update]", *parts, flush=True)


def safe(text) -> str:
    """git's own words, without a password or token that a remote address may carry."""
    return re.sub(r"(://)[^/@\s]+@", r"\1***@", str(text))


def _git(top: Path, *args: str, timeout: float = 60.0) -> subprocess.CompletedProcess:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}          # never sit waiting for a password
    try:
        return subprocess.run(["git", "-C", str(top), *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, env=env)
    except FileNotFoundError as e:
        raise GitMissing() from e
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", f"git {args[0]} did not answer in {timeout:g} seconds")


def _last_line(done: subprocess.CompletedProcess) -> str:
    lines = [ln.strip() for ln in (done.stderr or done.stdout or "").splitlines() if ln.strip()]
    return safe(lines[-1]) if lines else f"git ended with code {done.returncode}"


def _sha(top: Path, name: str) -> str | None:
    done = _git(top, "rev-parse", "--verify", "--quiet", f"{name}^{{commit}}")
    out = done.stdout.strip()
    return out if done.returncode == 0 and checkout.SHA_RE.match(out) else None


def _is_ancestor(top: Path, older: str, newer: str) -> bool:
    return _git(top, "merge-base", "--is-ancestor", older, newer).returncode == 0


def _count(top: Path, span: str) -> int | None:
    done = _git(top, "rev-list", "--count", span)
    return int(done.stdout.strip()) if done.returncode == 0 and done.stdout.strip().isdigit() else None


def target(top: Path, ref: str | None = None, remote: str | None = None) -> dict:
    """Which remote and which branch or tag this checkout follows: {"remote", "ref", "branch",
    "problem"}. "branch" is what is checked out (None on a detached HEAD)."""
    done = _git(top, "symbolic-ref", "--quiet", "--short", "HEAD")
    branch = done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else None

    def config(key: str) -> str:
        got = _git(top, "config", "--get", key)
        return got.stdout.strip() if got.returncode == 0 else ""

    remote = (remote or os.environ.get(REMOTE_VAR, "")).strip()
    ref = (ref or os.environ.get(REF_VAR, "")).strip()
    if branch:
        if not remote:
            remote = config(f"branch.{branch}.remote")
        if not ref:
            merge = config(f"branch.{branch}.merge")
            ref = merge[len("refs/heads/"):] if merge.startswith("refs/heads/") else branch
    if not remote or remote == ".":
        remote = "origin"
    out = {"remote": remote, "ref": ref, "branch": branch, "problem": None}
    if not ref:
        out["problem"] = (f"no branch is checked out here, so there is nothing to follow. Name one: --ref <branch or tag> "
                          f"(or {REF_VAR}), or check a branch out first: git -C \"{top}\" checkout <branch>")
    elif not REF_RE.match(ref) or ".." in ref:
        out["problem"] = f"{ref!r} is not a branch or tag name"
    elif not REMOTE_RE.match(remote):
        out["problem"] = f"{remote!r} is not the name of a remote (use a name such as origin, not an address)"
    elif _git(top, "remote", "get-url", remote).returncode != 0:
        out["problem"] = (f"this checkout has no remote named {remote}. See them with: git -C \"{top}\" remote -v "
                          f"(name one with --remote or {REMOTE_VAR})")
    return out


def look(root: Path = ROOT, ref: str | None = None, remote: str | None = None) -> dict:
    """Is this checkout behind what it follows? One `git ls-remote`: nothing is fetched and
    nothing changes. {"state": "current" | "behind" | "ahead" | "differs" | "unknown", "local",
    "theirs", "remote", "ref", "reason"}. Never raises."""
    out = {"state": "unknown", "local": None, "theirs": None, "remote": None, "ref": None, "reason": None}
    try:
        info = checkout.describe(root, changes=False)
        if info["top"] is None:
            out["reason"] = "not a git checkout"
            return out
        top = info["top"]
        aim = target(top, ref, remote)
        out.update(remote=aim["remote"], ref=aim["ref"], local=_sha(top, "HEAD"))
        if aim["problem"]:
            out["reason"] = aim["problem"]
            return out
        done = _git(top, "ls-remote", aim["remote"], f"refs/heads/{aim['ref']}", f"refs/tags/{aim['ref']}",
                    f"refs/tags/{aim['ref']}^{{}}", timeout=LOOK_TIMEOUT)
        if done.returncode != 0:
            out["reason"] = f"could not ask {aim['remote']}: {_last_line(done)}"
            return out
        found = {}
        for line in done.stdout.splitlines():
            sha, _, name = line.partition("\t")
            if checkout.SHA_RE.match(sha.strip()):
                found[name.strip()] = sha.strip()
        theirs = (found.get(f"refs/heads/{aim['ref']}") or found.get(f"refs/tags/{aim['ref']}^{{}}")
                  or found.get(f"refs/tags/{aim['ref']}"))
        if not theirs:
            out["reason"] = f"{aim['remote']} has no branch or tag named {aim['ref']}"
            return out
        out["theirs"] = theirs
        if out["local"] is None:
            out["reason"] = "this checkout has no commit yet"
        elif theirs == out["local"]:
            out["state"] = "current"
        elif _sha(top, theirs) is None:
            out["state"] = "behind"                           # commits this checkout does not have yet
        elif _is_ancestor(top, theirs, out["local"]):
            out["state"] = "ahead"
        elif _is_ancestor(top, out["local"], theirs):
            out["state"] = "behind"
        else:
            out["state"] = "differs"
    except GitMissing:
        out["reason"] = "the git command is not installed"
    except Exception as e:
        out["reason"] = f"{e.__class__.__name__}: {safe(e)}"
    return out


# ---------------------------------------------------------------- the worker's lock ----

_WORKER: list = []


def worker_module():
    """tools/growth_os_worker.py, for its lock and its job list (the same ones the worker uses)."""
    if not _WORKER:
        spec = importlib.util.spec_from_file_location("growth_os_worker", ROOT / "tools" / "growth_os_worker.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _WORKER.append(mod)
    return _WORKER[0]


def _busy_text(worker) -> str:
    running = [job_id for job_id, entry in worker.ledger().items()
               if isinstance(entry, dict) and entry.get("status") == "running"]
    if running:
        return f"a worker is making a video here right now (job {running[0]})"
    return "a worker is running here (waiting for its next job)"


def take_lock(worker, wait: float | None):
    """The worker's lock, or False when a worker holds it. `wait`: None does not wait, 0 waits
    as long as it takes, another number is the most minutes to wait."""
    held = worker.hold_lock()
    if held is not False or wait is None:
        return held
    say(f"{_busy_text(worker)}; waiting for it to stop" + (f" (at most {wait:g} minutes)" if wait else " (Ctrl-C gives up)"))
    deadline = time.monotonic() + wait * 60 if wait else None
    while held is False and (deadline is None or time.monotonic() < deadline):
        time.sleep(LOCK_PAUSE)
        held = worker.hold_lock()
    return held


# ------------------------------------------------------------- the steps that change ----

def pip_install(requirements: Path) -> bool:
    """`pip install -r` into the Python this command runs in."""
    try:
        return subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(requirements)]).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def self_check(root: Path, capabilities=None) -> bool:
    """The worker's own check, in a new process so it is the new code that runs."""
    try:
        done = subprocess.run([sys.executable, str(Path(root) / "tools" / "growth_os_worker.py"), "--check",
                               *(["--capabilities", ",".join(capabilities)] if capabilities else [])],
                              timeout=CHECK_TIMEOUT)
        return done.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _note(**facts) -> None:
    """Keep what the last update did beside the worker's job list (the output folder is not in git)."""
    try:
        import common
        path = common.runs_dir().joinpath(*NOTE)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**facts, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, indent=1),
                        encoding="utf-8")
    except Exception:
        pass


def way_back(top: Path, root: Path, previous: str, branch: str | None, requirements: list[str]) -> list[str]:
    """The exact commands that put the previous commit back, as lines to print."""
    lines = ["To go back to the code that ran before, run:",
             f'    git -C "{top}" checkout --detach {previous}']
    for rel in requirements:
        lines.append(f'    "{sys.executable}" -m pip install -r "{root / rel}"')
    lines.append("This checks the previous commit out as it was. Nothing is thrown away: "
                 + (f"the branch {branch} stays where the update put it, and `git -C \"{top}\" checkout {branch}` "
                    f"returns to the new code." if branch else "the new commit stays in the checkout."))
    lines.append("While the previous commit is checked out this way, an update needs --ref <branch> to know what to follow.")
    return lines


def update(root: Path = ROOT, ref: str | None = None, remote: str | None = None, dry_run: bool = False,
           wait: float | None = None, have_lock: bool = False, always_check: bool = False, no_install: bool = False,
           install=None, check=None, worker=None, capabilities=None) -> dict:
    """Do the update (or say what it would do). {"code": the exit code, "updated": bool,
    "previous", "current": commits}. `have_lock`: the caller is the worker itself and already
    holds the lock. `install` and `check` replace pip and the self-check (the tests do)."""
    root = Path(root).resolve()
    out = {"code": OK, "updated": False, "previous": None, "current": None}

    def stop(code: int, *lines: str) -> dict:
        for line in lines:
            say(line)
        out["code"] = code
        return out

    info = checkout.describe(root, changes=False)
    if info["top"] is None:
        return stop(REFUSED, "refused: this folder is not a git checkout, so there is nothing to update from.",
                    "Install VidGen with `git clone` (docs/worker-update.md) and run this from that copy.")
    top = info["top"]
    lock = None
    try:
        _git(top, "--version")
        where = "its own repository" if info["layout"] == "standalone" else f"the folder {info['folder']}/ of the checkout at {top}"
        say(f"VidGen at {root} ({where})")
        aim = target(top, ref, remote)
        if aim["problem"]:
            return stop(REFUSED, f"refused: {aim['problem']}")
        follows = f"{aim['remote']}/{aim['ref']}"
        previous = _sha(top, "HEAD")
        out["previous"] = out["current"] = previous
        if previous is None:
            return stop(REFUSED, "refused: this checkout has no commit yet")

        # 1. no worker may be running here
        worker = worker or worker_module()
        if not have_lock:
            if dry_run:
                import common
                if common.runs_dir().joinpath(*worker.LOCK).is_file():
                    probe = worker.hold_lock()
                    if probe is False:
                        say(f"note: {_busy_text(worker)}. A real update would refuse until it has stopped (or wait, with --wait).")
                    worker.release_lock(probe)
            else:
                lock = take_lock(worker, wait)
                if lock is False:
                    lock = None
                    return stop(BUSY, f"refused: {_busy_text(worker)}. Updating the code under it could break that video.",
                                "Stop the worker (Ctrl-C in its window) and run this again, or run this with --wait: "
                                "it then starts as soon as the worker has stopped.",
                                "A worker started with GROWTH_OS_WORKER_AUTO_UPDATE=apply updates itself between jobs.")

        # 2. no local changes
        status = _git(top, "status", "--porcelain", "--untracked-files=no")
        if status.returncode != 0:
            return stop(REFUSED, f"refused: git could not read this checkout: {_last_line(status)}")
        changed = [ln for ln in status.stdout.splitlines() if ln.strip()]
        if changed:
            return stop(REFUSED, f"refused: {len(changed)} tracked file(s) have local changes, and an update never discards a change:",
                        *[f"    {ln}" for ln in changed[:10]], *(["    ..."] if len(changed) > 10 else []),
                        "What to do: put them aside, update, and bring them back:",
                        f'    git -C "{top}" stash',
                        f'    "{sys.executable}" "{Path(__file__).resolve()}"',
                        f'    git -C "{top}" stash pop',
                        "or commit them on a branch of your own first. Nothing was changed.")

        # 3. what the remote has
        if dry_run:
            seen = look(root, aim["ref"], aim["remote"])
            if seen["theirs"] is None:
                return stop(UNREACHABLE, f"could not see {follows}: {seen['reason']}. Nothing was changed.")
            theirs = seen["theirs"]
            if _sha(top, theirs) is None:
                return stop(OK, f"{follows} is at {theirs[:7]}, which this checkout ({previous[:7]}) does not have yet.",
                            "dry run: a real update would fetch it and move to it if this checkout has no commits of its own,",
                            "         install requirements only if a requirements*.txt changed, and run the self-check.",
                            "         Nothing was changed.")
        else:
            fetched = _git(top, "fetch", aim["remote"], aim["ref"], timeout=FETCH_TIMEOUT)
            if fetched.returncode != 0:
                return stop(UNREACHABLE, f"could not fetch {aim['ref']} from {aim['remote']}: {_last_line(fetched)}",
                            "Nothing was changed. Check the network and that this computer may read the repository "
                            "(for a private one: `gh auth login`, or the system's git credential manager).")
            theirs = _sha(top, "FETCH_HEAD")
            if theirs is None:
                return stop(UNREACHABLE, f"the fetch of {follows} gave no commit. Nothing was changed.")

        # 4. only a fast-forward
        if theirs == previous or _is_ancestor(top, theirs, previous):
            ahead = _count(top, f"{theirs}..{previous}") or 0
            say(f"already up to date: this checkout is at {previous[:7]}"
                + (f", {ahead} commit(s) ahead of {follows}" if ahead else f", the same as {follows}"))
            if always_check and not dry_run:
                checker = check or (lambda folder: self_check(folder, capabilities))
                if not checker(root):
                    return stop(CHECK_FAILED, "the self-check FAILED on the code that is already here (see above).")
                say("self-check: passed")
            return out
        if not _is_ancestor(top, previous, theirs):
            mine, new = _count(top, f"{theirs}..{previous}"), _count(top, f"{previous}..{theirs}")
            shallow = _git(top, "rev-parse", "--is-shallow-repository").stdout.strip() == "true"
            return stop(REFUSED, f"refused: this is not a fast-forward. This checkout has {mine if mine is not None else 'some'} "
                        f"commit(s) that {follows} does not have, and {follows} has {new if new is not None else 'some'} "
                        "that are not here. An update never rebases, resets or drops a commit.",
                        f'See the commits that are only here:   git -C "{top}" log --oneline {theirs[:12]}..HEAD',
                        "What to do: keep them under a name, then bring the two together by hand like any merge:",
                        f'    git -C "{top}" branch kept-{previous[:7]}',
                        f'    git -C "{top}" merge {theirs[:12]}',
                        "and run this again (it then only runs the self-check: add --check). Nothing was changed.",
                        *([f'This checkout has a shortened history (a shallow clone), which can make a normal update look '
                           f'like this. Complete it first: git -C "{top}" fetch --unshallow {aim["remote"]}'] if shallow else []))
        diff = _git(top, "diff", "--name-only", previous, theirs)
        files = [f for f in diff.stdout.splitlines() if f.strip()] if diff.returncode == 0 else []
        prefix = info["folder"] + "/" if info["folder"] else ""
        inside = [f[len(prefix):] for f in files if f.startswith(prefix)]
        requirements = sorted(f for f in inside if "/" not in f and fnmatch.fnmatch(f, "requirements*.txt"))
        commits = _count(top, f"{previous}..{theirs}")
        say(f"{follows} has {commits if commits is not None else 'new'} new commit(s): {previous[:7]} -> {theirs[:7]}, "
            f"{len(files)} file(s) change" + (f", {len(inside)} of them inside {info['folder']}/" if prefix else ""))
        if prefix and not inside:
            say(f"nothing inside {info['folder']}/ changes: VidGen's own code stays as it is")
        if dry_run:
            say("dry run: would fast-forward to " + theirs[:7])
            say("dry run: would install " + ", ".join(requirements) + " with pip" if requirements and not no_install
                else "dry run: no requirements file changes, so nothing would be installed" if not requirements
                else "dry run: " + ", ".join(requirements) + " changed, but --no-install was given")
            say("dry run: would then run the self-check (python tools/growth_os_worker.py --check). Nothing was changed.")
            return out
        merged = _git(top, "merge", "--ff-only", theirs)
        if merged.returncode != 0:
            return stop(REFUSED, f"refused by git: {_last_line(merged)}",
                        "Nothing was changed. If git names a file that is in the way, move that file aside and run this again.")
        out.update(updated=True, current=theirs)
        say(f"now at {theirs[:7]} (was {previous[:7]})")

        # 5. requirements, only when they changed
        failed = None
        if requirements and no_install:
            say(f"{', '.join(requirements)} changed and --no-install was given: install it yourself before starting the worker")
        elif requirements:
            installer = install or pip_install
            for rel in requirements:
                if not (root / rel).is_file():
                    continue                                  # the update removed the file
                say(f"{rel} changed: installing it into {sys.executable}")
                if not installer(root / rel):
                    failed = f"pip could not install {rel}"
                    break
        else:
            say("no requirements file changed: nothing to install")

        # 6. the new code checks itself
        if failed is None:
            checker = check or (lambda folder: self_check(folder, capabilities))
            if not checker(root):
                failed = "the self-check failed (its own lines above say which part)"
        _note(previous=previous, current=theirs, remote=aim["remote"], ref=aim["ref"], branch=aim["branch"],
              requirements=requirements, ok=failed is None, problem=failed)
        if failed is not None:
            return stop(CHECK_FAILED, f"The new code is in place, but {failed}.",
                        *way_back(top, root, previous, aim["branch"], requirements if not no_install else []))
        say(f"updated and checked: {previous[:7]} -> {theirs[:7]}" + ("" if have_lock else ". Start the worker again."))
        return out
    except GitMissing:
        return stop(UNREACHABLE, "the git command is not installed (or not on PATH); install git and run this again")
    except KeyboardInterrupt:
        return stop(130, "stopped by hand")
    finally:
        if lock:
            worker.release_lock(lock)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Update the VidGen code on this rendering computer: fetch, fast-forward only, "
                                             "install changed requirements, self-check. Never discards a change.")
    ap.add_argument("--dry-run", action="store_true", help="say what would happen and change nothing (asks the remote with ls-remote)")
    ap.add_argument("--ref", help=f"the branch or tag to follow (default: {REF_VAR}, else the checked-out branch's upstream)")
    ap.add_argument("--remote", help=f"the remote's name (default: {REMOTE_VAR}, else the branch's own remote, else origin)")
    ap.add_argument("--wait", nargs="?", type=float, const=0.0, default=None, metavar="MINUTES",
                    help="if a worker is running here, wait for it to stop instead of refusing (no number: as long as it takes)")
    ap.add_argument("--check", action="store_true", help="run the self-check even when there is nothing new")
    ap.add_argument("--no-install", action="store_true", help="never run pip, even if a requirements file changed")
    ap.add_argument("--capabilities", help="what this computer's worker takes (ugc, story or both, as for the worker); "
                                           "the self-check then only checks that")
    a = ap.parse_args(argv)
    if a.wait is not None and a.wait < 0:
        ap.error("--wait: a number of minutes, or nothing")
    worker = worker_module()
    worker.load_env()
    import common
    common.use_env_output_dir()
    capabilities = [c.strip() for c in (a.capabilities or "").split(",") if c.strip()] or None
    if capabilities and any(c not in worker.CAPABILITIES for c in capabilities):
        ap.error(f"--capabilities: any of {', '.join(worker.CAPABILITIES)}")
    return update(ref=a.ref, remote=a.remote, dry_run=a.dry_run, wait=a.wait, always_check=a.check,
                  no_install=a.no_install, worker=worker, capabilities=capabilities)["code"]


if __name__ == "__main__":
    sys.exit(main())
