"""tools/media_sync.py: giving a VidGen folder the media git does not carry to it (the Growth OS
layout), without ever letting it into git. Tiny stand-in files in the test's own folders; the
real footage is neither read nor copied."""
from __future__ import annotations

import json
import os
import re
import time

import pytest

from conftest import HAVE_GIT, ROOT, commit_files, git, load_tool

CLIP = "assets/iro-4.0/demo-library/clips/combo.mp4"
THUMB = "assets/iro-4.0/demo-library/thumbs/combo.jpg"
ICON = "assets/app_icon.png"
LISTED = (CLIP, THUMB, ICON)


def put(folder, rel: str, data: bytes = b"x", age: float = 0.0):
    path = folder / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if age:
        then = time.time() - age
        os.utime(path, (then, then))
    return path


@pytest.fixture
def sync(monkeypatch, tmp_path):
    """The tool pointed at a throwaway VidGen folder (`here`) whose manifest lists three files,
    and a source checkout (`there`) that has them, beside things that must never be copied."""
    mod = load_tool("media_sync")
    here, there = tmp_path / "growth-os" / "vidgen", tmp_path / "VidGen"
    (here / "tools").mkdir(parents=True)
    monkeypatch.setattr(mod, "ROOT", here)
    monkeypatch.setattr(mod, "MANIFEST", here / "tools" / "media_manifest.json")
    put(there, CLIP, b"clip-bytes")
    put(there, THUMB, b"thumb")
    put(there, ICON, b"icon-bytes!")
    put(there, "ugc.py", b"code is git's business")
    put(there, "assets/fonts/Inter.otf", b"fonts are in git")
    put(there, "assets/music/track.mp3", b"private audio")
    put(there, "runs/_ugc/v1/final.mp4", b"a finished video")
    put(there, "cache/x/y.png", b"cache")
    put(there, ".env", b"SECRET=1")
    put(there, "config.local.yaml", b"keys: {}")
    put(there, "assets/demos/mine.mp4", b"my own demo")
    mod.MANIFEST.write_text(mod.manifest_text({"schema": mod.SCHEMA, "count": 3, "bytes": 0, "files": [
        {"path": CLIP, "bytes": 10}, {"path": THUMB, "bytes": 5}, {"path": ICON, "bytes": 11}]}), encoding="utf-8")
    mod.here, mod.there = here, there
    return mod


def files_in(folder) -> list[str]:
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() or p.is_symlink())


def test_media_is_what_the_pull_script_removes(sync):
    for path in (CLIP, THUMB, ICON, "assets/mascot-4.0/silver-wave.PNG", "x/y.MOV", "assets/music/readme.txt",
                 "runs/jobs.json", "skills/a/node_modules/b.js", "library/me.json", "notes.pdf", "a/b.zip"):
        assert sync.is_media(path), path
    for path in ("ugc.py", "assets/fonts/Inter-SemiBold.otf", "assets/iro-4.0/demo-library/catalog.json",
                 "tools/music_library/catalog.json", "ui/logo.svg", "assets/ugc-templates/mei-wall-of-text.json",
                 "docs/worker-update.md", "requirements.txt", "running/notes.txt"):
        assert not sync.is_media(path), path


def test_the_patterns_are_the_pull_scripts_own(sync):
    """Runs where both files are in one checkout: the Growth OS layout."""
    script = ROOT.parent / "scripts" / "vidgen-pull.sh"
    if not script.is_file():
        pytest.skip("scripts/vidgen-pull.sh is not beside this folder (VidGen's own repository)")
    theirs = re.findall(r"--path-regex '([^']+)'", script.read_text(encoding="utf-8"))
    assert theirs == [rule.pattern for rule in sync.STRIP]


