"""Give a VidGen folder the media that git does not carry to it (docs/worker-update.md).

Where VidGen is a folder of another repository (Growth OS keeps it in vidgen/), the footage,
screenshots and mascot art are left out of git on purpose: that repository holds no media. A
rendering computer still needs them. This copies them in from a VidGen checkout that has them,
or from any folder laid out the same way, and never puts anything in git.

    python tools/media_sync.py --check                       # what this folder has and lacks; reads only
    python tools/media_sync.py --from ../VidGen              # a dry run: what would be copied
    python tools/media_sync.py --from ../VidGen --apply      # copy
    python tools/media_sync.py --from ../VidGen --apply --link     # link to the files instead of copying them
    python tools/media_sync.py --from ../VidGen --apply --own      # also your own folders (assets/demos, library, ...)
    python tools/media_sync.py --gitignore                   # the .gitignore lines for the repository that holds vidgen/
    python tools/media_sync.py --write-manifest              # after media was added or removed in VidGen's repository

Rules it keeps:
  - A dry run unless --apply. It never deletes a file, here or in the source.
  - A file that is already here is left alone. One that differs is replaced only with --update,
    and never when the one here is newer.
  - It refuses to copy into a git checkout that would let the files be committed (not ignored
    there): add the lines `--gitignore` prints first.
  - It never touches assets/music/ (the music comes from tools/music_library/sync.py and from
    nowhere else), the output folder, .env or config.local.yaml.

Which files: tools/media_manifest.json lists every media file VidGen's own repository tracks
(path and size, no content). "Media" means what Growth OS's scripts/vidgen-pull.sh removes; the
patterns below repeat that script's and must be kept in step with it.

Exit codes: 0 done, or nothing is missing; 1 something is missing or was refused; 2 the source
cannot be used.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tools" / "media_manifest.json"
SCHEMA = "vidgen.media-manifest/v1"

# What scripts/vidgen-pull.sh (Growth OS) removes from every commit. Keep in step with it.
MEDIA_EXT = ("mp4", "mov", "m4v", "webm", "mkv", "avi", "gif", "mp3", "wav", "m4a", "aac", "ogg", "flac", "png", "jpg",
             "jpeg", "webp", "heic", "bmp", "tif", "tiff", "ico", "psd")
OTHER_EXT = ("zip", "tar", "tgz", "gz", "7z", "rar", "pdf", "xlsx", "xls", "blend", "bin", "pyc")
STRIP = (re.compile(r"(?i)\.(mp4|mov|m4v|webm|mkv|avi|gif|mp3|wav|m4a|aac|ogg|flac|png|jpe?g|webp|heic|bmp|tiff?|ico|psd)$"),
         re.compile(r"(?i)\.(zip|tar|tgz|gz|7z|rar|pdf|xlsx|xls|blend|bin|pyc)$"),
         re.compile(r"(^|/)(node_modules|__pycache__|\.venv|runs|cache|characters_cache)/"),
         re.compile(r"^(assets/music|assets/demos|assets/handheld|library)/"))
# Folders VidGen itself keeps out of git. OWN is a person's own media, copied only with --own.
# The rest is never copied by this tool.
OWN = ("assets/demos", "assets/screens/mine", "assets/handheld", "library")
NEVER = ("assets/music", "runs", "cache", "characters_cache", "node_modules", "__pycache__", ".venv", ".git")
# The manifest's files by what uses them, first match wins.
GROUPS = (
    ("assets/iro-4.0/demo-library/clips/", "app-clips", "Iro 4.0 app clips", "UGC videos (lib/<id>.mp4): every template uses them"),
    ("assets/iro-4.0/demo-library/thumbs/", "clip-thumbs", "app clip thumbnails", "the editor's clip picker and the asset catalog"),
    ("assets/screens/", "legacy-screens", "Iro 3.x screen recordings and stills", "UGC pieces that name app/<file>, and story videos' app screens"),
    ("assets/iro.png", "story-art", "mascot and app icon", "story videos"),
    ("assets/app_icon.png", "story-art", "mascot and app icon", "story videos"),
    ("assets/mascot-4.0/", "penguin-art", "mascot poses, logos, raw screenshots", "penguin videos and the asset catalog"),
    ("assets/logos/", "penguin-art", "mascot poses, logos, raw screenshots", "penguin videos and the asset catalog"),
    ("assets/iro-4.0/raw/", "penguin-art", "mascot poses, logos, raw screenshots", "penguin videos and the asset catalog"),
    ("assets/iro-4.0/app-store/", "catalog-only", "App Store pictures, the 3.20 archive, tool pictures", "the asset catalog; no render reads them"),
    ("", "catalog-only", "App Store pictures, the 3.20 archive, tool pictures", "the asset catalog; no render reads them"),
)


def say(*parts) -> None:
    print("[media]", *parts, flush=True)


def is_media(path: str) -> bool:
    """Would scripts/vidgen-pull.sh remove this path (forward slashes, relative to VidGen's folder)?"""
    return any(rule.search(path) for rule in STRIP)


def group_of(path: str) -> tuple[str, str, str]:
    for prefix, key, title, used_by in GROUPS:
        if path.startswith(prefix):
            return key, title, used_by
    return GROUPS[-1][1:]


def _under(path: str, folders) -> bool:
    return any(path == f or path.startswith(f + "/") for f in folders)


def _git(folder: Path, *args: str, data: bytes | None = None) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, input=data, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None


def tracked(folder: Path) -> set[str] | None:
    """The paths git tracks under this folder, relative to it, or None when it is not in a checkout."""
    done = _git(folder, "ls-files", "-z")
    if done is None or done.returncode != 0:
        return None
    return {p for p in done.stdout.decode("utf-8", "replace").split("\0") if p}


def on_disk(folder: Path, own: bool = False) -> list[str]:
    """Every media file under the folder, by the patterns, leaving out what is never copied (and
    a person's own folders unless `own`)."""
    out = []
    for here, dirs, files in os.walk(folder):
        rel_dir = Path(here).relative_to(folder).as_posix()
        rel_dir = "" if rel_dir == "." else rel_dir
        dirs[:] = sorted(d for d in dirs if not _under(f"{rel_dir}/{d}".lstrip("/"), NEVER)
                         and d not in NEVER and (own or not _under(f"{rel_dir}/{d}".lstrip("/"), OWN)))
        for name in sorted(files):
            rel = f"{rel_dir}/{name}".lstrip("/")
            if not name.startswith(".") and not name.endswith(".pyc") and (is_media(rel) or _under(rel, OWN)):
                out.append(rel)
    return out


def source_files(source: Path) -> list[str]:
    """The media a source offers: what its git tracks when it is a checkout that tracks media
    (VidGen's own repository), else what is on its disk."""
    known = tracked(source)
    if known:
        media = sorted(p for p in known if is_media(p) and not _under(p, NEVER + OWN) and (source / p).is_file())
        if media:
            return media
    return [p for p in on_disk(source) if not _under(p, OWN)]


def manifest() -> list[dict]:
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
        files = data.get("files") if isinstance(data, dict) else None
        return [f for f in files or [] if isinstance(f, dict) and isinstance(f.get("path"), str)]
    except (OSError, ValueError):
        return []


def build_manifest(folder: Path = ROOT) -> dict:
    files = [{"path": p, "bytes": (folder / p).stat().st_size} for p in source_files(folder)]
    return {"schema": SCHEMA,
            "about": "Every media file VidGen's repository tracks that Growth OS's scripts/vidgen-pull.sh leaves out. "
                     "Written by tools/media_sync.py --write-manifest; read by --check and by the worker's --check.",
            "count": len(files), "bytes": sum(f["bytes"] for f in files), "files": files}


def manifest_text(data: dict) -> str:
    """The manifest as it is kept: one file to a line, so a change reads well in a diff."""
    head = {k: v for k, v in data.items() if k != "files"}
    lines = ",\n".join(json.dumps(f, ensure_ascii=False) for f in data["files"])
    return json.dumps(head, indent=1, ensure_ascii=False)[:-2] + ',\n "files": [\n' + lines + "\n ]\n}\n"


def status(folder: Path = ROOT) -> dict:
    """What of the manifest is in this folder: {"listed", "present", "missing": [paths], "wrong_size":
    [paths], "groups": {key: {"title", "used_by", "listed", "missing"}}}."""
    out = {"listed": 0, "present": 0, "missing": [], "wrong_size": [], "groups": {}}
    for f in manifest():
        key, title, used_by = group_of(f["path"])
        g = out["groups"].setdefault(key, {"title": title, "used_by": used_by, "listed": 0, "missing": 0})
        g["listed"] += 1
        out["listed"] += 1
        p = folder / f["path"]
        if not p.is_file():
            g["missing"] += 1
            out["missing"].append(f["path"])
        else:
            out["present"] += 1
            try:
                if isinstance(f.get("bytes"), int) and p.stat().st_size != f["bytes"]:
                    out["wrong_size"].append(f["path"])
            except OSError:
                pass
    return out


def not_ignored(folder: Path, paths: list[str]) -> list[str] | None:
    """Of these paths, the ones git here neither tracks nor ignores: a careless `git add` would
    commit them. None when the folder is not inside a checkout (nothing can be committed)."""
    known = tracked(folder)
    if known is None:
        return None
    fresh = [p for p in paths if p not in known]
    if not fresh:
        return []
    done = _git(folder, "check-ignore", "-z", "--stdin", data="\0".join(fresh).encode("utf-8"))
    if done is None or done.returncode not in (0, 1):
        return fresh
    ignored = {p for p in done.stdout.decode("utf-8", "replace").split("\0") if p}
    return [p for p in fresh if p not in ignored]


def gitignore_lines(prefix: str = "vidgen") -> list[str]:
    """The lines for the .gitignore at the top of the repository that holds VidGen in `prefix`."""
    base = "/" + prefix.strip("/") + "/" if prefix.strip("/") else "/"
    lines = ["# VidGen media. A rendering computer gets it from tools/media_sync.py; it is never committed here.",
             "# (the same kinds of file scripts/vidgen-pull.sh removes; both spellings, as git matches case exactly)"]
    for ext in MEDIA_EXT + tuple(e for e in OTHER_EXT if e != "pyc"):
        lines.append(f"{base}**/*.{ext}")
        lines.append(f"{base}**/*.{ext.upper()}")
    lines.append("# VidGen's own folders that never belong in git (its own .gitignore names them too)")
    for folder in ("assets/music", "assets/demos", "assets/handheld", "assets/screens/mine", "library", "runs", "cache",
                   "characters_cache", ".venv"):
        lines.append(f"{base}{folder}/")
    lines += [f"{base}.env", f"{base}config.local.yaml"]
    return lines


def plan(source: Path, dest: Path = ROOT, own: bool = False, update: bool = False) -> list[dict]:
    """One entry per file: {"path", "do": "copy" | "replace" | "same" | "newer-here" | "differs" |
    "not-in-source", "bytes"}. Nothing is touched."""
    offered = set(source_files(source))
    if own:
        offered |= {p for p in on_disk(source, own=True) if _under(p, OWN)}
    wanted = sorted(offered | {f["path"] for f in manifest()})
    out = []
    for rel in wanted:
        src, dst = source / rel, dest / rel
        if not src.is_file():
            if not dst.is_file():
                out.append({"path": rel, "do": "not-in-source", "bytes": 0})
            continue
        size = src.stat().st_size
        if not (dst.is_file() or dst.is_symlink()):
            do = "copy"
        elif dst.is_file() and dst.stat().st_size == size:
            do = "same"
        elif dst.is_file() and dst.stat().st_mtime > src.stat().st_mtime:
            do = "newer-here"
        else:
            do = "replace" if update else "differs"
        out.append({"path": rel, "do": do, "bytes": size})
    return out


def _place(src: Path, dst: Path, link: bool) -> str:
    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.with_name("." + dst.name + ".part")
    if part.exists() or part.is_symlink():
        part.unlink()
    how = "copied"
    if link:
        try:
            os.symlink(src.resolve(), part)
            how = "linked"
        except OSError:                       # Windows without the right to make links: copy
            link = False
    if not link:
        shutil.copy2(src, part)
    os.replace(part, dst)                     # the old file, if any, is swapped in one step
    return how


def report(folder: Path = ROOT, show: int = 15) -> int:
    st = status(folder)
    if not st["listed"]:
        say(f"{MANIFEST.name} is missing or empty: cannot say what belongs here")
        return 1
    say(f"{st['present']} of {st['listed']} listed media files are in {folder}")
    for g in st["groups"].values():
        have = g["listed"] - g["missing"]
        say(f"  {'ok     ' if not g['missing'] else 'MISSING'} {have:3} of {g['listed']:3}  {g['title']}  (used by: {g['used_by']})")
    for p in st["missing"][:show]:
        say(f"  missing: {p}")
    if len(st["missing"]) > show:
        say(f"  ... and {len(st['missing']) - show} more (--all lists every one)")
    for p in st["wrong_size"][:show]:
        say(f"  another size than listed (changed, or cut short): {p}")
    music = folder / "assets" / "music"
    tracks = sum(1 for p in music.glob("**/*.mp3")) if music.is_dir() else 0
    say(f"not handled here: the music ({tracks} mp3 in assets/music; get it with tools/music_library/sync.py), reaction "
        f"clips (fetched from VolumeReel on first use into the output folder), your own folders ({', '.join(OWN)}: --own)")
    return 1 if st["missing"] else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Copy VidGen's media into this folder from a checkout that has it. "
                                             "A dry run unless --apply; never deletes; never commits.")
    ap.add_argument("--from", dest="source", type=Path, metavar="FOLDER", help="a VidGen checkout with its media, or a folder laid out the same way")
    ap.add_argument("--apply", action="store_true", help="copy (without it: only say what would be copied)")
    ap.add_argument("--link", action="store_true", help="make links to the source's files instead of copies (the source must then stay)")
    ap.add_argument("--update", action="store_true", help="replace a file that differs from the source's, unless the one here is newer")
    ap.add_argument("--own", action="store_true", help=f"also your own folders: {', '.join(OWN)}")
    ap.add_argument("--check", action="store_true", help="list what this folder has and lacks; reads only")
    ap.add_argument("--all", action="store_true", help="with --check or a dry run: list every file, not the first few")
    ap.add_argument("--gitignore", nargs="?", const="vidgen", metavar="PREFIX",
                    help="print the .gitignore lines for the repository that holds VidGen in PREFIX (default vidgen)")
    ap.add_argument("--write-manifest", action="store_true", help="rewrite tools/media_manifest.json from this folder's media")
    ap.add_argument("--even-if-not-ignored", action="store_true", help="copy although git here would let the files be committed")
    a = ap.parse_args(argv)
    show = 10 ** 6 if a.all else 15
    if a.gitignore is not None:
        print("\n".join(gitignore_lines(a.gitignore)))
        return 0
    if a.write_manifest:
        data = build_manifest(ROOT)
        if not data["count"]:
            say("no media found in this folder: the manifest was left as it is")
            return 1
        MANIFEST.write_text(manifest_text(data), encoding="utf-8")
        say(f"wrote {MANIFEST.name}: {data['count']} files, {data['bytes'] / 1e6:.1f} MB")
        return 0
    if a.source is None:
        if not a.check:
            ap.error("give --from <folder>, or --check, --gitignore, --write-manifest")
        return report(ROOT, show)
    source = a.source.expanduser().resolve()
    if not source.is_dir():
        print(f"error: {a.source} is not a folder", file=sys.stderr)
        return 2
    if source == ROOT.resolve():
        print("error: --from is this folder itself", file=sys.stderr)
        return 2
    steps = plan(source, ROOT, own=a.own, update=a.update)
    todo = [s for s in steps if s["do"] in ("copy", "replace")]
    if not any(s["do"] != "not-in-source" for s in steps):
        print(f"error: nothing in {a.source} is where VidGen keeps its media (for example "
              f"assets/iro-4.0/demo-library/clips/). Give the top folder of a VidGen checkout.", file=sys.stderr)
        return 2
    counts = {k: sum(1 for s in steps if s["do"] == k) for k in ("copy", "replace", "same", "newer-here", "differs", "not-in-source")}
    say(f"from {source}: {counts['copy']} to {'link' if a.link else 'copy'} ({sum(s['bytes'] for s in todo) / 1e6:.1f} MB), "
        f"{counts['same']} already here" + (f", {counts['replace']} to replace" if counts["replace"] else ""))
    for s in [s for s in steps if s["do"] == "newer-here"][:show]:
        say(f"  kept, newer here: {s['path']}")
    for s in [s for s in steps if s["do"] == "differs"][:show]:
        say(f"  differs from the source and was left alone (--update replaces it): {s['path']}")
    if not a.apply:
        for s in todo[:show]:
            say(f"  would {'link' if a.link else 'copy'}: {s['path']}")
        if len(todo) > show:
            say(f"  ... and {len(todo) - show} more (--all lists every one)")
        say("dry run: nothing was copied. Add --apply to do it.")
        return 0
    loose = not_ignored(ROOT, [s["path"] for s in todo])
    if loose and not a.even_if_not_ignored:
        say(f"refused: git in this checkout neither tracks nor ignores {len(loose)} of these files (for example {loose[0]}), "
            "so a careless `git add` would commit media.")
        say("Add the lines that `python tools/media_sync.py --gitignore` prints to the .gitignore at the top of the "
            "repository first, then run this again. Nothing was copied.")
        return 1
    done = {"copied": 0, "linked": 0}
    failed = []
    for s in todo:
        try:
            done[_place(source / s["path"], ROOT / s["path"], a.link)] += 1
        except OSError as e:
            failed.append(f"{s['path']}: {e.__class__.__name__}")
    say(f"{done['copied']} copied, {done['linked']} linked" + (f", {len(failed)} FAILED" if failed else ""))
    for line in failed[:show]:
        say(f"  failed: {line}")
    return 1 if (report(ROOT, show) or failed) else 0


if __name__ == "__main__":
    sys.exit(main())
