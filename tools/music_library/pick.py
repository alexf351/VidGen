"""Picks tracks from the VidGen music library by category, mood and use, and prints the music
block to paste into a video.

    python tools/music_library/pick.py --list-categories
    python tools/music_library/pick.py --category educational --talking
    python tools/music_library/pick.py --mood chill --mood dreamy -n 3
    python tools/music_library/pick.py --search "monkeys" --json

Every track in the library can be picked. Alex approved the whole library for his videos and
accepted the platform risk (a copyrighted song rendered into a video can be muted, blocked in some
countries, or, on YouTube, have its ad revenue claimed). The licensing line under each pick is
information only. Picks that are a CC BY Kevin MacLeod track come with the credit line for the
caption. TikTok-native sounds (licensing.tiktok_native_only) are usually better added in the
TikTok app itself, but they are still valid picks. `--cleared-only` is an optional filter for the
two CC BY tracks.

--talking keeps only tracks that sit under a spoken line (instrumental or a light vocal hook).
Output per track: the file (already the recommended TikTok section, so start is 0), and the
"music" block for a UGC video (ugc.py: track, level) and for a story video's run.json
(music.py: track, level, loud, voices, speed, start). Tracks whose file is not in
assets/music/ yet are skipped unless --all (run sync.py first).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MUSIC_DIR = HERE.parents[1] / "assets" / "music"


def license_note(t: dict) -> str:
    lic = t["licensing"]
    cls = lic.get("commercial_use", "unknown")
    if lic.get("attribution_required") and lic.get("attribution"):
        return f"LICENSE (info): CC BY. Put this credit in the caption: {lic['attribution']}"
    if cls == "tiktok_native_only":
        return ("LICENSE (info): TikTok-native sound. Fine to render; usually best added in the TikTok app "
                "itself when posting there.")
    if cls == "unknown":
        return "LICENSE (info): licensing not verified."
    return "LICENSE (info): commercial recording, not cleared for commercial use; Alex accepted the platform risk."


# ---------------------------------------------------------- for ugc.py -----
# The UGC editor and ugc.make() read the library through these, so there is one picker.

def catalog() -> list[dict]:
    """Every ranked track in catalog.json (the owner-supplied track, rank 0, is left out)."""
    cat = json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))
    return [t for t in cat["tracks"] if t["rank"] > 0]


def licence(t: dict) -> dict:
    """The catalog's licensing as a short label: {"class", "label", "credit", "note"}.
    class "cleared" (commercial use allowed with the credit line), "platform" (a TikTok-native
    sound) or "unverified" (not cleared, or not checked). Information, as license_note()."""
    lic = t.get("licensing") or {}
    use = lic.get("commercial_use", "unknown")
    if use == "cleared_with_attribution":
        return {"class": "cleared", "label": "Cleared for commercial use, with credit",
                "credit": lic.get("attribution") or "", "note": license_note(t)}
    if use == "tiktok_native_only":
        return {"class": "platform", "label": "TikTok-native sound", "credit": "", "note": license_note(t)}
    return {"class": "unverified", "label": "Not cleared for commercial use" if use == "not_cleared" else "Licensing not verified",
            "credit": "", "note": license_note(t)}


def downloaded(t: dict) -> bool:
    return (MUSIC_DIR / t["recommended_segment"]["file"]).is_file()


def search(category=(), mood=(), talking=False, bucket=None, text="", cleared_only=False, all_files=False) -> list[dict]:
    """The tracks main() would list for these filters, best first."""
    def ok(t: dict) -> bool:
        if category and not any(c.lower() in (t["category_key"], t["category"].lower()) for c in category):
            return False
        if mood and not set(m.lower() for m in mood) & set(t["mood"]):
            return False
        if talking and t["under_dialogue"] == "no":
            return False
        if bucket and t["bucket"] != bucket:
            return False
        if cleared_only and t["licensing"].get("commercial_use") != "cleared_with_attribution":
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
    ap.add_argument("-n", type=int, default=5, help="how many (default 5)")
    ap.add_argument("--all", action="store_true", help="include tracks not downloaded yet")
    ap.add_argument("--cleared-only", action="store_true", help="optional: only the CC BY (commercially cleared) tracks")
    ap.add_argument("--allow-uncleared", action="store_true", help=argparse.SUPPRESS)  # old flag, now a no-op
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument("--list-categories", action="store_true")
    a = ap.parse_args()

    cat = json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))
    tracks = [t for t in cat["tracks"] if t["rank"] > 0]
    pool = [t for t in tracks if t["licensing"].get("commercial_use") == "cleared_with_attribution"] \
        if a.cleared_only else tracks

    if a.list_categories:
        rows: dict[str, set] = {}
        counts: dict[str, int] = {}
        for t in tracks:
            key = f"{t['category_key']:12} {t['category']}"
            rows.setdefault(key, set()).update(t["mood"])
            counts[key] = counts.get(key, 0) + 1
        for k in sorted(rows):
            print(f"{k}  [{counts[k]} tracks]  (moods: {', '.join(sorted(rows[k]))})")
        print(f"\n{len(tracks)} tracks, all available to pick.")
        return

    def ok(t: dict) -> bool:
        if a.category and not any(c.lower() in (t["category_key"], t["category"].lower()) for c in a.category):
            return False
        if a.mood and not set(m.lower() for m in a.mood) & set(t["mood"]):
            return False
        if a.talking and t["under_dialogue"] == "no":
            return False
        if a.bucket and t["bucket"] != a.bucket:
            return False
        text = f"{t['title']} {t['artist']} {t['recommended_formats']}".lower()
        if a.search and not all(w in text for w in a.search.lower().split()):
            return False
        return a.all or (MUSIC_DIR / t["recommended_segment"]["file"]).is_file()

    # Under talking, instrumental first; otherwise research rank (the library's score order).
    hits = sorted(filter(ok, pool), key=lambda t: (
        {"yes": 0, "partly": 1, "no": 2}[t["under_dialogue"]] if a.talking else 0, t["rank"]))[:a.n]

    def info(t: dict) -> dict:
        lic = t["licensing"]
        return {"id": t["id"], "title": t["title"], "artist": t["artist"], "category": t["category"],
                "mood": t["mood"], "under_dialogue": t["under_dialogue"],
                "recommended_segment": t["recommended_segment"], "ugc_music": t["ugc_music"],
                "run_json_music": t["run_json_music"], "license_note": license_note(t),
                "commercial_use": lic.get("commercial_use"), "attribution_required": lic.get("attribution_required"),
                "attribution": lic.get("attribution"), "tiktok_native_only": lic.get("tiktok_native_only"),
                "platform_restrictions": lic.get("platform_restrictions"), "licensing": lic}

    if a.json:
        print(json.dumps({"cleared_only": a.cleared_only, "matches": [info(t) for t in hits]}, indent=1, ensure_ascii=False))
        return
    if not hits:
        print("no track matches the filters (relax them; if the library is not downloaded: python tools/music_library/sync.py)")
        return
    for t in hits:
        seg = t["recommended_segment"]
        print(f"{t['id']}  {t['title']} - {t['artist']}  [{t['category_key']}; {', '.join(t['mood'])}; "
              f"under talking: {t['under_dialogue']}]")
        print(f"  file: {seg['file']} ({seg['seconds']:.0f} s, {seg['start_confidence']}); fits {seg['recommended_length']}")
        print(f"  UGC music:      {json.dumps(t['ugc_music'])}")
        print(f"  run.json music: {json.dumps(t['run_json_music'])}")
        print(f"  {license_note(t)}")


if __name__ == "__main__":
    main()