def test_the_manifest_lists_exactly_the_media_git_tracks():
    """In VidGen's own repository: a clip added or removed without --write-manifest fails here."""
    real = load_tool("media_sync")
    known = real.tracked(ROOT)
    media = sorted(p for p in known or () if real.is_media(p) and (ROOT / p).is_file())
    if not media:
        pytest.skip("this checkout tracks no media (the Growth OS layout, or not a checkout)")
    listed = {f["path"]: f["bytes"] for f in real.manifest()}
    assert sorted(listed) == media, "run: python tools/media_sync.py --write-manifest"
    assert all(listed[p] == (ROOT / p).stat().st_size for p in media), "run: python tools/media_sync.py --write-manifest"


def test_a_dry_run_is_the_default_and_copies_nothing(sync, capsys):
    before = files_in(sync.here)
    assert sync.main(["--from", str(sync.there)]) == 0
    out = capsys.readouterr().out
    assert "3 to copy" in out and f"would copy: {CLIP}" in out and "nothing was copied" in out
    assert files_in(sync.here) == before


def test_apply_copies_the_media_and_only_the_media(sync, capsys):
    source_before = files_in(sync.there)
    assert sync.main(["--from", str(sync.there), "--apply"]) == 0
    out = capsys.readouterr().out
    assert "3 copied" in out and "3 of 3 listed media files" in out
    assert files_in(sync.here) == sorted([*LISTED, "tools/media_manifest.json"])
    assert (sync.here / CLIP).read_bytes() == b"clip-bytes"
    assert files_in(sync.there) == source_before             # the source is only read
    assert sync.main(["--from", str(sync.there), "--apply"]) == 0          # again: nothing left to do
    again = capsys.readouterr().out
    assert "0 to copy" in again and "3 already here" in again and "0 copied" in again


def test_own_folders_only_when_asked_and_music_never(sync):
    assert sync.main(["--from", str(sync.there), "--apply", "--own"]) == 0
    have = files_in(sync.here)
    assert "assets/demos/mine.mp4" in have
    assert not any(p.startswith(("assets/music", "runs/", "cache/")) or p in (".env", "config.local.yaml", "ugc.py")
                   for p in have)


def test_it_never_deletes_and_never_overwrites_a_newer_file(sync, capsys):
    extra = put(sync.here, "assets/iro-4.0/demo-library/clips/only-here.mp4", b"not in the source")
    newer = put(sync.here, CLIP, b"edited here, longer")                       # differs, and newer than the source's
    older = put(sync.here, THUMB, b"old thumbnail", age=3600)                  # differs, and older
    os.utime(sync.there / CLIP, (time.time() - 7200,) * 2)
    assert sync.main(["--from", str(sync.there), "--apply"]) == 0
    out = capsys.readouterr().out
    assert f"kept, newer here: {CLIP}" in out and f"left alone (--update replaces it): {THUMB}" in out
    assert newer.read_bytes() == b"edited here, longer" and older.read_bytes() == b"old thumbnail"
    assert extra.read_bytes() == b"not in the source" and (sync.here / ICON).read_bytes() == b"icon-bytes!"
    assert sync.main(["--from", str(sync.there), "--apply", "--update"]) == 0
    assert older.read_bytes() == b"thumb"                                      # replaced: the source's is newer
    assert newer.read_bytes() == b"edited here, longer" and extra.is_file()    # still never the newer one


def test_what_is_still_missing_is_listed(sync, capsys):
    (sync.there / ICON).unlink()
    assert sync.main(["--from", str(sync.there), "--apply"]) == 1
    out = capsys.readouterr().out
    assert "2 of 3 listed media files" in out and f"missing: {ICON}" in out and "MISSING" in out
    assert sync.main(["--check"]) == 1
    assert f"missing: {ICON}" in capsys.readouterr().out
    assert sync.status(sync.here)["groups"]["app-clips"] == {
        "title": "Iro 4.0 app clips", "used_by": "UGC videos (lib/<id>.mp4): every template uses them",
        "listed": 1, "missing": 0}


