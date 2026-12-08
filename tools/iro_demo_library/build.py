"""Builds the Iro 4.0 demo library (assets/iro-4.0/demo-library/) from Content Engine footage.

The footage is filmed in the Iro app repo (alexf351/Kiro-App) by its Content Capture Lab in
9:16 mode:

    CAPTURE_FRAME=9x16 CAPTURE_TAKES=scripts/capture-lab/takes-vertical.js \\
      node scripts/capture-lab/record.js --all

which writes <out>/raw/<group>/<id>.mp4 at 1080x1920, 30 fps. This script takes the clips
listed in CLIPS below from that folder, re-encodes each one the same way (H.264, CRF 21, no
sound track, faststart), cuts a thumbnail, and writes catalog.json + README.md. A clip not
in CLIPS is ignored; a clip in CLIPS that was not filmed is reported and left out.

    python tools/iro_demo_library/build.py <capture out folder> [--commit <app commit>]

Nothing here is generated: every frame is the real app, filmed in a browser with every
backend call blocked (AI News and Image Lab answer from fixtures in the app repo).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / "assets" / "iro-4.0" / "demo-library"
APP_VERSION = "4.0"

# ---------------------------------------------------------------- accounts ----
OFFICIAL, ALEX, MAYA, MEI, ARI = "Official Iro", "Alex Learns", "Smarter with Maya", "Mei Learns AI", "AI with Ari"
ALL = [OFFICIAL, ALEX, MAYA, MEI, ARI]

LEARN, TOOLS, TRAIN, OPERATOR, MORE = "Learning & gameplay", "AI tool mastery", "Training Grounds", "Operator", "More features"
CATEGORY_ORDER = [LEARN, TOOLS, TRAIN, OPERATOR, MORE]

# id: (title, category, feature, suggested uses, accounts)
CLIPS: dict[str, tuple[str, str, str, list[str], list[str]]] = {
    # ── learning and gameplay
    "app-launch-light": ("App launch", LEARN, "Launch screen and Learn map", ["opening shot", "brand intro", "end card"], [OFFICIAL, ALEX]),
    "learn-map-light": ("Learn map", LEARN, "Learn map", ["learn AI like a game", "daily habit"], ALL),
    "learn-map-dark": ("Learn map (dark)", LEARN, "Learn map", ["learn AI like a game"], [OFFICIAL, ALEX, ARI]),
    "world-map-claude-light": ("Claude path world", LEARN, "Path worlds", ["the Iro universe", "AI tool paths"], [OFFICIAL, MEI, ARI]),
    "paths-browse-light": ("Browse the paths", LEARN, "Your Paths", ["what you can learn", "recommended for you"], ALL),
    "lesson-open-light": ("Start a lesson", LEARN, "Lesson start", ["start in 5 minutes", "lesson demo"], ALL),
    "lesson-brief-light": ("Lesson Brief", LEARN, "Lesson Brief", ["how lessons teach", "lesson demo"], [OFFICIAL, MEI, ALEX]),
    "lesson-brief-dark": ("Lesson Brief (dark)", LEARN, "Lesson Brief", ["how lessons teach"], [OFFICIAL, MEI]),
    "brief-figure-light": ("Interactive figure", LEARN, "Interactive Brief figure", ["how AI memory works", "visual explainer"], [MEI, ARI, OFFICIAL]),
    "correct-answer-light": ("Correct answer", LEARN, "Multiple choice", ["satisfying win", "lesson demo"], ALL),
    "sort-cards-light": ("Sort the cards", LEARN, "Swipe sort", ["fact-checking AI", "interactive exercise"], [MEI, ALEX, OFFICIAL]),
    "match-pairs-light": ("Match pairs", LEARN, "Match pairs", ["which AI for which job", "interactive exercise"], [MEI, ARI, OFFICIAL]),
    "combo-strike-light": ("Combo strike", LEARN, "Combo", ["satisfying gamification"], [OFFICIAL, ALEX]),
    "combo-three-light": ("Three in a row", LEARN, "Combo", ["satisfying gamification"], [OFFICIAL, ALEX]),
    "lesson-playthrough-light": ("Lesson playthrough", LEARN, "Full lesson", ["a lesson in 30 seconds", "lesson demo"], ALL),
    "lesson-full-run-light": ("Whole lesson to rewards", LEARN, "Full lesson and rewards", ["one full session", "gameplay montage"], [OFFICIAL, ALEX, MEI]),
    "lesson-complete-xp-light": ("Lesson complete: XP", LEARN, "Lesson complete", ["reward moment", "perfect lesson"], [OFFICIAL, ALEX]),
    "xp-count-up-diamond-dark": ("XP count-up (dark)", LEARN, "Lesson complete", ["reward moment"], [OFFICIAL, ALEX]),
    "streak-after-lesson-dark": ("Streak after a lesson", LEARN, "Streak", ["daily habit", "streak"], [ALEX, OFFICIAL, MEI]),
    "streak-ignition-light": ("Streak ignition", LEARN, "Streak", ["day one", "start a habit"], [OFFICIAL, ALEX, MEI]),
    "streak-ignition-dark": ("Streak ignition (dark)", LEARN, "Streak", ["day one"], [OFFICIAL, ALEX]),
    "streak-extension-light": ("Streak extended", LEARN, "Streak", ["daily habit"], [ALEX, MEI]),
    "streak-extension-dark": ("Streak extended (dark)", LEARN, "Streak", ["daily habit"], [ALEX, OFFICIAL]),
    "streak-milestone-30-light": ("30-day streak", LEARN, "Streak milestone", ["consistency", "milestone"], [ALEX, OFFICIAL, MEI]),
    "streak-milestone-100-dark": ("100-day streak", LEARN, "Streak milestone", ["consistency", "milestone"], [ALEX, OFFICIAL]),
    "streak-milestone-100-light": ("100-day streak (light)", LEARN, "Streak milestone", ["consistency", "milestone", "build a daily habit"], [ALEX, OFFICIAL, MEI]),
    "streak-goal-light": ("Streak goal", LEARN, "Streak goal", ["commit to a habit"], [ALEX, MEI]),
    "quests-after-lesson-light": ("Quest bar fills", LEARN, "Daily quests", ["daily habit", "reward moment"], [OFFICIAL, ALEX]),
    "quest-progress-light": ("Daily quests", LEARN, "Daily quests", ["daily habit"], [OFFICIAL, ALEX]),
    "chest-common-light": ("Quest chest", LEARN, "Chest", ["reward moment", "gameplay montage"], [OFFICIAL, ALEX]),
    "chest-epic-light": ("Epic chest", LEARN, "Chest", ["reward moment", "gameplay montage"], [OFFICIAL, ALEX]),
    "chest-rare-dark": ("Rare chest (dark)", LEARN, "Chest", ["reward moment"], [OFFICIAL]),
    "chest-legendary-dark": ("Legendary chest (dark)", LEARN, "Chest", ["reward moment", "gameplay montage"], [OFFICIAL, ALEX]),
    "unit-complete-light": ("Unit complete", LEARN, "Unit complete", ["progress", "milestone"], [OFFICIAL, ALEX, MEI]),
    "progress-finale-light": ("After the lesson", LEARN, "Rank and certificate progress", ["progress", "certificates"], [OFFICIAL, ALEX]),
    "rank-up-silver-to-gold": ("Rank up: Gold", LEARN, "Rank up", ["level up", "reward moment"], [OFFICIAL, ALEX]),
    "rank-up-gold-to-platinum": ("Rank up: Platinum", LEARN, "Rank up", ["level up", "reward moment"], [OFFICIAL, ALEX]),
    "rank-up-diamond-to-iridescent": ("Rank up: Iridescent", LEARN, "Rank up", ["level up", "top rank"], [OFFICIAL]),
    "iro-celebrates-silver-light": ("Iro celebrates", LEARN, "Lesson celebration", ["mascot moment", "reward moment"], [OFFICIAL, ALEX]),
    "iro-celebrates-iridescent-dark": ("Iro celebrates (dark)", LEARN, "Lesson celebration", ["mascot moment"], [OFFICIAL]),
    "weekly-recap-dark": ("Weekly recap", LEARN, "Weekly recap", ["my week with AI", "progress"], [ALEX, OFFICIAL, MEI]),

    # ── AI tool mastery
    "chatgpt-lesson-light": ("ChatGPT lesson", TOOLS, "ChatGPT path", ["get more out of ChatGPT", "AI tool tips"], [MEI, ARI, ALEX, MAYA]),
    "claude-lesson-light": ("Claude lesson", TOOLS, "Claude path", ["get more out of Claude", "AI tool tips"], [ARI, MEI, MAYA]),
    "world-map-chatgpt-light": ("ChatGPT path world", TOOLS, "ChatGPT path", ["master ChatGPT"], [MEI, ARI, OFFICIAL]),
    "world-map-gemini-dark": ("Gemini path world (dark)", TOOLS, "Gemini path", ["master Gemini"], [ARI, OFFICIAL]),
    "world-map-automation-light": ("Automation path world", TOOLS, "Automation path", ["automate your work"], [ARI, MAYA, OFFICIAL]),
    "automation-sort-light": ("Automate or not", TOOLS, "Automation", ["what to automate", "AI at work"], [ARI, MAYA]),
    "productivity-compare-light": ("Better work prompt", TOOLS, "AI for work", ["AI at work", "prompt tips"], [MAYA, ARI, ALEX]),
    "prompting-compare-light": ("Specific beats vague", TOOLS, "Prompting", ["prompt tips", "beginner"], [MEI, ARI, MAYA, ALEX]),
    "compare-prompts-dark": ("Clear prompt wins (dark)", TOOLS, "Prompting", ["prompt tips"], [ARI, MEI]),

    # ── Training Grounds
    "training-grounds-lab-light": ("Training Grounds: Prompt Lab", TRAIN, "Training Grounds", ["practice AI", "the Iro universe"], [OFFICIAL, ARI, MEI]),
    "training-grounds-duel-dark": ("Training Grounds: Duel", TRAIN, "Training Grounds", ["practice AI", "compete"], [OFFICIAL, ALEX]),
    "training-grounds-library-light": ("Training Grounds: Library", TRAIN, "Training Grounds", ["prompt library", "the Iro universe"], [OFFICIAL, ARI]),
    "prompt-lab-build-light": ("Prompt Lab: build", TRAIN, "Prompt Lab", ["prompt engineering", "practice"], [ARI, MEI, MAYA]),
    "prompt-lab-score-light": ("Prompt Lab: 10 out of 10", TRAIN, "Prompt Lab", ["prompt engineering", "satisfying score"], [ARI, MEI, OFFICIAL]),
    "prompt-lab-compare-light": ("Prompt Lab: before and after", TRAIN, "Prompt Lab", ["why prompts matter", "before and after"], [ARI, MAYA, MEI]),
    "prompt-lab-full-light": ("Prompt Lab: full run", TRAIN, "Prompt Lab", ["prompt engineering", "long demo"], [ARI, MEI]),
    "image-lab-light": ("Image Lab", TRAIN, "Image Lab", ["create with AI", "image prompts"], [MEI, ARI, OFFICIAL]),
    "image-lab-dark": ("Image Lab (dark)", TRAIN, "Image Lab", ["create with AI"], [ARI, OFFICIAL]),
    "delegate-or-diy-light": ("Delegate or DIY", TRAIN, "Delegate or DIY", ["what to hand to AI", "AI at work"], [MAYA, ARI, ALEX]),
    "delegate-or-diy-dark": ("Delegate or DIY (dark)", TRAIN, "Delegate or DIY", ["what to hand to AI"], [ARI, MAYA]),
    "duel-matchmaking-dark": ("Duel: match found", TRAIN, "Duel", ["compete", "gameplay montage"], [OFFICIAL, ALEX]),
    "duel-rounds-dark": ("Duel rounds", TRAIN, "Duel", ["compete", "fast quiz"], [OFFICIAL, ALEX]),
    "duel-win-dark": ("Duel victory", TRAIN, "Duel victory", ["win", "reward moment"], [OFFICIAL, ALEX]),
    "duel-full-match-dark": ("A whole duel", TRAIN, "Duel", ["compete", "long demo"], [OFFICIAL]),
    "ask-iro-answer-light": ("Ask Iro draws the answer", TRAIN, "Ask Iro", ["AI tutor", "ask anything"], [MEI, ARI, MAYA, OFFICIAL]),
    "ask-iro-answer-dark": ("Ask Iro (dark)", TRAIN, "Ask Iro", ["AI tutor"], [ARI, OFFICIAL]),
    "ask-iro-visual-light": ("Ask Iro: explore a visual", TRAIN, "Ask Iro", ["AI tutor", "visual explainer"], [MEI, ARI]),
    "ask-iro-quiz-dark": ("Ask Iro quizzes you", TRAIN, "Ask Iro", ["quiz me", "AI tutor"], [MEI, ALEX]),

    # ── Operator
    "progress-overview-light": ("Operator Build", OPERATOR, "Profile and six skills", ["my AI skills", "progress"], [OFFICIAL, ALEX, ARI]),
    "avatar-light": ("Customize your avatar", OPERATOR, "Avatar customization", ["make it yours", "customization"], [OFFICIAL, ALEX, MEI]),
    "gear-unlock-light": ("Gear unlocked", OPERATOR, "Gear unlock and equip", ["reward moment", "customization"], [OFFICIAL, ALEX]),
    "rank-ascension-bronze-light": ("Starting rank: Bronze", OPERATOR, "Rank progression", ["your starting rank"], [OFFICIAL, MEI]),
    "rank-ascension-gold-light": ("Rank reveal: Gold", OPERATOR, "Rank progression", ["rank progression"], [OFFICIAL, ALEX]),
    "rank-ascension-diamond-dark": ("Rank reveal: Diamond", OPERATOR, "Rank progression", ["rank progression"], [OFFICIAL]),
    "rank-ascension-iridescent-light": ("Rank reveal: Iridescent", OPERATOR, "Rank progression", ["top rank"], [OFFICIAL]),
    "league-light": ("Weekly league", OPERATOR, "Weekly league", ["compete", "community"], [OFFICIAL, ALEX]),
    "quests-board-light": ("Quest board", OPERATOR, "Quests", ["daily habit"], [OFFICIAL, ALEX]),
    "awards-light": ("Badges and certificates", OPERATOR, "Awards", ["achievements", "certificates"], [OFFICIAL, ALEX]),

    # ── more
    "ai-news-light": ("AI News this week", MORE, "AI News", ["keep up with AI", "news"], [ARI, MAYA, OFFICIAL]),
    "ai-news-story-light": ("Open an AI News story", MORE, "AI News", ["keep up with AI"], [ARI, MAYA]),
    "prompt-library-light": ("Prompt Library", MORE, "Prompt Library", ["prompts to copy", "AI at work"], [MAYA, ARI, MEI]),
    "certificate-light": ("Certificate", MORE, "Certificate", ["LinkedIn", "career"], [MAYA, ALEX, ARI]),
    "podcast-player-light": ("Lesson podcast", MORE, "Podcast mode", ["learn on the go"], [MEI, ALEX]),
    "create-conversation-light": ("Create Studio: ask for any topic", MORE, "Create Studio", ["learn anything", "custom paths"], [MEI, ALEX, OFFICIAL]),
    "create-path-full-light": ("Create a path with Iro, start to finish", MORE, "Create Studio", ["learn anything", "custom paths", "Iro asks, then builds"], [MEI, OFFICIAL, ARI, ALEX]),
    "create-build-reveal-light": ("Create Studio: path built", MORE, "Create Studio", ["learn anything", "custom paths"], [MEI, OFFICIAL]),
    "create-home-dark": ("Create Studio home (dark)", MORE, "Create Studio", ["learn anything"], [OFFICIAL]),
    "create-reveal-dark": ("Custom path reveal (dark)", MORE, "Create Studio", ["learn anything"], [OFFICIAL, MEI]),
    "building-path-light": ("Building your path", MORE, "Personal path", ["recommended for you", "personalised"], [OFFICIAL, MEI]),
    "commitment-stamp-light": ("Commitment stamp", MORE, "Onboarding", ["commit to learning"], [OFFICIAL, ALEX]),
    "pro-launch-light": ("Pro launch", MORE, "Iro Pro", ["Pro"], [OFFICIAL]),
}

THEME = lambda cid: "dark" if cid.endswith("-dark") or cid in {"duel-matchmaking-dark"} else "light"

# What a clip shows that is not a real learner's real result. Footage is the released app, but
# some screens were filled for filming; say so before a clip goes in an ad or a claim.
FIXTURE_AI = "fixture AI output"        # the AI's answers or picture were recorded, not live
SIMULATED_SCORE = "simulated score"     # a score or grade made up for the shot
SAMPLE_NAMES = "sample names"           # other learners' names and avatars are made up
SEEDED_PROGRESS = "seeded progress"     # XP, streak, rank or stats set up for the shot
REAL_NEWS = "real AI News stories (published briefings, replayed)"


def flags_for(cid: str) -> list[str]:
    out = []
    if cid.startswith(("prompt-lab-", "image-lab-", "ask-iro-", "create-conversation", "create-build-reveal", "create-reveal", "create-path-full")):
        out.append(FIXTURE_AI)
    if cid.startswith(("prompt-lab-score", "prompt-lab-full", "prompt-lab-compare", "duel-", "training-grounds-lab", "training-grounds-duel")):
        out.append(SIMULATED_SCORE)
    if cid.startswith(("league", "duel-", "awards", "weekly-recap", "certificate", "training-grounds-duel",
                       "create-build-reveal", "create-reveal", "create-path-full")):
        out.append(SAMPLE_NAMES)
    if cid.startswith(("streak-milestone", "streak-after", "rank-", "progress-", "league", "awards", "quests-board",
                       "weekly-recap", "xp-count-up", "iro-celebrates", "avatar", "gear-unlock")):
        out.append(SEEDED_PROGRESS)
    if cid.startswith("ai-news"):
        out.append(REAL_NEWS)
    return out


# Where text can go on a clip without covering the app: the longest run of rows that stay empty
# (no edges) in every sampled frame, inside the area TikTok, Reels and Shorts all keep clear
# (ugc_text.safe_area). Most app screens have no such band; then "text_zone" is null and the
# editor says to use the framed layout (the clip set lower and smaller, the text above it).
ZONE_TOP, ZONE_BOTTOM, ZONE_MIN = 0.11, 0.745, 0.075
EMPTY_ROW = 5.0                       # a row's edge energy (0-255, at 180x320) below which it is empty


def text_zone(path: Path) -> dict | None:
    from PIL import Image, ImageFilter
    info = probe(path)
    n = 320
    rows = [0.0] * n
    with tempfile.TemporaryDirectory() as tmp:
        for k in range(8):
            out = Path(tmp) / f"f{k}.png"
            ffmpeg("-ss", f"{info['duration'] * (k + 0.5) / 8:.2f}", "-i", str(path), "-frames:v", "1",
                   "-vf", f"scale=180:{n},format=gray", str(out))
            edges = Image.open(out).convert("L").filter(ImageFilter.FIND_EDGES).resize((1, n), Image.BOX)
            rows = [max(a, edges.getpixel((0, y))) for y, a in enumerate(rows)]
    best, run = (0, 0), None
    for y in range(int(ZONE_TOP * n), int(ZONE_BOTTOM * n)):
        if rows[y] <= EMPTY_ROW:
            run = y if run is None else run
            if y + 1 - run > best[1] - best[0]:
                best = (run, y + 1)
        else:
            run = None
    if (best[1] - best[0]) / n < ZONE_MIN:
        return None
    pad = 2                            # keep off the edges of the content around it
    return {"y0": round((best[0] + pad) / n, 3), "y1": round((best[1] - pad) / n, 3)}


def update_metadata() -> int:
    """Adds the content flags and the text zones to the existing catalog (no clip re-encoded)."""
    path = LIB / "catalog.json"
    cat = json.loads(path.read_text())
    for c in cat["clips"]:
        c["flags"] = flags_for(c["id"])
        c["text_zone"] = text_zone(LIB / c["file"])
        z = c["text_zone"]
        print(f"{c['id']:34} {'zone %.2f-%.2f' % (z['y0'], z['y1']) if z else 'no clear band'}  {', '.join(c['flags'])}")
    cat["flag_meanings"] = {FIXTURE_AI: "the AI's answers or picture were recorded for the shot, not generated live",
                            SIMULATED_SCORE: "a score, grade or match result made up for the shot",
                            SAMPLE_NAMES: "other learners' names and avatars are made up",
                            SEEDED_PROGRESS: "XP, streak, rank or stats were set up for the shot",
                            REAL_NEWS: "real published AI News briefings, replayed from a recording"}
    path.write_text(json.dumps(cat, indent=1, ensure_ascii=False) + "\n")
    write_readme(cat)
    return 0


def length_class(seconds: float) -> str:
    return "micro" if seconds <= 5.5 else "standard" if seconds <= 12.5 else "extended"


def probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    s = j["streams"][0]
    num, den = (int(x) for x in s["r_frame_rate"].split("/"))
    return {"width": s["width"], "height": s["height"], "fps": round(num / den, 2), "duration": float(j["format"]["duration"])}


def ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *args], check=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("capture_out", type=Path, nargs="?", help="the Capture Lab's out folder (holds raw/<group>/<id>.mp4)")
    ap.add_argument("--meta-only", action="store_true", help="only add flags and text zones to the existing catalog")
    ap.add_argument("--commit", default="", help="the app commit the footage was filmed from")
    ap.add_argument("--crf", type=int, default=21)
    a = ap.parse_args()
    if a.meta_only:
        return update_metadata()
    if a.capture_out is None:
        ap.error("give the Capture Lab's out folder, or --meta-only")
    found = {p.stem: p for p in (a.capture_out / "raw").glob("*/*.mp4")}
    (LIB / "clips").mkdir(parents=True, exist_ok=True)
    (LIB / "thumbs").mkdir(parents=True, exist_ok=True)
    clips, missing = [], []
    for cid, (title, cat, feature, uses, accounts) in CLIPS.items():
        src = found.get(cid)
        if src is None:
            missing.append(cid)
            continue
        dst = LIB / "clips" / f"{cid}.mp4"
        if not dst.is_file() or dst.stat().st_mtime < src.stat().st_mtime:
            ffmpeg("-i", str(src), "-an", "-vf", "scale=1080:1920:flags=lanczos,fps=30,format=yuv420p",
                   "-c:v", "libx264", "-preset", "slow", "-crf", str(a.crf), "-movflags", "+faststart", str(dst))
        info = probe(dst)
        thumb = LIB / "thumbs" / f"{cid}.jpg"
        if not thumb.is_file() or thumb.stat().st_mtime < dst.stat().st_mtime:
            ffmpeg("-ss", f"{info['duration'] * 0.45:.2f}", "-i", str(dst), "-frames:v", "1", "-vf", "scale=360:-2", "-q:v", "4", str(thumb))
        clips.append({
            "id": cid, "title": title, "category": cat, "feature": feature,
            "duration": round(info["duration"], 2), "length": length_class(info["duration"]),
            "resolution": f"{info['width']}x{info['height']}", "fps": info["fps"], "theme": THEME(cid),
            "app_version": APP_VERSION, "approved": True, "legacy": False,
            "file": f"clips/{cid}.mp4", "thumbnail": f"thumbs/{cid}.jpg",
            "size_mb": round(dst.stat().st_size / 1e6, 2), "uses": uses, "accounts": accounts,
            "source": "Iro Content Capture Lab, 9:16 browser capture of the released 4.0 app",
            "flags": flags_for(cid), "text_zone": text_zone(dst),
        })
    stale = sorted(p.stem for p in (LIB / "clips").glob("*.mp4") if p.stem not in {c["id"] for c in clips})
    for s in stale:
        print(f"note: clips/{s}.mp4 is not in this build's catalog (left in place)")
    clips.sort(key=lambda c: (CATEGORY_ORDER.index(c["category"]), list(CLIPS).index(c["id"])))
    total = sum(c["duration"] for c in clips)
    size = sum(c["size_mb"] for c in clips)
    catalog = {"library": "Iro 4.0 demo library", "app_version": APP_VERSION, "app_commit": a.commit,
               "format": "1080x1920, 30 fps, H.264, no sound", "count": len(clips),
               "total_seconds": round(total, 1), "total_mb": round(size, 1),
               "categories": CATEGORY_ORDER, "accounts": ALL, "clips": clips}
    (LIB / "catalog.json").write_text(json.dumps(catalog, indent=1, ensure_ascii=False) + "\n")
    write_readme(catalog)
    print(f"{len(clips)} clips, {total:.0f} s, {size:.0f} MB -> {LIB.relative_to(ROOT)}")
    if missing:
        print("not filmed (left out): " + ", ".join(missing))
    return 0


def write_readme(cat: dict) -> None:
    rows = []
    for c in cat["clips"]:
        z = c.get("text_zone")
        zone = f"{z['y0']:.2f}-{z['y1']:.2f}" if z else "none (use a gap)"
        rows.append(f"| `{c['id']}` | {c['title']} | {c['feature']} | {c['duration']:.1f} s ({c['length']}) | {c['theme']} | "
                    f"{', '.join(c['accounts'])} | {', '.join(c.get('flags') or []) or '-'} | {zone} |")
    by_cat = {k: [c for c in cat["clips"] if c["category"] == k] for k in cat["categories"]}
    summary = "\n".join(f"| {k} | {len(v)} | {sum(c['duration'] for c in v):.0f} s |" for k, v in by_cat.items())
    lengths = {k: sum(1 for c in cat["clips"] if c["length"] == k) for k in ("micro", "standard", "extended")}
    text = f"""# Iro 4.0 demo library

