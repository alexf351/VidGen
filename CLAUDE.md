# Notes for Claude Code (and other agents) working in VidGen

> ## Legacy code. Do not develop here.
> Since December 10, 2026 VidGen is developed in Alex's Growth OS repository (private), in its
> folder `vidgen/`, and only there. **This repository is now the footage library.**
> - Do not change code, templates, catalogs, tests or docs here, and do not open a pull request
>   that does. A change made here reaches nobody: the rendering computer runs the Growth OS
>   folder. If VidGen needs a fix or a feature, say so to Alex; it is made in Growth OS.
> - Only footage is committed here: app clips and their thumbnails, screen recordings, mascot
>   art, logos, App Store pictures (see "Footage library" in `README.md`). Never audio, never
>   finished videos.
> - The code here still runs, as it was on December 10, 2026 (commit `6bee79b`). It gets no
>   later fix, and its catalogs do not learn of footage added later. If you can read only this
>   repository, you may run it to make a preview; say "made with the legacy VidGen code" when
>   you hand the preview over.
> - Everything below describes VidGen as it was on that day.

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

### Licensing
Alex approved the whole music library for his videos (Dec 7-8, 2026) and accepted the platform
risk: a copyrighted song rendered into a video can be muted, blocked in some countries, or, on
YouTube, have its ad revenue claimed. **Pick any track that fits the video, automatically.** There
is no cleared-only restriction.

- Each pick prints a `LICENSE (info)` line. It is information only and does not limit the choice.
- A CC BY track (Monkeys Spinning Monkeys, Sneaky Snitch by Kevin MacLeod) comes with a credit line.
  Put it in the caption or description of the post.
- TikTok-native sounds (`licensing.tiktok_native_only`) are usually best added in the TikTok app
  itself, but they are still valid picks.

### Choosing a track
1. `python tools/music_library/pick.py --list-categories` shows the categories, moods and how many
   tracks are in each.
2. For a video with a spoken line or voiceover, add `--talking`.
3. `python tools/music_library/pick.py --category <key> [--mood <tag>] [--talking] --json` and take
   the first match, unless its `recommended_formats` clearly misfit the video.
4. Put its `ugc_music` block in a UGC video's `music` (ugc.py: `track`, `level`), or its
   `run_json_music` block in a story video's `run.json` `music` (music.py). The file is already the
   TikTok section, so leave `start` at 0.

`tools/music_library/catalog.json` has every field per track: id, artist, duration, mood, recommended
segment, source URL, and `licensing` (`commercial_use`, `commercial_usage`, `platform_restrictions`,
`attribution`, `tiktok_native_only`).

Rules:
- Don't commit any audio. This repo is public, and `assets/music/` is gitignored on purpose.
- Don't delete, rename or overwrite files in `assets/music/`. They are Alex's tracks too.

## A UGC video (a reaction hook, then Iro)
Make it with `python tools/ugc_make.py --template <id>` or `--spec <file>` (see `--list`, the
specs in `assets/ugc-templates/`, and ugc.make()). Creators: Mei is VolumeReel persona `mina`
(voice Mia `NCXuWNJQQvNzPsNoESwl`), Ari is `terrence` (voice Liam `TX3LPaxmHKxFdv7VOQHJ`), Official
Iro has no persona (voice `UgBBYS2sOqTuMpoF3BR0`). App clips come from the Iro 4.0 library
(`lib/<id>.mp4`, assets/iro-4.0/demo-library/catalog.json); legacy 3.x screens only when asked.
- Music: any library track, picked for the video's creative fit, never limited to the CC BY two.
  Set a track id or file, or `"music": {"pick": {"category", "mood", "pace", "hook", "talking"}}`,
  which ranks the whole library (ugc.pick_tracks; `python tools/ugc_make.py --suggest ...` shows
  the ranking and why). TikTok-native sounds rank lower (better added in the TikTok app; allow
  them with `"native": true`); `"cleared_only": true` is an optional filter. Put a CC BY track's
  credit line in the caption.
- Rights before posting: the state's `music_rights` lists what needs a person's look (a
  copyrighted or unknown track, a TikTok-native sound rendered in, a missing CC BY credit).
  VidGen's Post asks for `music_ok`; when posting any other way (the Post Bridge MCP), name these
  issues to Alex first and get his yes. Never skip the check to post faster.
- Text: overlays with a preset (`snapchat_classic`, `tiktok_classic`, `tiktok_background`, or
  the `vidgen_*` looks). App clips play full screen (`"layout": "full"`), exactly as filmed: put
  the text in a real gap of that screen (between the question and the answers, under the score,
  above the buttons), set `y` by eye and check a frame (`ugc.frame`); `"y": "auto"` finds the
  clearest gap but check it. Read the state's `warnings`. On a reaction keep the text above the
  face (y about 0.12-0.15).