def test_a_file_cut_short_is_noticed(sync, capsys):
    put(sync.here, CLIP, b"clip")                             # 4 bytes where the manifest says 10
    put(sync.here, THUMB, b"thumb")
    put(sync.here, ICON, b"icon-bytes!")
    assert sync.main(["--check"]) == 0
    assert f"another size than listed (changed, or cut short): {CLIP}" in capsys.readouterr().out


@pytest.mark.skipif(os.name == "nt", reason="links need a right Windows does not give by default")
def test_links_instead_of_copies(sync):
    assert sync.main(["--from", str(sync.there), "--apply", "--link"]) == 0
    clip = sync.here / CLIP
    assert clip.is_symlink() and clip.read_bytes() == b"clip-bytes" and clip.resolve() == (sync.there / CLIP).resolve()


def test_a_source_without_media_is_refused(sync, tmp_path, capsys):
    empty = tmp_path / "empty"
    put(empty, "ugc.py", b"code")
    assert sync.main(["--from", str(empty)]) == 2
    assert sync.main(["--from", str(tmp_path / "nowhere")]) == 2
    assert sync.main(["--from", str(sync.here)]) == 2
    assert "nothing in" in capsys.readouterr().err


@pytest.mark.skipif(not HAVE_GIT, reason="needs git")
def test_it_refuses_to_copy_where_git_would_let_media_be_committed(sync, capsys):
    """The Growth OS layout: vidgen/ inside another repository. Without the ignore lines nothing
    is copied; with them the media is there and git cannot see it."""
    top = sync.here.parent
    git(top, "init", "-q", "-b", "main")
    commit_files(top, {"package.json": "{}\n", "vidgen/ugc.py": "VERSION = 1\n"}, "the dashboard and vidgen/")
    assert sync.main(["--from", str(sync.there), "--apply"]) == 1
    out = capsys.readouterr().out
    assert "refused" in out and "--gitignore" in out and "Nothing was copied" in out
    assert not (sync.here / CLIP).exists()

    (top / ".gitignore").write_text("\n".join(sync.gitignore_lines("vidgen")) + "\n", encoding="utf-8")
    assert sync.main(["--from", str(sync.there), "--apply", "--own"]) == 0
    assert (sync.here / CLIP).is_file() and (sync.here / "assets/demos/mine.mp4").is_file()
    git(top, "add", "-A")                                     # the careless add
    tracked = git(top, "ls-files").splitlines()
    assert sorted(tracked) == [".gitignore", "package.json", "vidgen/tools/media_manifest.json", "vidgen/ugc.py"]


def test_the_ignore_lines_cover_every_kind_the_pull_removes(sync):
    lines = sync.gitignore_lines("vidgen")
    for ext in ("mp4", "MP4", "mov", "png", "PNG", "jpg", "jpeg", "mp3", "wav", "zip", "pdf"):
        assert f"/vidgen/**/*.{ext}" in lines
    for folder in ("assets/music", "runs", "library"):
        assert f"/vidgen/{folder}/" in lines
    assert "/vidgen/.env" in lines and "/vidgen/config.local.yaml" in lines
    rules = [line for line in lines if not line.startswith("#")]
    assert not any(rule.endswith((".json", ".py", ".otf", ".svg", ".md", ".yaml.example")) for rule in rules)   # text stays in git
    assert sync.gitignore_lines("")[2] == "/**/*.mp4"


def test_writing_the_manifest_from_a_folder(sync, monkeypatch, capsys):
    monkeypatch.setattr(sync, "ROOT", sync.there)
    monkeypatch.setattr(sync, "MANIFEST", sync.there / "media_manifest.json")
    assert sync.main(["--write-manifest"]) == 0
    data = json.loads(sync.MANIFEST.read_text(encoding="utf-8"))
    assert [f["path"] for f in data["files"]] == sorted(LISTED) and data["count"] == 3 and data["bytes"] == 26
    assert data["files"][0] == {"path": ICON, "bytes": 11}    # no music, no runs, no cache, none of your own folders