Approved footage of the released **Iro {cat['app_version']}** app for UGC hook-and-demo videos.
Every clip is {cat['format']}: vertical, clean, no overlays, no status bar, no text added, no
music. It is the real app filmed by the Content Capture Lab in the app repo (9:16 mode,
`scripts/capture-lab/takes-vertical.js`), app commit `{cat['app_commit'] or 'see catalog.json'}`.

**{cat['count']} clips · {cat['total_seconds'] / 60:.1f} minutes · {cat['total_mb']:.0f} MB.**
Lengths: {lengths['micro']} micro (up to 5.5 s), {lengths['standard']} standard (5.5 to 12.5 s),
{lengths['extended']} extended (longer; pick a stretch with the UGC editor's start and length).

`catalog.json` holds every clip's metadata (id, title, category, feature, duration, length
class, resolution, fps, theme, app version, file, thumbnail, suggested uses, creator accounts),
plus `flags` (what on screen is not a real learner's real result: fixture AI output, simulated
score, sample names, seeded progress, replayed real AI News) and `text_zone` (a band, as shares
of the height, where text covers none of the app, measured over the clip's frames; null when the
screen has no empty band: keep the clip full screen and put the text in a gap of the screen, such as
between the question and the answers).
The UGC editor lists these clips first, grouped by category. The older Iro 3.x screen
recordings in `assets/screens/` are legacy: the editor labels them and keeps them out of the
default list.

Rebuild after filming again: `python tools/iro_demo_library/build.py <capture out> --commit <sha>`
(`--meta-only` refreshes the flags and text bands without re-encoding).

## By category

| Category | Clips | Total |
|---|---|---|
{summary}

## Clips

| id | Title | Feature | Length | Theme | Accounts | Not real (flags) | Clear text band |
|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}

## Limits

- Filmed in a browser (Chromium) from the app's development web build: it shows layout,
  motion and timing, not native rendering, the keyboard or device performance.
- No backend: AI News shows the real Nov 30 to Dec 6 2026 briefing from a fixture; the Image
  Lab result is one of Iro's own AI-generated cover images, served as the generation result;
  Prompt Lab answers from a recorded live run; Ask Iro and Create Studio answer from the app's
  own preview fixtures; the duel opponent is the app's simulated opponent.
- No sound: the app's sound effects are not in the clips.
"""
    (LIB / "README.md").write_text(text)


if __name__ == "__main__":
    sys.exit(main())
