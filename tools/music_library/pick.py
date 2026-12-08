"""Picks tracks from the VidGen music library by category, mood and use, and prints the music
block to paste into a video.

    python tools/music_library/pick.py --list-categories
    python tools/music_library/pick.py --category educational --talking
    python tools/music_library/pick.py --mood chill --mood dreamy -n 3
    python tools/music_library/pick.py --search "sunset" --json

--talking keeps only tracks that sit under a spoken line (instrumental or a light vocal hook).
--cleared keeps only tracks whose catalog licensing allows commercial use (today: the two
CC BY 4.0 Kevin MacLeod tracks, which need the credit line in the caption).

The same functions serve ugc.py's music picker (catalog(), licence(), search()), so the editor,
this script and Claude-driven generation choose tracks the same way.
Output per track: the file (already the recommended TikTok section, so start is 0), and the
"music" block for a UGC video (ugc.py: track, level) and for a story video's run.json
(music.py: track, level, loud, voices, speed, start). Best ranked first. Tracks whose file is
not in assets/music/ yet are skipped unless --all (run sync.py first).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MUSIC_DIR = HERE.parents[1] / "assets" / "music"


def catalog() -> list[dict]:
    """Every ranked track in catalog.json (the owner-supplied track, rank 0, is left out)."""
    cat = json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))
    return [t for t in cat["tracks"] if t["rank"] > 0]


def licence(t: dict) -> dict:
    """What the catalog says a track may be used for: {"class", "label", "credit"}.

    class "cleared": the catalog records commercial use as allowed (keep the credit line);
          "platform": only through a platform's own licensed library (e.g. TikTok's);
          "unverified": not checked for business use, or unknown.
    Only "cleared" tracks are ever picked automatically."""
    lic = t.get("licensing") or {}
    use = str(lic.get("commercial_usage") or "")
    status = str(lic.get("status") or "")
    if use.lower().startswith("allowed"):
        parts = use.split("'")
        credit = parts[1] if len(parts) > 2 else ""
        return {"class": "cleared", "label": "Cleared for commercial use, with credit", "credit": credit}
    if status.lower().startswith("platform"):
        return {"class": "platform", "label": "Platform library only: not for paid or brand posts", "credit": ""}
    return {"class": "unverified", "label": "Not cleared for commercial use", "credit": ""}


def downloaded(t: dict) -> bool:
    return (MUSIC_DIR / t["recommended_segment"]["file"]).is_file()


def search(category=(), mood=(), talking=False, bucket=None, text="", cleared=False, all_files=False) -> list[dict]:
    """Tracks that match, best first (instrumental first under talking, then the library's rank)."""
    def ok(t: dict) -> bool:
        if category and not any(c.lower() in (t["category_key"], t["category"].lower()) for c in category):
            return False
        if mood and not set(m.lower() for m in mood) & set(t["mood"]):
            return False
        if talking and t["under_dialogue"] == "no":
            return False
        if bucket and t["bucket"] != bucket:
            return False
        if cleared and licence(t)["class"] != "cleared":
            return False
        words = f"{t['title']} {t['artist']} {t['recommended_formats']}".lower()
        if text and not all(w in words for w in text.lower().split()):
            return False
        return all_files or downloaded(t)
    return sorted(filter(ok, catalog()),
                  key=lambda t: ({"yes": 0, "partly": 1, "no": 2}[t["under_dialogue"]] if talking else 0, t["rank"]))


def main() -> None:
    ap = argparse.ArgumentParser(description="Pick a track from the VidGen music library")
    ap.add_argument("--category", action="append", default=[], help="category key or name (repeatable)")
    ap.add_argument("--mood", action="append", default=[], help="mood tag (repeatable; any match)")
    ap.add_argument("--talking", action="store_true", help="only tracks that work under a spoken line")
    ap.add_argument("--bucket", choices=["Evergreen", "Trending", "Emerging"])
    ap.add_argument("--search", default="", help="words in the title, artist or recommended formats")
    ap.add_argument("--cleared", action="store_true", help="only tracks cleared for commercial use")
    ap.add_argument("-n", type=int, default=5, help="how many (default 5)")
    ap.add_argument("--all", action="store_true", help="include tracks not downloaded yet")
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument("--list-categories", action="store_true")
    a = ap.parse_args()

    tracks = catalog()
    if a.list_categories:
        moods: dict[str, set] = {}
        for t in tracks:
            moods.setdefault(f"{t['category_key']:12} {t['category']}", set()).update(t["mood"])
        for k, v in sorted(moods.items()):
            print(f"{k}  (moods: {', '.join(sorted(v))})")
        return
    hits = search(a.category, a.mood, a.talking, a.bucket, a.search, a.cleared, a.all)[:a.n]
    if a.json:
        print(json.dumps([{k: t[k] for k in ("id", "title", "artist", "category", "mood", "under_dialogue",
                                              "recommended_segment", "ugc_music", "run_json_music", "licensing")}
                          | {"licence": licence(t)} for t in hits], indent=1, ensure_ascii=False))
        return
    if not hits:
        print("no track matches (run tools/music_library/sync.py if the library is not downloaded)")
    for t in hits:
        seg = t["recommended_segment"]
        print(f"{t['id']}  {t['title']} - {t['artist']}  [{t['category_key']}; {', '.join(t['mood'])}; "
              f"under talking: {t['under_dialogue']}]")
        print(f"  licence: {licence(t)['label']}" + (f" (credit: {licence(t)['credit']})" if licence(t)["credit"] else ""))
        print(f"  file: {seg['file']} ({seg['seconds']:.0f} s, {seg['start_confidence']}); fits {seg['recommended_length']}")
        print(f"  UGC music:      {json.dumps(t['ugc_music'])}")
        print(f"  run.json music: {json.dumps(t['run_json_music'])}")


if __name__ == "__main__":
    main()
