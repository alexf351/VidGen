# Notes for Claude Code (and other agents) working in VidGen

## Music for a video
The music library (102 viral TikTok tracks plus PIXY LEGACY; 103 tracks, 178 MP3s, 538 MB) is not
in git. Get it once after cloning:

```bash
python tools/music_library/sync.py          # all 178 files, about 540 MB
python tools/music_library/sync.py --clips  # or only the file each track recommends, about 165 MB
```

You need `gh auth login`, or a token that can read the private repo `alexf351/vidgen-audio-library`
(Contents: read) in `GITHUB_TOKEN`/`GH_TOKEN`. If the environment holds it as `VIDGEN_AUDIO_TOKEN`
(so it doesn't replace the GitHub login for VidGen itself), run
`GITHUB_TOKEN="$VIDGEN_AUDIO_TOKEN" python tools/music_library/sync.py`. Never print or log the token.
If you get no access, say so and make the video without music (`"track": ""`). Don't look for the
audio anywhere else, and never copy it into git.

### Licensing rule: cleared tracks only, unless Alex says otherwise
Almost nothing in this library is cleared for commercial or published use. Today **2 of 102
tracks** are (Monkeys Spinning Monkeys and Sneaky Snitch, Kevin MacLeod, CC BY 4.0). The other 100
(82 label tracks not checked for commercial use, 15 TikTok-only sounds, 3 unverified) plus PIXY LEGACY
(source unknown) are approved only for Alex's own small accounts.

- **Automatic selection for published content must use cleared tracks only.** `pick.py` does that by
  default. Never pick, hard-code or hand-select an uncleared file for a video that will be posted,
  and never browse `assets/music/` for a "better" song.
- **`--allow-uncleared` is Alex's decision, never yours.** Use it only when Alex explicitly asks, in
  this session, for an uncleared or viral track. Say that you are using it and why.
- A cleared pick comes with a credit line. Put it in the caption or description of the post.
- If `pick.py` finds nothing cleared that fits (exit code 2), say so and make the video without music
  or ask Alex. Do not work around it.
- A TikTok-only sound (`licensing.tiktok_native_only`) belongs in the TikTok app, not rendered in.

### Choosing a track
1. `python tools/music_library/pick.py --list-categories` shows the categories, moods and how many
   tracks in each are cleared.
2. For a video with a spoken line or voiceover, add `--talking`.
3. `python tools/music_library/pick.py --category <key> [--mood <tag>] [--talking] --json` and take
   the first match, unless its `recommended_formats` clearly misfit the video.
4. Put its `ugc_music` block in a UGC video's `music` (ugc.py: `track`, `level`), or its
   `run_json_music` block in a story video's `run.json` `music` (music.py). The file is already the
   TikTok section, so leave `start` at 0.

`tools/music_library/catalog.json` has every field per track: id, artist, duration, mood, recommended
segment, source URL, and `licensing` (`commercial_use`, `commercial_usage`, `platform_restrictions`,
`attribution`, `tiktok_native_only`, `auto_select_for_published_content`).

Rules:
- Don't commit any audio. This repo is public, and `assets/music/` is gitignored on purpose.
- Don't delete, rename or overwrite files in `assets/music/`. They are Alex's tracks too.
