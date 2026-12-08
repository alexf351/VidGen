# Notes for Claude Code (and other agents) working in VidGen

## Music for a video
The music library (102 viral TikTok tracks) is not in git. Get it once after cloning:

```bash
python tools/music_library/sync.py          # all 178 files, about 540 MB
python tools/music_library/sync.py --clips  # or only the file each track recommends, about 165 MB
```

You need `gh auth login`, or `GITHUB_TOKEN` set to a token that can read the private repo
`alexf351/vidgen-audio-library` (Contents: read). Never print the token. If you get no access,
say so and make the video without music (`"track": ""`). Don't look for the audio anywhere else.

To choose a track for a video:
1. Pick the category that matches the video's tone. Run
   `python tools/music_library/pick.py --list-categories` to see the categories and moods.
2. For a video with a spoken line or voiceover, add `--talking`.
3. Run `python tools/music_library/pick.py --category <key> [--mood <tag>] [--talking] --json`
   and take the first result, unless its `recommended_formats` clearly misfit the video.
4. Put its `ugc_music` block in a UGC video's `music` (ugc.py: `track`, `level`), or its
   `run_json_music` block in a story video's `run.json` `music` (music.py). The track file is
   already the TikTok section, so leave `start` at 0.

`tools/music_library/catalog.json` has every field (id, artist, duration, mood, recommended
segment, source URL, licensing, platform restrictions, local path). Follow these rules:
- Don't commit any audio. This repo is public, and `assets/music/` is gitignored on purpose.
- Don't delete, rename or overwrite files in `assets/music/`. They are Alex's tracks too.
- Every track is approved for Alex's own accounts, but most are **not cleared for commercial
  use**. Read `licensing.platform_restrictions`, and if the video is a paid ad or for a brand
  account, say so before you use a track.
