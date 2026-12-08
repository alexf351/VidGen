"""Downloads the VidGen music library into assets/music/, where the Music picker lists it.

    python tools/music_library/sync.py              # get every missing track (about 540 MB)
    python tools/music_library/sync.py --clips      # only the files a video should use (about 165 MB)
    python tools/music_library/sync.py --check      # say what it would do; change nothing
    python tools/music_library/sync.py --verify     # check every local file against its sha256

The audio is not in this repo: the songs are not ours to redistribute, and VidGen is public.
It lives as release assets on the private repo named in catalog.json ("release"), and this
script fetches them with your GitHub access:

    GITHUB_TOKEN or GH_TOKEN with read access to that repo (Contents: read), or
    the GitHub CLI signed in (`gh auth login`), whose token is used without being printed.

What it does, and what it never does:
- downloads only files that are missing; each one is checked against the sha256 in
  catalog.json before it is moved into place (a bad download is thrown away);
- a file already there with the same name is never overwritten: a different one is reported;
- adds titles to assets/music/index.json for files that have none, so the picker shows
  "12 Sunset in Girona · viral clip"; titles you changed, and your default, are kept;
- never deletes a track, and never touches a file that is not in the catalog.

Standard library only, so it runs before `pip install`. Works on Windows, macOS and Linux.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CATALOG = Path(__file__).resolve().parent / "catalog.json"
MUSIC_DIR = ROOT / "assets" / "music"
INDEX = MUSIC_DIR / "index.json"
API = "https://api.github.com"


def load_catalog() -> dict:
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def files_of(catalog: dict, clips_only: bool) -> list[dict]:
    """Every file in the catalog, or (clips_only) the one file each track recommends."""
    out = []
    for t in catalog["tracks"]:
        pick = t["recommended_segment"]["file"]
        for f in t["files"]:
            if not clips_only or f["name"] == pick:
                out.append(f)
    return out


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def token() -> str:
    for name in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(name, "").strip():
            return os.environ[name].strip()
    gh = shutil.which("gh")
    if gh:
        try:
            p = subprocess.run([gh, "auth", "token"], capture_output=True, text=True, timeout=30)
            if p.returncode == 0 and p.stdout.strip():
                return p.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    sys.exit("No GitHub access: set GITHUB_TOKEN (read access to the private audio repo) or run `gh auth login`.")


def _get(url: str, tok: str, accept: str = "application/vnd.github+json"):
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "vidgen-music-sync",
                                               "X-GitHub-Api-Version": "2022-11-28"})
    # Unredirected: the token goes to api.github.com only, never to the storage host the
    # asset download redirects to.
    req.add_unredirected_header("Authorization", f"Bearer {tok}")
    return urllib.request.urlopen(req, timeout=120)


def release_assets(repo: str, tag: str, tok: str) -> dict[str, int]:
    try:
        with _get(f"{API}/repos/{repo}/releases/tags/{tag}", tok) as r:
            rel = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            sys.exit(f"Cannot read release {tag} of {repo} (HTTP {e.code}). The token needs read access "
                     f"to that private repo: a fine-grained token with Contents: read on {repo}, or "
                     f"`gh auth login` as an account that can see it.")
        raise
    assets = {a["name"]: a["id"] for a in rel.get("assets", [])}
    page = 2
    while len(rel.get("assets", [])) == 100:                 # more than 100 assets: page through
        with _get(f"{API}/repos/{repo}/releases/{rel['id']}/assets?per_page=100&page={page}", tok) as r:
            more = json.load(r)
        if not more:
            break
        assets.update({a["name"]: a["id"] for a in more})
        page += 1
        if len(more) < 100:
            break
    return assets


def download(repo: str, asset_id: int, f: dict, tok: str) -> None:
    dest = MUSIC_DIR / f["name"]
    fd, tmp = tempfile.mkstemp(prefix=".sync-", suffix=".part", dir=MUSIC_DIR)
    os.close(fd)
    tmp = Path(tmp)
    try:
        for attempt in range(3):
            try:
                with _get(f"{API}/repos/{repo}/releases/assets/{asset_id}", tok, "application/octet-stream") as r, \
                        open(tmp, "wb") as out:
                    shutil.copyfileobj(r, out, 1 << 20)
                break
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if attempt == 2:
                    raise
                time.sleep(2 * (attempt + 1))
        got = sha256(tmp)
        if got != f["sha256"]:
            raise RuntimeError(f"{f['name']}: checksum mismatch after download ({got[:12]} != {f['sha256'][:12]})")
        if dest.exists():                                       # appeared meanwhile: never overwrite
            raise RuntimeError(f"{f['name']}: a file with this name appeared while downloading; left it alone")
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


def merge_index(files: list[dict], write: bool) -> int:
    """Adds {"title", "seconds"} for catalog files present in assets/music/ that the index does
    not know. Existing entries and every other key are kept as they are."""
    try:
        data = json.loads(INDEX.read_text(encoding="utf-8")) if INDEX.exists() else {}
    except ValueError:
        sys.exit(f"{INDEX} is not valid JSON; fix or move it, then run again (nothing was changed).")
    data = data if isinstance(data, dict) else {}
    known = data.get("tracks") if isinstance(data.get("tracks"), dict) else {}
    added = 0
    for f in files:
        if f["name"] not in known and (MUSIC_DIR / f["name"]).is_file():
            known[f["name"]] = {"title": f["title_in_picker"], "seconds": f["seconds"]}
            added += 1
    if added and write:
        data["tracks"] = known
        if INDEX.exists():
            shutil.copy2(INDEX, MUSIC_DIR / f".index.backup-{time.strftime('%Y%m%d-%H%M%S')}.json")
        tmp = INDEX.with_name(".index.json.part")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, INDEX)
    return added


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="report what would change; change nothing")
    ap.add_argument("--verify", action="store_true", help="hash every catalog file that is present")
    ap.add_argument("--clips", action="store_true", help="only each track's recommended file (the TikTok section)")
    a = ap.parse_args()

    cat = load_catalog()
    repo, tag = cat["release"]["repo"], cat["release"]["tag"]
    want = files_of(cat, a.clips)
    if not a.check:
        MUSIC_DIR.mkdir(parents=True, exist_ok=True)

    present = [f for f in want if (MUSIC_DIR / f["name"]).is_file()]
    missing = [f for f in want if not (MUSIC_DIR / f["name"]).is_file()]
    differs = [f for f in present if (MUSIC_DIR / f["name"]).stat().st_size != f["bytes"]]
    if a.verify or a.check:
        differs = [f for f in present if sha256(MUSIC_DIR / f["name"]) != f["sha256"]]
    others = sorted(p.name for p in MUSIC_DIR.iterdir() if p.is_file() and not p.name.startswith(".")
                    and p.name != "index.json" and p.name not in {f["name"] for t in cat["tracks"] for f in t["files"]}) \
        if MUSIC_DIR.is_dir() else []

    mb = lambda fs: sum(f["bytes"] for f in fs) / 1e6
    print(f"catalog: {cat['track_count']} tracks, {len(want)} files{' (recommended file per track)' if a.clips else ''}, "
          f"{mb(want):.0f} MB  ->  {MUSIC_DIR}")
    print(f"present: {len(present)} ({'sha256 checked' if a.verify or a.check else 'size checked'}), "
          f"missing: {len(missing)} ({mb(missing):.0f} MB), different from catalog: {len(differs)}, "
          f"other files kept as they are: {len(others)}")
    for f in differs:
        print(f"  differs (left alone): {f['name']}")

    if a.verify:
        sys.exit(1 if differs or missing else 0)
    if a.check:
        try:
            known = json.loads(INDEX.read_text(encoding="utf-8")).get("tracks") or {}
        except (OSError, ValueError, AttributeError):
            known = {}
        print(f"index.json: would add titles for {sum(1 for f in want if f['name'] not in known)} files; "
              f"existing entries untouched")
        print("check only: nothing was downloaded or written")
        return

    if missing:
        tok = token()
        assets = release_assets(repo, tag, tok)
        absent = [f["name"] for f in missing if f["name"] not in assets]
        if absent:
            print(f"  not in release {tag}: {', '.join(absent)}")
        failed = 0
        for n, f in enumerate([f for f in missing if f["name"] in assets], 1):
            try:
                download(repo, assets[f["name"]], f, tok)
                print(f"  [{n}/{len(missing)}] {f['name']}")
            except Exception as e:                               # report, keep going, never half-write
                failed += 1
                print(f"  FAILED {f['name']}: {e}")
        if failed or absent:
            print(f"{failed + len(absent)} file(s) not downloaded; run again to retry.")
    added = merge_index(want, write=True)
    have = sum(1 for f in want if (MUSIC_DIR / f["name"]).is_file())
    print(f"done: {have}/{len(want)} catalog files in assets/music/, {added} titles added to index.json")
    sys.exit(0 if have == len(want) else 1)


if __name__ == "__main__":
    main()
