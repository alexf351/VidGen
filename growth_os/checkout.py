"""Which code is this? The git checkout VidGen runs from, read without changing anything.

VidGen runs from one of two places:

    its own repository     the checkout's top folder is VidGen's folder          layout "standalone"
    inside another one     VidGen is a subfolder (Growth OS keeps it in vidgen/)  layout "subfolder"

describe() works in both: it looks for the nearest .git above VidGen's folder. The commit is
read from the .git files themselves, so it is known even where the git command is not
installed; `git rev-parse` is the fallback. Whether there are local changes is asked of git and
is None when git cannot say. Standard library only; nothing here writes, fetches or sends.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # VidGen's folder
SHA_RE = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")
GIT_TIMEOUT = 10.0


def find_git(start: Path | None = None) -> dict | None:
    """The checkout that holds `start`: {"top": its top folder, "git_dir": where its HEAD is,
    "common_dir": where its branches are} or None when no folder above has a .git."""
    here = Path(start or ROOT).resolve()
    for folder in (here, *here.parents):
        marker = folder / ".git"
        if marker.is_dir():
            return {"top": folder, "git_dir": marker, "common_dir": _common_dir(marker)}
        if marker.is_file():                         # a worktree or a submodule: "gitdir: <path>"
            try:
                line = marker.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                return None
            if not line.startswith("gitdir:"):
                return None
            git_dir = Path(line[len("gitdir:"):].strip())
            git_dir = git_dir if git_dir.is_absolute() else (folder / git_dir)
            if not git_dir.is_dir():
                return None
            return {"top": folder, "git_dir": git_dir, "common_dir": _common_dir(git_dir)}
    return None


def _common_dir(git_dir: Path) -> Path:
    """A worktree keeps its HEAD in its own folder and the branches in the main one."""
    try:
        line = (git_dir / "commondir").read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return git_dir
    other = Path(line)
    return other if other.is_absolute() else (git_dir / other)


def _ref_from_files(found: dict, ref: str) -> str | None:
    for base in (found["git_dir"], found["common_dir"]):
        try:
            sha = (base / ref).read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            continue
        if SHA_RE.match(sha):
            return sha
    try:
        packed = (found["common_dir"] / "packed-refs").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for line in packed.splitlines():
        sha, _, name = line.partition(" ")
        if name.strip() == ref and SHA_RE.match(sha):
            return sha
    return None


def head_from_files(found: dict) -> tuple[str | None, str | None]:
    """(commit, branch) read from the .git files alone. The branch is None on a detached HEAD;
    the commit is None when the files do not say (an unborn branch, a storage this cannot read)."""
    try:
        head = (found["git_dir"] / "HEAD").read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return None, None
    if head.startswith("ref:"):
        ref = head[4:].strip()
        branch = ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else None
        return _ref_from_files(found, ref), branch
    return (head if SHA_RE.match(head) else None), None


def git(top: Path, *args: str, timeout: float = GIT_TIMEOUT) -> subprocess.CompletedProcess | None:
    """One git command in the checkout, or None when git is not installed or did not answer."""
    try:
        return subprocess.run(["git", "-C", str(top), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None


def local_changes(found: dict, inside: Path | None = None) -> bool | None:
    """Do tracked files differ from the commit? Only inside `inside` when given. Files git does
    not track (the media a Growth OS checkout is given by hand) do not count. None: git cannot say."""
    args = ["status", "--porcelain", "--untracked-files=no"]
    if inside is not None:
        args += ["--", str(inside)]
    done = git(found["top"], *args)
    if done is None or done.returncode != 0:
        return None
    return bool(done.stdout.strip())


def describe(root: Path | None = None, changes: bool = True) -> dict:
    """What runs here. Every value is None when it is not known; nothing raises.

    {"commit": the full id, "short": its first 7 characters, "branch": the branch or None,
     "dirty": True when tracked files inside VidGen's folder were changed, "layout": "standalone",
     "subfolder" or "no-git", "folder": VidGen's folder inside the checkout ("" when it is the
     checkout itself), "top": the checkout's top folder}"""
    root = Path(root or ROOT).resolve()
    out = {"commit": None, "short": None, "branch": None, "dirty": None, "layout": "no-git", "folder": "", "top": None}
    try:
        found = find_git(root)
        if found is None:
            return out
        top = found["top"]
        out["top"] = top
        out["folder"] = "" if top == root else root.relative_to(top).as_posix()
        out["layout"] = "standalone" if top == root else "subfolder"
        commit, branch = head_from_files(found)
        if commit is None:                          # the files did not say: ask git
            done = git(top, "rev-parse", "HEAD")
            if done is not None and done.returncode == 0 and SHA_RE.match(done.stdout.strip()):
                commit = done.stdout.strip()
        out.update(commit=commit, short=commit[:7] if commit else None, branch=branch)
        if changes:
            out["dirty"] = local_changes(found, root if top != root else None)
    except Exception:                               # never a reason to stop a render
        pass
    return out


def label(info: dict) -> str:
    """Short text for a log line or a status message: "VidGen 8da47fb" or "VidGen 8da47fb+changes"."""
    if not info.get("short"):
        return "VidGen (commit unknown)"
    return f"VidGen {info['short']}" + ("+changes" if info.get("dirty") else "")
