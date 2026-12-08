"""Picks tracks from the VidGen music library by category, mood and use, and prints the music
block to paste into a video.

    python tools/music_library/pick.py --list-categories
    python tools/music_library/pick.py --category educational --talking
    python tools/music_library/pick.py --mood chill --mood dreamy -n 3
    python tools/music_library/pick.py --search "monkeys" --json

ONLY COMMERCIALLY CLEARED TRACKS ARE CHOSEN BY DEFAULT. Almost the whole library is approved for
Alex's own small accounts but is not cleared for commercial or published use; the default
excludes it, so an automatic pick can never be an uncleared song. A track is cleared when its
`licensing.auto_select_for_published_content` is true in catalog.json (today the two CC BY
Kevin MacLeod tracks, which need the credit printed with the pick). To include the rest you must
pass `--allow-uncleared`. Agents must not pass it unless Alex asked for it in that session.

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

CLEARED = "auto_select_for_published_content"


def cleared(t: dict) -> bool:
    return bool(t["licensing"].get(CLEARED))


def main() -> None:
    ap = argparse.ArgumentParser(description="Pick a track from the VidGen music library (cleared tracks only by default)")
    ap.add_argument("--category", action="append", default=[], help="category key or name (repeatable)")
    ap.add_argument("--mood", action="append", default=[], help="mood tag (repeatable; any match)")
    ap.add_argument("--talking", action="store_true", help="only tracks that work under a spoken line")
    ap.add_argument("--bucket", choices=["Evergreen", "Trending", "Emerging"])
    ap.add_argument("--search", default="", help="words in the title, artist or recommended formats")
    ap.add_argument("-n", type=int, default=5, help="how many (default 5)")
    ap.add_argument("--all", action="store_true", help="include tracks not downloaded yet")
    ap.add_argument("--allow-uncleared", action="store_true",
                    help="ALSO consider tracks that are not cleared for commercial/published use. "
                         "Agents: use only when Alex explicitly asked for it in this session.")
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument("--list-categories", action="store_true")
    a = ap.parse_args()

    cat = json.loads((HERE / "catalog.json").read_text(encoding="utf-8"))
    tracks = [t for t in cat["tracks"] if t["rank"] > 0]
    pool = tracks if a.allow_uncleared else [t for t in tracks if cleared(t)]
    n_cleared = sum(1 for t in tracks if cleared(t))

    if a.list_categories:
        rows: dict[str, set] = {}
        counts: dict[str, list] = {}
        for t in tracks:
            key = f"{t['category_key']:12} {t['category']}"
            rows.setdefault(key, set()).update(t["mood"])
            counts.setdefault(key, [0, 0])
            counts[key][0] += 1
            counts[key][1] += cleared(t)
        for k in sorted(rows):
            print(f"{k}  [{counts[k][1]} cleared of {counts[k][0]}]  (moods: {', '.join(sorted(rows[k]))})")
        print(f"\nCleared for published use: {n_cleared} of {len(tracks)} tracks. The rest need --allow-uncleared.")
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

    # Cleared tracks first, then (under talking) instrumental first, then research rank.
    hits = sorted(filter(ok, pool), key=lambda t: (not cleared(t),
                  {"yes": 0, "partly": 1, "no": 2}[t["under_dialogue"]] if a.talking else 0, t["rank"]))[:a.n]

    def info(t: dict) -> dict:
        lic = t["licensing"]
        return {"id": t["id"], "title": t["title"], "artist": t["artist"], "category": t["category"],
                "mood": t["mood"], "under_dialogue": t["under_dialogue"],
                "recommended_segment": t["recommended_segment"], "ugc_music": t["ugc_music"],
                "run_json_music": t["run_json_music"],
                "cleared_for_published_content": cleared(t), "commercial_use": lic["commercial_use"],
                "attribution_required": lic["attribution_required"], "attribution": lic["attribution"],
                "platform_restrictions": lic["platform_restrictions"], "licensing": lic}

    if a.json:
        print(json.dumps({"cleared_only": not a.allow_uncleared, "cleared_tracks_in_library": n_cleared,
                          "matches": [info(t) for t in hits]}, indent=1, ensure_ascii=False))
        sys.exit(0 if hits else 2)
    if not hits:
        msg = "no track matches"
        if not a.allow_uncleared:
            msg += (f". Only the {n_cleared} commercially cleared tracks are considered by default; the other "
                    f"{len(tracks) - n_cleared} are held back. Do not add --allow-uncleared unless Alex asked for it "
                    f"in this session. Otherwise relax the filters, or make the video without music.")
        print(msg + " (If the library is not downloaded: python tools/music_library/sync.py)")
        sys.exit(2)
    for t in hits:
        seg, lic = t["recommended_segment"], t["licensing"]
        print(f"{t['id']}  {t['title']} - {t['artist']}  [{t['category_key']}; {', '.join(t['mood'])}; "
              f"under talking: {t['under_dialogue']}]")
        print(f"  file: {seg['file']} ({seg['seconds']:.0f} s, {seg['start_confidence']}); fits {seg['recommended_length']}")
        print(f"  UGC music:      {json.dumps(t['ugc_music'])}")
        print(f"  run.json music: {json.dumps(t['run_json_music'])}")
        if cleared(t):
            print(f"  LICENSE: cleared for published use. Put this credit in the caption: {lic['attribution']}")
        else:
            print(f"  WARNING: NOT cleared for commercial/published use ({lic['commercial_use']}). {lic['platform_restrictions']}")


if __name__ == "__main__":
    main()