- No spoken hook by default: an AI voice is the easiest part to spot. Text on screen carries the
  hook; add a `"say"` only when asked.
- Clips flagged in the catalog (fixture AI output, simulated score, sample names, seeded
  progress) are fine for organic posts; say so before one goes in an ad or a claim.
- A spoken line costs ElevenLabs characters once (cached). Nothing here posts anything.
- Wall of Text format (`"format": "wall_of_text"`, template `mei-wall-of-text`): one long text
  block (up to 2,200 characters, paragraphs kept) over one reaction or lifestyle clip, no app
  footage and no voice by default. `python tools/ugc_make.py --template mei-wall-of-text
  --text-file story.txt [--duration 10]`. The size fits itself to the text and the safe band
  (the `wall_of_text` preset); a manual `"wall": {"size": N}` turns fitting off. The video is
  9 s by default and the clip repeats (`"loop": "pingpong"`). It refuses to render text that
  runs off the frame and warns below 38 px or inside an app's buttons. Hook + Demo is
  unchanged; the 160-character limit still applies to its overlays.
- Playback speed per piece: `"speed": 2` on any timeline piece (0.5 to 4, default 1, left out at 1x).
  It is applied after the trim: `"seconds"` is how much of the clip is used, and the piece plays
  for seconds / speed (a 6 s chest at 2x takes 3 s). Text times, spoken lines and the clip's own
  sound follow the played time; the music never changes speed. The editor has presets 0.5x-4x, a
  custom value, and "Original 6.0 s · 2x · plays 3.0 s".

## Growth OS (optional; nothing changes unless it is switched on)
Details: `docs/growth-os-integration.md`. Short version:
- Each finished video gets a small record beside it (`<video file>.growthos.json`): hook, format,
  persona, clips, music, length, cost. It is written from what the render already knows. Leave a
  field empty when it is unknown; never guess one. `GROWTH_OS_META=0` turns the file off.
- Nothing is sent anywhere unless `GROWTH_OS_URL` and `GROWTH_OS_TOKEN` are both set. Never print
  or log the token, and never put it in a file in this repository.
- A Vercel preview of Growth OS sits behind Vercel's sign-in. `GROWTH_OS_VERCEL_BYPASS` (the
  project's Protection Bypass for Automation secret) lets the tools through; it is a secret like
  the token: never print it, log it or write it to a file. When a tool says "Vercel's sign-in
  answered, not Growth OS", nothing was sent.
- To link a video to research, pass the finding's id (`--finding-id` on `tools/growth_os_meta.py`,
  or `"growth_os": {"finding_id": "..."}` in a UGC spec). Don't invent an id.
- `tools/growth_os_assets.py` lists the media for the Growth OS asset catalog. It reads; it copies
  and uploads no file. A licence nobody recorded stays `unknown`.
- `tools/growth_os_worker.py` is off unless `GROWTH_OS_WORKER_ENABLED=1` on the rendering computer.
  Don't enable it, and don't run it against the hosted site, unless Alex asks. It never posts, and
  it refuses a job with a spoken line or a story video unless the job carries his approval.
- Which code a worker runs: `python tools/growth_os_worker.py --check` (asks Growth OS nothing,
  makes nothing). Updating it: `python tools/growth_os_worker_update.py`, with `--dry-run` first.
  It only fast-forwards; when it refuses, do what it prints. Never get around a refusal with
  `git reset --hard`, a rebase or `git clean`. `GROWTH_OS_WORKER_AUTO_UPDATE` (`notify`, `apply`)
  is Alex's to set. Details: `docs/worker-update.md`.
- When VidGen sits inside the Growth OS repository (`vidgen/`), the footage is not in git there.
  `python tools/media_sync.py --check` says what is missing; it copies only with `--from <a
  VidGen checkout> --apply`, never deletes, and never touches `assets/music/`. After adding or
  removing tracked media here, run `python tools/media_sync.py --write-manifest`.

## The editor from another device (off unless set)
`docs/private-network-editor.md`. `VIDGEN_ALLOWED_HOSTS`, `VIDGEN_FRAME_ANCESTORS` and
`VIDGEN_EDITOR_BIND` let Alex open the editor over a private network of their own devices. The
editor has no login and can spend and post, so don't set them, and never bind it to `0.0.0.0`
or put it behind a public address, unless Alex asks. The command line does not read them.
