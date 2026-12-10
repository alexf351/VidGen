# VidGen

> ## This repository is the footage library. Its code is legacy.
> Since December 10, 2026 VidGen is developed in Alex's Growth OS repository (private), in its
> folder `vidgen/`, and only there. The code, templates, catalogs, tests and docs in this
> repository stopped that day at commit `6bee79b`. They are kept, with every branch and the
> whole history, and they still run, but they are not changed any more: **do not develop here.**
> What this repository is for now is in the next section. The rest of this file describes
> VidGen as it was on December 10, 2026.

## Footage library

This repository holds the footage VidGen renders with. Growth OS holds none: its git ignores
every media file, and a computer that renders copies the footage from a checkout of this
repository with VidGen's `tools/media_sync.py` (run from the Growth OS folder `vidgen/`).

| Footage | Folder here |
| --- | --- |
| Iro 4.0 app clips | `assets/iro-4.0/demo-library/clips/` |
| Their thumbnails | `assets/iro-4.0/demo-library/thumbs/` |
| Iro 3.x screen recordings and stills | `assets/screens/` |
| Mascot poses, logos, raw screenshots | `assets/mascot-4.0/`, `assets/logos/`, `assets/iro-4.0/raw/` |
| Mascot and app icon | `assets/iro.png`, `assets/app_icon.png` |
| App Store pictures, the 3.20 archive | `assets/iro-4.0/app-store/`, `assets/archive/` |

Adding or replacing footage:

1. Put the file in its folder here, commit and push. Media files only.
2. In Growth OS, add the text that describes it (for an app clip, its entry in
   `vidgen/assets/iro-4.0/demo-library/catalog.json`) and write the list of what this
   repository holds: `python tools/media_sync.py --write-manifest --from <a checkout of this
   repository>`, run in `vidgen/`. Commit both there.
3. On each computer that renders: `git pull` here, then in the Growth OS folder `vidgen/`:
   `python tools/media_sync.py --from <this checkout> --apply --update`, and
   `python tools/growth_os_assets.py --send` so Growth OS's Asset Library matches.

Not here, ever: music (it has its own private repository, `tools/music_library/sync.py`),
finished videos, keys. The catalogs and the manifest in this repository are the legacy copies
and are not updated; the ones Growth OS holds are the truth. The full routine is in Growth OS:
`vidgen/docs/footage-library.md`.

A Python CLI that turns a one-line story premise into a finished 9:16 animated short.
Each pipeline step writes its output to `runs/<run_id>/`, so any step can be re-run on its
own without redoing the others.

**Status:** all five steps are built. `python main.py new "<premise>"` runs script, images,
video, voice and assemble in order and leaves `runs/<run_id>/final.mp4`.

Every finished video (every format, the code renders, UGC videos, stories and lessons) is
written for the apps that compress it again: H.264 with a keyframe every 2 seconds, sound at
48 kHz, and the index at the front of the file (`KEYFRAME_ARGS` and `AUDIO_RATE` in
`common.py`). Instagram and TikTok keep it sharper that way, mostly on movement.

## Setup

Requires Python 3.11+ and ffmpeg (with libass, which every common build has).

macOS / Linux:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config.local.example.yaml config.local.yaml   # then fill in your keys
python main.py doctor
```

Windows (PowerShell):

```powershell
winget install Python.Python.3.11
winget install Gyan.FFmpeg          # then open a NEW terminal so ffmpeg is on PATH
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
copy config.local.example.yaml config.local.yaml   # then fill in your keys
python main.py doctor
```

`python main.py doctor` checks ffmpeg and ffprobe (and that the build has libass and libx264),
the caption font, each API key, `assets/iro.png`, `assets/app_icon.png`, the app screenshots and
that the output folder is writable, and prints PASS / FAIL / SKIP per item. It makes no API calls.

On Windows, quote premises with single quotes in PowerShell if they contain `$` (inside double
quotes PowerShell replaces `$500` with an empty variable): `python main.py new 'He lost $500'`.

**The music library** (about 100 viral TikTok tracks, private): `python tools/music_library/sync.py`.
It needs `gh auth login` or a `GITHUB_TOKEN` that can read `alexf351/vidgen-audio-library`.
See [Music library](#music-library).

### Configuration layers

1. `config.yaml`: committed project settings (models, prices, providers, voices, music).
2. `formats/<name>/format.yaml`: the video format picked with `--format` (default
   `pixar_arc`): style line, cast, aspect, clip length, captions, grade, shot timing and
   the script rules. See [Video formats](#video-formats).
3. `config.local.yaml`: your machine. Not committed. Deep-merged over `config.yaml`, so it only
   needs the settings you change: API keys, `ffmpeg_path`, `default_video_provider`,
   `default_image_provider`, `output_dir`, or any other key. Start from
   `config.local.example.yaml`. Format settings can be overridden here too (for example
   `assemble: {caption_size: 80}`).
4. Environment variables win over all files: the API keys (`ANTHROPIC_API_KEY`, `FAL_KEY`,
   `ELEVENLABS_API_KEY`, `SUME_API_KEY`, also loaded from `.env`), and `VIDGEN_FFMPEG_PATH`,
   `VIDGEN_OUTPUT_DIR`, `VIDGEN_VIDEO_PROVIDER`, `VIDGEN_IMAGE_PROVIDER`.

Every command starts by printing which of these were loaded and where each key came from,
never the values. Nano Banana runs through fal or Sume, so it uses `FAL_KEY` or `SUME_API_KEY`;
there is no separate Gemini key.

Captions use the bundled `assets/fonts/Montserrat-BlackItalic.ttf` (SIL Open Font License,
`assets/fonts/OFL-Montserrat.txt`), loaded by libass directly, so nothing needs to be installed.

## Usage

```bash
# create a run and execute every step in order
python main.py new "A laid-off line cook opens a food truck and nobody shows up on day one"

# pick a video format (default pixar_arc); list the installed ones
python main.py new "A laid-off line cook opens a food truck" --format pixar_arc
python main.py new "A laid-off line cook opens a food truck" --length standard   # a 40-60 s video
python main.py formats

# choose the app screenshots the video shows (list them with: python main.py screens)
python main.py new "A laid-off line cook opens a food truck" --screens streak,rank_up

# skip the script step: use a script that is already written (list them with: python main.py ready)
python main.py new --format pixar_mirror --ready the_standup

# script only: write and print the shot list, nothing sent to fal, Sume or ElevenLabs
# (it still calls Claude to write the script, a few cents)
python main.py new "A laid-off line cook opens a food truck" --dry-run

# re-run a single step on an existing run
python main.py step 20261103-201530-a-laid-off-line-cook script

# regenerate only specific shots (images, video or voice)
python main.py step 20261103-201530-a-laid-off-line-cook images --only 3,7

# regenerate one shot's image + video
python main.py reroll 20261103-201530-a-laid-off-line-cook 7

# move a shot to another place (here shot 2 becomes shot 1). Its picture, clip and voice move
# with it, nothing is generated; assemble again for the video in the new order
python main.py move 20261103-201530-a-laid-off-line-cook 2 1

# after editing locked_characters in the format: update an existing run's script.json,
# drop the stale reference sheets, and print the images --only command to regenerate
python main.py recast 20261103-201530-a-laid-off-line-cook

# let Claude check every picture, clip and the cut as the video is made (qa_report.json);
# --auto-fix also makes a flagged picture or clip again with the reviewer's fix (max 2 a shot)
python main.py new "A laid-off line cook buys a food truck" --review --auto-fix
# check a video that is already made, or only its clips, or only shots 3 and 7
python main.py review 20261103-201530-a-laid-off-line-cook
python main.py review 20261103-201530-a-laid-off-line-cook --what clips --only 3,7 --fix

# pick a caption style for a new video, or change it on a finished one (then assemble again)
python main.py new "A laid-off line cook buys a food truck" --captions yellow_pop
python main.py captions 20261103-201530-a-laid-off-line-cook headline
python main.py step 20261103-201530-a-laid-off-line-cook assemble
```

Every step skips shots whose output file already exists. `--only` and `reroll` override that
for the shots they name.

Step names, in pipeline order: `script`, `images`, `video`, `voice`, `assemble`.

`step`, `reroll` and `recast` reuse the format the run was created with (saved in `run.json`);
runs made before formats existed use `pixar_arc`.

## Video formats

A format is a folder under `formats/` that holds everything specific to one kind of video. The
pipeline (steps, providers, ffmpeg) is shared; the format supplies the settings and the prompt
text.

```
formats/<name>/
  format.yaml        name, description, duration target, aspect + resolution, fps,
                     clip_seconds, cast (locked | none), beats, style line,
                     max_animated_shots, rules (shot counts, word budget, CTA caption,
                     cards, montage, app screens, banned image_prompt wording),
                     captions, grade, timing, app_screens, locked_characters
  script_prompt.md   system prompt for the script step
  shot_rules.md      image / video prompt rules, inserted at {{SHOT_RULES}}
  blocks/*.md        prompt pieces the script step picks between (app screens / none)
  examples/          optional example scripts
```

Prompt files are sent as written, with `{{NAME}}` placeholders filled from the format's
rules (`{{SHOT_MIN}}`, `{{CTA_CAPTION}}`, `{{STYLE}}`, `{{CAST}}`, ...); an unknown
placeholder is an error. `python main.py formats` lists what is installed.

`pixar_arc` is the original pipeline moved into this shape with nothing changed: the same
prompt bytes, validation, captions, grade and timing. To make a new format, copy
`formats/pixar_arc`, rename the folder and `name:`, and edit.

### Installed formats

| format | look | story |
|---|---|---|
| `pixar_arc` | 3D animated feature | the dumped-and-fired hero arc, dialogue, flex montage (default) |
| `pixar_mirror` | the same look and cast | one small scene played twice: brushed off, opens Iro, three progress shots with his rank and a climbing number, a time card, the same scene with the roles reversed |
| `pixel_art`, `ps2`, `comic`, `brick`, `claymation`, `paper_cutout`, `retro_anime`, `low_poly`, `risograph`, `miniature` | one look each | a narrated 15-25 s story ad: someone wants something, it goes wrong, they open Iro, it pays off, a twist, SEARCH IRO AI |
| `style_switch` | a different look every shot, on hard cuts | the same narrated story |
| `ps2_skit` | the PS2 cutscene look of `ps2` | a deadpan 22-30 s comedy skit, all dialogue, no narrator: someone with authority sizes the hero up (meeting her dad, a job interview), the brags climb, the hero answers in a few flat words, one silent shock close-up, the room turns, a button line, SEARCH IRO AI. A POV tag on the first shot, plain game subtitles. The shape follows [Starpop's PS2 Cutscene Skit](https://starpop.ai/formats/ps2-cutscene-ad); the words, cast and sets are VidGen's own. Every shot is a clip, so it is best with clip sound on (the characters say their lines with moving lips) |

| `pixar_revenge` | the same look and cast | almost wordless: a public rejection, she leaves with a richer man, the grind in quick flashes, a time card, the reunion and one comeback line |
| `pixar_ladder` | the same look and cast | "I can fix that": doubted, he does the work on screen, gets paid, word spreads, every client is bigger than the last |
| `pixar_steps` | the same look and cast | a 90-110 s film plus tutorial: the rejection, the method shown working, then the hero gives it in numbered steps, one of them Iro |
| `side_by_side` | a sunny painted street seen straight from the front | no voice: two neighbours side by side in one fixed picture, the time stamp jumping DAY 1 to YEAR 1 while one side fades and the other grows; the two sides are named at the top ([below](#side-by-side-one-street-day-1-to-year-1)) |
| `two_rooms` | a warm painted cutaway, like a dollhouse seen from the front | no voice at all: two people with the same job in two rooms, one above the other; three long shots, a short line of text every second or two, and a question at the end ([below](#two-rooms-three-shots-no-voice)) |
| `open_world_heist` | gameplay from a sunny open-world crime game: a pastel beach city, a third-person camera, no HUD | a 22-30 s heist, all dialogue: a masked crew (Ghost, Roxy, Dez, the same three every time) walks into a bank in broad daylight, the vault is full of gold, and the leader takes one phone instead. A mission title on the first shot, game subtitles, SEARCH IRO AI. The look is the genre's on purpose; the crew, the city and every line are VidGen's own, and a real game's name in a picture or a line is refused. Every shot is a clip, so it is best with clip sound on. Ready-made script: `the_big_score` |
| `portal_lab` | an adult animated sci-fi sitcom: flat colours, wobbly outlines, a garage lab with a green portal | a 22-30 s episode, all dialogue: Gus (the nervous assistant) has an ordinary AI problem, Doc (the manic genius) fixes it the insane way, it blows up, and the real invention is Iro. Doc and Gus are VidGen's own characters; a real show's names or catchphrases are refused. Best with clip sound on. Ready-made script: `the_brain_helmet` |

Every format above except the five `pixar_*` ones, `ps2_skit`, `open_world_heist` and `portal_lab` can also use the Claude Code engine (below).
Three formats run only on it: `blender_3d` (Blender 3D), `product_launch` (a HyperFrames launch film)
and `animated_story` (cartoon people in a 3D town, drawn in code).

Six more, from the formats ad buyers rank highest right now:

| format | what it is | what it adds |
|---|---|---|
| `letter_ad` | a personal letter, handwritten line by line on a paper card over a quiet photo, read aloud | letter shots |
| `confession` | a person admits something to their phone camera, then what fixed it | talking shots |
| `talking_head` | one person, straight to camera, a bold opinion and three quick points | talking shots |
| `street_interview` | a host with a mic stops strangers; the sharp answer is the ad | talking shots |
| `founder_podcast` | a podcast clip where the founder tells the story behind the app | talking shots |
| `song_ad` | a 3D animated mini-story told as a song, karaoke lyrics on screen | song mode |

And seven modelled on formats from Fastlane's gallery:

| format | what it is | built on |
|---|---|---|
| `explainer_3d` | a fast narrated 3D explainer ad in the Zack D Films style: one idea about AI as a chain of things you can see | narrator + clips |
| `true_story_3d` | one strange true event in the same style ("He tied 42 balloons to a lawn chair"); no ad, no call to action | narrator + clips |
| `skeleton` | a glowing skeleton lives your day while a narrator explains what your brain is doing | narrator + a locked skeleton |
| `felt`, `fashion_doll` | the narrated story ad in needle-felted wool, or with plastic fashion dolls (the Barbie look) | same as claymation |
| `news_anchor` | a deadpan anchor breaks the viewer's problem as tonight's top story, red banner on screen | talking shots + labels |
| `podcast` | two hosts at their mics, back-and-forth | talking shots |
| `beginner_expert` | three people pass a mic, each with a sharper take, with BEGINNER / INTERMEDIATE / EXPERT tags | talking shots + labels |

(The Lego look is the `brick` format.)

The two 3D formats share one story craft: line 1 is the odd physical act ("He ..."), every
sentence after it starts with a hinge word (Then, Suddenly, So, Because, But, Later) and is one
visible action, the context arrives late after "You see,", and there is a new picture for every
line from a fixed shot kit (macro insert, hero low angle, top-down, glow highlight, a big 3D
number, a thought bubble ...), with calm shots only. For `true_story_3d` the premise is the
event; the script is told to use only facts it is sure of, and it rejects questions and calls to
action, but check the facts yourself before posting.

Each adds one capability a format can switch on in its `rules`:

- **Labels** (`rules.labels: true`). A shot may carry `"label"`: a tag of up to three words shown
  at the top of the screen for the whole shot, on a coloured box. The format's `labels:` block
  sets size, position, the default box colour and a colour per label text.

- **Letter shots** (`rules.letter: true`). Every shot carries `"letter"`: its line of the letter.
  The assemble step draws the letter so far, in a handwriting font (Caveat, `assets/fonts/`), on
  a ruled paper card over the shot's picture; the letter grows line by line and scrolls when the
  card is full. A shot with `"image_prompt": ""` keeps the previous background, so a letter ad
  needs only a few images. Card look: the `letter:` block in the format (paper, ink, font size).
- **Talking shots** (`rules.talking: {max: n}`). A shot with `"talk": true` shows only its
  speaker; the video step turns its keyframe into a lip-synced clip of them saying the line, with
  fal's talking-avatar model (`fal.avatar_model`, Kling AI Avatar v2 Standard, about $0.06 a
  second of speech; always on fal, whichever video provider you pick). The shot's voice line is
  made first if it is missing, and redoing a talking shot's voice deletes its clip so the lips
  never go out of sync. Cast yourself from the Characters page (e.g. as the founder).
- **Song mode** (`rules.song: true`). The script adds `"song": {"style": "..."}` and every
  shot's `vo_line` is a lyric line. The voice step sends the lyrics and style to the ElevenLabs
  Music API (`elevenlabs.music_model`, needs a paid plan; price in `music_cost_per_minute`,
  check yours), then ElevenLabs forced alignment finds when each word is sung. Every shot lasts
  exactly as long as its line, the song is the soundtrack, and the captions follow the lyrics.

The ten looks and the narrated story shape come from the claude-animation-styles skill
(`skills/claude-animation-styles/`). That skill renders with hand-written three.js code in
Claude Code; here each look is a style line plus image rules for the image model, so it runs on
the normal pipeline. The narrated formats set `rules.narrator: true`: the narrator speaks with
`voices.narrator` (falling back to `voice_id`). `pixar_arc` has no narrator: its dialogue tells
the story. A format that wants both sets `narrator: true` with `rules.dialogue_lines_min` (how
many lines must still be spoken by characters).

A format can carry `title:` (shown in the UI), `cover.jpg` (its gallery card) and `example.mp4`
(its preview). Set the last two from any run in the UI: "Use as cover" on a shot, "Use as
example" on a finished video.

### Your characters

Make a character once and cast it in any format: on the **Characters** page of the UI (or by
hand in `library/characters/<id>/`, which git ignores). A character has a name, a one-sentence
description (identity only: age, face, hair, skin, build), an optional usual role and ElevenLabs
voice id, and a picture. Get the picture by uploading one or by drawing it from the description
in any format's style (one image call). "Describe from picture" asks Claude for the description.

On the create screen, the **Cast** section lets you swap any of the format's characters for one
of yours (yours takes over their role, and their voice if you set none) or add one of yours to
the story. From the CLI:

```bash
python main.py new "<premise>" --cast dana=marcus           # dana plays marcus's role
python main.py new "<premise>" --format claymation --cast rex   # rex joins the story
```

The cast is saved in the run's `run.json`, so step, reroll and recast keep using it. In the
images step a library character's sheet is drawn from its picture in the run's style the first
time it is used in that format (cached in `characters_cache/` as `lib-<id>@<format>-<hash>.png`;
editing the picture or description draws a fresh one). Tick "Use my picture exactly as it is"
to skip that and use the picture itself as the reference.

### App screens

The demo beat of a video shows the real app: a screenshot on a phone in the hero's hand, never
a drawing of the app. VidGen ships a library of 28 Iro screens in `assets/screens/`, described in
`assets/screens/library.yaml`. They show **Iro 4.0**; all but three also move (a recording of
up to six seconds sits beside the picture):

| group | screens |
|---|---|
| Opening the app | building your path, first rank (Bronze III), learning path, choose a path |
| Learning | lesson card, lesson question, correct answer, match the tools, combo, lesson podcast |
| Coach and practice | Ask Iro, Prompt Lab score, prompt before and after, duels |
| Wins and rewards | lesson complete, streak, streak ignition, reward chest, rank up, unit complete, certificate |
| Progress and rank | after a lesson, progress, weekly league, quests, awards |
| More of the app | create a path, your avatar |

The Iro 3.20 set (the same file names, the older app) is kept in `assets/archive/iro-3.20/screens/`.
To go back, copy that folder's files over `assets/screens/`.

```bash
python main.py screens                                   # the library, with the names below
python main.py new "premise" --screens streak,rank_up    # this video shows exactly these
```

Every format can use every screen. The script writer reads each screen's `shows` line and
picks the one that fits the moment. To decide yourself, pin them: `--screens` on the command
line, or the **App screens** card on the create screen in the UI, which opens a picker with a
thumbnail of every screen. A format shows a fixed number (Pixar Arc and Pixar Steps two, the
other Pixar shapes one), so that is how many you can pin. Pinned screens are saved in the run's
`run.json` (`"screens"`); the script step then offers only those and refuses a script that leaves
one out or shows one twice.

After the script is written you can still swap a screen: in **Script and editing**, an app
screen row shows its picture and a **Change screen** button. Swapping is free, because only the
assemble step uses the screenshot; save, then assemble again.

**Your own screenshots.** In the UI, **App screens** in the sidebar lists the library, and
"Add a screenshot" under *Your own* takes a phone screenshot (PNG or JPG, upright), a name and
a line saying what it shows. You can also drop pictures straight into `assets/screens/mine/`;
they are listed under their file names. Yours are offered to every format next to the shipped
ones, can be pinned and swapped the same way, and are not in git. Give each one a real `shows`
line: it is all the script writer knows about the picture.

**Screens that move.** Twenty-five of the shipped screens are recordings of the app, not
stills, and play on the phone for four to six seconds:

| screen | what plays |
|---|---|
| building your path | Iro types as the web of skills and tools lights up and the count runs to 100 |
| first rank | Iro runs through the six rank looks and locks into Bronze III |
| learning path | the path map scrolls up past lessons and Iro scenes, then back to the START card |
| choose a path | the cover banner swipes through three paths, then the list scrolls |
| lesson card | a lesson opens on its cover art, then the next card slides in |
| correct answer | the right answer is tapped, turns green, the bar fills, "Correct!" slides up |
| match the tools | four pairs are matched one after another, then "Correct!" |
| combo | a third right answer in a row: the gold COMBO x3 stamp lands |
| Ask Iro | a question is asked, the answer streams in and Iro draws a diagram |
| Prompt Lab score | the ring counts up to 10 out of 10 and the five bars fill |
| prompt before and after | the vague answer above the better one, then the full comparison opens |
| duels | searching for an opponent, the VS banners, FIGHT! |
| lesson complete | Iro celebrates, three stars, the XP counts up to +65 |
| streak | the flame surges, 4 rolls to 5, the week's days tick |
| streak ignition | a swipe lights the cold flame, it erupts around Iro, day 1 |
| reward chest | the chest is tapped to legendary, the lid snaps open on +400 gems |
| rank up | Silver to GOLD with Iro in gold and confetti |
| unit complete | the checklist of what you can do now stamps in line by line |
| after a lesson | the rank bar steps up a division, the certificate and league rows land |
| progress, weekly league, quests, awards | each screen scrolls through its content |
| create a path | Iro finishes building a custom path and it lands with its cover art |
| your avatar | the avatar is randomized a few times |

In the UI they carry a play mark and play when you hover over them; `python main.py screens`
marks them `[moves, 4s]`.

A label on an app screen shot (`"label": "OPENS IRO"`) is drawn right under the phone at
80 px (`assemble.label_app_size`), not at the top of the frame at 50 px like other labels,
where it was too small to read on a phone; `assemble.label_under_phone: false` puts it back.
An app screen shot may carry a label in every format, also one whose rules have no `labels`
(Pixar Arc): the label belongs to the phone. A label on a drawn shot still needs `labels: true`.

A screen moves when a recording with the same name sits beside its picture (`streak.jpg` +
`streak.mp4`). The picture is its thumbnail and the fallback. An app screen shot with a
recording lasts as long as the recording (up to `assemble.app_clip_max_seconds`, 6), and the
recording plays inside the same phone, in the hand or in the plain frame; a recording shorter
than the shot holds its last frame. The script writer is told which screens move. When a
format shows less than the whole recording (Mirror, Ladder and Revenge show 2 seconds), it
plays from the screen's `clip_from` in `assets/screens/library.yaml`: the second its best part
starts. "Building your path" opens on Iro alone at 0%, so it plays from 2.4 s, where the whole
web is lit and the count runs to 100. A screen with no `clip_from` plays from its start.

- Show the still instead, for one shot: untick **Play the recording** on the app screen row
  in the script editor (`"app_still": true` on the shot).
- Show stills everywhere: `assemble.app_screen_clips: false` in `config.local.yaml`, or a
  format's `timing.app_screen_clips: false`.
- Your own recording: "Add your own" takes a screen recording too (MP4 or MOV).
  It is re-encoded to a silent MP4, cut to 12 seconds, and its picture is made from one of its
  frames. Or drop the file in `assets/screens/mine/`. Trim it first so it starts where the
  action starts.

**Wide screens go on a laptop.** Iro is a web app too, and some things worth showing are wide:
a showreel, a recording of the web app (the 4.0 library ships none; the 3.20 showreel is in the
archive). A picture that is wider than it is tall would be a
thin strip on a phone, so an app screen shot with one shows a laptop instead. Nothing has to be
set: the shape of the picture decides, for the library's screens and for your own (a wide
picture or recording added under "Add your own" is kept wide). In the UI a wide screen carries
a "laptop" tag, and the script writer is told the shot is the hero at his computer, not on his
phone.

- With `app_screen_hand: true` (the Pixar formats) the images step draws one more picture, once
  per format: the hero seen from behind at a desk, in front of an open laptop with a plain
  green screen (`characters_cache/desk@<format>-<hash>.png`, copied to `runs/<id>/app/desk.png`).
  The assemble step puts the real picture or recording on the green, so the back of his head
  stays in front of it. It is only drawn when the script shows a wide screen.
- Without it, or when the drawn laptop has no clean green screen (seen from the side, too
  small), the shot uses a plain laptop drawn by VidGen on the previous shot, blurred.
- The label of the shot goes under the laptop, as it goes under the phone.

`laptop_desk.py` holds the desk picture's prompt; finding the screen is shared with the
hand-held phone (`phone_hand.py`).

The shipped recordings were made from the app's web build one frame at a time on a stepped
clock, so they are smooth at 30 frames a second whatever the machine. The mascot's own
animations and the chest lid play in them too (the 3.20 set showed those as stills). They are
browser captures of the real app, not recordings from a phone.

The whole set is generated from the Iro footage library (made in the Iro app repo with
`scripts/capture-lab`):

```bash
python tools/iro_footage/import_footage.py /path/to/iro-4.0-content            # screens + demo videos
python tools/iro_footage/import_footage.py /path/to/iro-4.0-content --check    # only say what would change
```

`tools/iro_footage/screens.yaml` says which clip, which frame and which seconds become each
screen, and holds the `title`, `group` and `shows` text; the helper writes `library.yaml` from
it. It also copies the edited app demos and a few long single takes into `assets/demos/` (as
`iro4-<name>.mp4`) for UGC videos. File names in `assets/screens/` stay the same from one app
version to the next, because formats and saved scripts refer to them.

To change one screen by hand, replace a picture in `assets/screens/` (860 x 1864 JPEG works
well) or edit `library.yaml`: `file`, `title`, `shows`, `group`. A format's own `app_screens`
list still works and comes first in the prompt with its own wording; the library follows.

### Voices

A speaker with a voice id in `voices:` (config.local.yaml), or a library character with its own
voice, always uses it. Anyone else, usually the people a format invents for one video, is
**cast automatically** from the voices in your ElevenLabs account: same gender, close in age
(both read from the character's description, "a 31 year old woman with ..."), and a different
voice for each person in the video. Casting happens right after the script is written, so the
run page's **Voices** panel shows who got which voice before anything is spoken; there you can
play a preview, pick another voice for any speaker (the narrator too, for that one video) and
redo the lines already spoken. The choices are saved in the run's `voices.json`.

Reading the voice list is a free ElevenLabs call, cached for an hour. To get more variety, press
**Find more voices** in the Voices panel: it searches the public ElevenLabs voice library
(English voices, most used first) by gender, age and any words you type ("energetic",
"American", "casual"), plays a sample of each, and **Use for marcus** adds the voice to your
ElevenLabs voices and gives it to that speaker in one go. Adding a voice takes one of your
plan's voice slots and costs nothing by itself; if the plan has no slot left, VidGen says so.
You can also add voices on elevenlabs.io yourself and press Refresh. `voice_casting.exclude` in
config lists voice ids never to cast; `voice_casting.enabled: false` turns it off (uncast
speakers then use the default `voice_id`).

### The Claude Code engine

The ten looks from claude-animation-styles (and `style_switch`) can also run on the skill's
own engine: Claude Code writes the story, codes every scene in three.js/canvas and the video
renders on your computer. No image or video model is called; the coding runs on your Claude
login. Pick **Engine: Claude Code** on the create screen, or `--engine claude_code`.

Set it up once: Node.js 20+ (Windows: `winget install OpenJS.NodeJS.LTS`), Claude Code, and
`claude auth login`. `python main.py doctor` checks all three. The first run installs the
template's packages into `cache/code_engine/` (puppeteer downloads its own Chrome, a few
minutes); every run after shares them.

A Claude Code run keeps its work in `runs/<id>/code/` and has four steps:

| step | what happens |
|---|---|
| `story` | Claude Code drafts three stories with `copywriter.md` in `story-drafts.md`, scores each against six tests (a first line that stops a scroll, stakes by line 3, one drawable result from the app, a twist that pays off the start, drawable lines, retellable after one listen), and writes the strongest as `story.json` (one line per beat, a style each) and `story.md` |
| `scenes` | Claude Code rewrites each style file for the story and checks stills (`node render.cjs stills`) |
| `voice` | VidGen reads the lines with ElevenLabs and times the beats to the voice (skipped without a key) |
| `render` | VidGen runs `node render.cjs video`, burns the captions onto `out/video.mp4` and saves `final.mp4` |

"Story only" stops after the story so you can edit the lines in the UI before the scenes are
coded. How Claude Code is run: headless (`claude -p`) in the run's `code/` folder, with the
skill's instructions and the format's prompt copied in so it never needs another folder. Its
environment has no API keys (VidGen removes `ANTHROPIC_API_KEY`, so Claude Code uses your
subscription login, and the fal / Sume / ElevenLabs keys stay with VidGen). It may read and edit
files in that folder and run exactly one command, `node render.cjs stills ...`; anything else
is denied, never prompted. Settings live under `code_engine:` in `config.yaml` (model, turn
limits, timeouts). It counts toward your Claude plan's usage limits; a run that hits one stops
with a message saying so. On Windows and Linux the 3D styles render in software, so a 20 second
video can take several minutes.

**Captions.** The skill's template draws no subtitles, so the render step adds them: the spoken
words, timed to the voice (`voice.json`; without a voice, each beat's line is spread over its
seconds), in the same caption styles as the image pipeline. A caption stays up at most
1.6 seconds when no word follows it. The video's page has the same Captions panel (style, size,
words at a time), and the create screen the same picker. After a change, press **Render again**:
when nothing the picture is drawn from has changed since the last render (the story, the voice,
the style and lib files), the render is kept and only the captions are redone, in seconds. A
video made before captions existed gets them the same way: press the Render step.

### Blender 3D

The **Blender 3D** format runs on the same engine with Blender in place of the three.js
template: Claude Code writes Python that Blender 5.2 runs headless, and every frame is a real 3D
render. It follows the workflow in 0xAnni's "Claude can build stunning 3D models in Blender"
(October 2026): four passes in the order a 3D artist works, each checked before the next.

| pass | switched on | Claude Code judges |
|---|---|---|
| blockout | one clay material, no bevels, a fixed studio rig | silhouette, proportion, pose, framing |
| bevel | bevels (clamped under half the part's thinnest side) and smooth shading | edge highlights, pinched faces |
| material | the scene's own materials, roughness noise, coat | palette, anything that looks like plastic |
| final | the scene's own lights, world, colour look, depth of field | light balance, exposure, framing at the start and end of each move |

Each pass is its own Claude Code session. After every change it runs `python preview.py <beat>
<pass>` (the one command it may run), which renders a small preview into `code/stills/` and
prints a REPORT line with a **census**: defects a render can't show, counted on the meshes as
they render (open, non-manifold or flipped edges, zero-area faces, loose vertices, inside-out
solids), plus the objects outside the frame. The census must read zero before the picture is
judged. A run stopped part way (a usage limit) starts the scenes step again at the pass it
stopped in.

Three looks, picked per beat in the story: **product** (a toy on a photo sweep, key / fill / rim,
70 mm), **diorama** (a cut-away room from above through an orthographic camera, lit by its own
lamps and screens) and **lowpoly** (a faceted world, triangulated and shaded flat, a sun and a
gradient sky). Characters that appear in more than one beat are built once in `cast.py`. The
run's `code/` folder holds `studio.py` (the toolkit), `beat.py` (builds and renders one beat),
`preview.py`, `looks/`, `cast.py`, `scenes/beat_NN.py` and `examples/` (a worked example to read).

The render step renders every frame of every beat with Cycles (1080 x 1920, 24 fps, 48 samples
with the denoiser), joins them, adds the voice and burns the captions. **It wants a graphics
card**: on an NVIDIA card a 20 second video takes roughly 20 to 60 minutes; on a CPU, hours. With
`blender.mode: auto` a computer without a card renders one still per beat and moves it with a
push-in instead. Frames already rendered are kept, so a render that stops picks up where it was,
and a beat whose scene has not changed is not rendered again.

Set up once: install **Blender 5.2 LTS** from blender.org (Windows: `winget install
BlenderFoundation.Blender`). VidGen finds it on PATH or in the usual install folder, or set
`blender.path` in `config.local.yaml`. `python main.py doctor` shows the Blender it found and the
graphics card Cycles will use. Settings live under `blender:` in `config.yaml` (device, `cycles`
or `eevee`, samples, frame rate, turn limits).

The scene files are Python that Blender runs on your computer, the same as any Blender script.
Claude Code writes them; it gets no API keys, and preview.py runs Blender with none either.

### Product launch (HyperFrames)

The **Product launch** format is a third kind on the Claude Code engine: a 15 to 25 second launch
film for Reels, TikTok and X in the style of an Apple keynote cut, made with **HyperFrames**
(HeyGen, Apache-2.0), which renders HTML and GSAP animation to video. No narrator: music carries
it, the words are part of the picture, and the proof moments are your real app screens and
recordings (`app_screens` in `config.local.yaml`), never an invented screen.

| step | what happens |
|---|---|
| `story` | Claude Code drafts three launch stories (6 to 10 beats, at most 5 words on screen per beat, about 30 words in all, the last beat "Search Iro AI"), scores them on the format's six tests and keeps the best |
| `voice` | there is no voice; VidGen picks the music (your default track, or the one on the video's page), finds its beats and moves every beat's end onto the nearest one |
| `scenes` | Claude Code writes one HTML composition per beat (`compositions/beat_NN.html`), picking a shot for each from the launch-shots menu, and checks its work with `npx hyperframes check` and `snapshot` until there are no errors |
| `render` | VidGen runs `hyperframes render` (30 fps, quality "looks") and saves `final.mp4`; a render whose compositions, assets, story and timing have not changed is kept |

VidGen writes the root `index.html` itself from the story, the beat times and the music, so a
beat can never drift off the music. The run's `code/` folder holds `assets/screens/` (your
screenshots and recordings), `assets/brand/app_icon.png`, `assets/cast/` (Iro), `looks/launch.md`,
`examples/`, the HyperFrames docs (`hf-docs/`) and the two reference packs below. Claude Code may
run only `npx hyperframes check | lint | snapshot | timeline | catalog | add`.

Set up once: Node.js 22+. The first run installs HyperFrames (pinned to 0.8.225) and its browser
into `cache/code_engine/hyperframes/`. `python main.py doctor` checks both. HyperFrames' telemetry
is always switched off. A 17 second film renders in under a minute; settings live under
`hyperframes:` in `config.yaml`.

**Reference packs.** `skills/motion-rules/` (copied into every Claude Code run) holds the motion
rules every code format follows (easing, timing, holds, one focal point), adapted from
LottieFiles' motion-design skill (MIT) and claude-motion. `skills/launch-shots/` (product launch runs) is the
shot menu for launch films: shot recipes, sequences, aesthetic rules and music-beat sync, from
video-shotcraft (Apache-2.0; its LICENSE and attribution notes are kept in the folder). They are
techniques, rebuilt in GSAP: never anyone's footage, characters, logo or wording.

### Animated Story (cartoon town)

The **Animated Story** format runs on the same HyperFrames kind: a 20 to 30 second narrated Iro
story ad told by flat cartoon people (bean heads, stick limbs, plum ink outlines) in a colourful
3D town drawn with black ink lines, after the cartoon-3d-short skill from claude-animated-shorts
(mromidev, MIT). Every frame is drawn in code, so no image or video model is called. Steps:
`story` (three drafts scored on the six story tests, written with copywriter.md), `voice`
(ElevenLabs; the beats take the voice's lengths), `scenes` (Claude Code writes each beat as a
canvas scene) and `render` (HyperFrames, then VidGen's captions).

Each scene uses `assets/lib/toon.js` (in `skills/hyperframes-video/template/lib/`), a small toolkit
on three.js (pinned to 0.187.0, installed with HyperFrames): `stage` (sky, fog, a day, golden or
night light), `house`, `street`, `tree`, `lamp`, `clouds`, `screen` (a phone showing a real app
screen), `person` (moods, talking, walking, arm poses, blinks, a boiling line), `iro` (the robot
penguin) and `cameraPath` (glides, cuts, a creeping push-in, impact shakes). Everything is drawn
from the beat's time alone, so any frame renders on its own. The look's rules are in
`looks/toon.md`, a worked scene in `examples/compositions/toon_beat.html`. Rendering in software
takes a few minutes for a 20 second video; a graphics card is much faster.

### Importing a Claude skill as a format

```bash
python main.py import-skill path/to/my-skill            # a folder with SKILL.md, or the SKILL.md itself
python main.py import-skill path/to/my-skill --name drama --premise "She finds a letter"
python main.py import-skill path/to/my-skill --force    # replace formats/<name> if it exists
python main.py import-skill path/to/my-skill --no-dry-run
```

1. Reads SKILL.md (frontmatter and body) and the files it references inside its folder (links,
   `backticked` paths, bare relative paths and folders, followed two levels deep). URLs and paths
   outside the folder are ignored; binary files are listed by name only.
2. One Claude call (`import_skill.model` in `config.yaml`, default `claude-opus-5-5`, with
   structured output) maps the skill onto the format schema, keeping the skill's wording in
   `script_prompt.md` and `shot_rules.md` and choosing example files. If the result does not fit
   the schema, the problems are sent back once for a corrected version. The importer appends
   VidGen's own output section (the JSON shot list the script step validates) to the prompt.
3. Writes `formats/<name>/` with `format.yaml`, the two prompts, `examples/`, and `source/`
   (the original SKILL.md and its referenced files). The name comes from `--name`, else the
   skill's `name`, else the folder. An existing format is never replaced without `--force`,
   and `pixar_arc` is never replaced.
4. Prints what was filled from the skill, what was guessed (`[?]`, including VidGen defaults
   kept and anything the importer adjusted), and what the skill wants that VidGen cannot do
   (`[x]`, for example another aspect ratio, music generation or on-screen graphics).
5. Validates `format.yaml` against the schema, loads the format the way the pipeline does,
   then runs `new --format <name> --dry-run` on a sample premise (one more Claude call) to
   confirm it produces a valid shot list. If that fails, the format is kept for you to edit.

Imported formats are always 9:16 (the image and video models are called at 9:16) and use no
app screenshots. A skill's `{{VARIABLES}}` that VidGen does not fill are written as `<VARIABLES>`.

## Contrast videos

A second kind of video, made a different way: ten seconds, no voice, two ways of doing something
side by side. The one on the left struggles, Iro on the right wins, and the last second and a
half shows `SEARCH IRO AI` under the winner. VidGen draws these itself (Pillow and ffmpeg), so
**no picture, clip or voice model is called and a batch costs nothing**. The idea is volume:
make thirty, post them, see which ones people watch, then make more like those.

```bash
python main.py contrast new                      # the 30 starter scenes, drawn (a few minutes)
python main.py contrast new --write 30 --about "students who use AI for homework"
python main.py contrast new --scenes mine.json --name "My list" --no-tag
python main.py contrast list
python main.py contrast render <batch> --only 3,7    # draw what is missing; --again draws all of it
python main.py contrast vary <batch> --of 3,11 --each 10   # ten more like scenes 3 and 11
python main.py contrast zip <batch>
```

In the web UI it is the **Contrast videos** page in the side bar: make a batch, watch it draw,
play each video, copy its caption, edit or remove a scene, tick the ones that did well and press
**Make more**.

**A scene** is four things:

```json
{"template": "stairs", "left": "WAITING", "right": "STARTING",
 "caption": "nobody feels ready at the start. what are you putting off?"}
```

- `left` is the habit that loses and `right` the one that wins: one to three words, at most 22
  letters, shown in capitals. A label too wide to read on a phone is refused.
- `template` is the little story that plays: `stairs` (one stands at the foot looking up, Iro
  climbs), `blocks` (one keeps nudging a single block, Iro builds a wall), `doors` (one waits at
  a closed door, Iro knocks on door after door until one opens), `score` (one tries once and
  stays low, Iro tries again until the score is 10).
- `caption` is the text for the post, not shown in the video. It is written to the captions file.

The starter scenes are in `assets/contrast_scenes.json`; they are about using AI well and no
caption names the app. Your own file is a list of scenes like the one above, or
`{"scenes": [...]}`. In the web UI you can type them one a line: `WAITING | STARTING | caption`.

**What a batch leaves on disk** (`<output folder>/_contrast/<batch id>/`):

| File | What it is |
| --- | --- |
| `videos/01.mp4` ... | 1080 by 1920, 30 frames a second, H.264 with a silent sound track, so every app takes it and you can put a sound on top when you post |
| `captions.csv`, `captions.txt` | every video's number, labels and caption, for pasting or for a scheduler |
| `first_second.jpg` | one frame from the first second of every video, side by side. If a label is cut off or a side has nothing on it, you see it here, and that video's tile carries a note |
| `batch.json` | the scenes and which videos are made |

Only two things cost money, a few cents each, and both are one request to Claude: `--write`
(Claude writes the scenes for the audience you describe) and `vary` (Claude writes variations of
the scenes you name: the same contrast in new words, for another everyday situation). Drawing is
always free and several videos are drawn at once (`--workers`, at most six).

The words at the end are a setting of the batch: `--tag "FOLLOW FOR MORE"` for your own,
`--no-tag` for none. Changing them in the web UI draws the batch again.

## Choice stories

A third kind of video: a narrated serial where **the viewer is the hero**. It is told in the second
person ("Imagine you wake up at 3 a.m. to a knock on your window"), every episode ends on a choice
between two things to do, the comments vote, and the next episode opens with what they chose. The
pictures are stick figures in dark flat rooms with one source of light, drawn by VidGen itself
(Pillow and ffmpeg): **no picture or clip model is called**.

```bash
python main.py story starters                         # the stories that ship
python main.py story new --starter the_knock          # its first episode is written: no Claude request
python main.py story new --premise "Every light in the city goes out at once." --name "Lights out"
python main.py story list                             # your series, and the vote each waits on
python main.py story next <series> --choice b         # the comments chose b: write and make the next episode
python main.py story render <series> --episode 2 --again
```

In the web UI it is the **Choice stories** page in the side bar: start a series, watch the episode
being made, play it, copy its caption, edit its lines, and when the votes are in press the choice
that won.

**What costs money.** Drawing is free and takes about two minutes for a 35 second episode. Claude
writes each episode in one request (a few cents); a starter's first episode is already written.
The narrator is ElevenLabs, about 500 characters an episode, and is read once: making the video
again with the same words and voice reuses it. With no `ELEVENLABS_API_KEY` the video is made
without a narrator and the words on screen keep an even pace.

**The series loop.**

1. Post episode 1. It ends on a card with the two choices and `COMMENT YOUR CHOICE`.
2. When the votes are in, tell VidGen which won (`--choice a` or the button on the page).
3. Claude gets the story so far, every earlier vote, and the choice that won, and writes the next
   episode. Its first line names the choice ("You chose to hide") and the first shots show what it
   cost. The video opens with `PART 2 · YOU VOTED` and the winning word.

**Iro in the story.** By default Iro is the hero's small glowing companion: it stands at their side
in the picture and once an episode it notices something useful, never the answer. `--no-iro` (or
the box on the page) makes a story without it. The words after the last line (`SEARCH IRO AI`) are
a setting of the series: `--tag "FOLLOW FOR PART 2"`, `--no-tag`.

**What keeps people watching.** Three things borrowed from the pages that do this well:

- **The corner display.** `"hud": {"day": "DAY 1", "time": "3:07 AM", "battery": 41}` puts the day, the
  clock and the hero's phone battery in the corner of every shot. A shot can move the clock
  (`"time": "3:09 AM"`) or drain the battery (`"battery": 38`, it counts down during that shot and
  turns red when it is low). A later episode starts where the last one ended.
- **A fact card.** One shot, never the last, can carry `"fact": "AI can copy a voice from a few
  seconds of recorded speech."` It is shown on a card marked REAL FACT and not read aloud. Claude
  is told to write only what it is sure of, but it is shown to viewers as true: **check it before
  you post**. The page shows it under the script.
- **No dead air.** Silences in the narration are cut down before the video is made: 0.24 seconds
  between words, 0.45 after a sentence, a tenth of a second before the first word.

**An episode's script** is JSON you can edit (on the page, or `episode.json`):

```json
{"title": "The knock", "question": "Do you open the door, or hide?", "a": "OPEN", "b": "HIDE",
 "recap": "what is true now, for whoever writes the next episode",
 "caption": "you live on the fourth floor. what would you do?",
 "hud": {"day": "DAY 1", "time": "3:07 AM", "battery": 41},
 "shots": [
  {"say": "Imagine you wake up at three a.m. to a knock on your window.",
   "set": "bedroom", "light": "moon", "you": {"pose": "lie", "at": "bed"},
   "event": "knock", "target": "window", "banner": "3:07 AM"},
  {"say": "But your mom is asleep down the hall.", "set": "hallway", "light": "dark", "you": null,
   "them": {"kind": "shadow", "at": "door", "eyes": "green"}, "event": "eyes"}
 ]}
```

| A shot says | It may be |
| --- | --- |
| `set` | bedroom, hallway, living_room, stairwell, basement, street, forest, office, rooftop, elevator |
| `light` | lamp, moon, flashlight, red, green, flicker, dark, dawn |
| `you`, `them` pose | stand, walk, run, crouch, sit, lie, reach, hands_up, hide, phone, point, knock, listen, wave, fall |
| `them.kind` | shadow (tall, dark, lit eyes), crowd (`count` 2 to 6), stranger (grey, in a hat), friend (blue) |
| `at`, `to` | far_left, left, center, right, far_right, off_left, off_right, door, window, a number from 0 to 1, and a set's own places (bed, couch, desk...) |
| `event` | knock, door_open, door_close, lights_out, lights_on, eyes, phone_ring, shake, heartbeat (each has its own sound) |
| `camera` | push (the default), still, pull, shake |

An episode has 5 to 14 shots, a line of at most 24 words per shot, and two choices of one or two
short words. The script is checked before anything is drawn, and the message names the shot.

**What an episode leaves on disk** (`<output folder>/_stories/<series id>/ep01/`): `final.mp4`
(1080 by 1920, 30 frames a second, the narrator over a low drone and the event sounds),
`cover.jpg`, `caption.txt`, `episode.json`, and `voice.mp3` with the time of every word.

The sound bed (drone, knocks, heartbeat, door) is made here from sine waves and noise; nothing is
downloaded.

## Iro explains

A fourth kind of video: a short lesson. Iro stands at the bottom of the screen and says every word
in a speech bubble, three words at a time. Above him a giant title lands, then one card per point
builds as he talks: a weak prompt typed out beside a strong one, a checklist ticked as each thing
is said, a rule with a stamp. Every point leaves a note beside him, so by the end the page holds
the whole lesson. It is drawn by VidGen itself (Pillow and ffmpeg): **no picture or clip model is
called**.

```bash
python main.py explain starters                          # the lessons that ship
python main.py explain new --starter the_missing_line    # written already: no Claude request
python main.py explain new --topic "Why AI makes things up, and how to catch it" --must "ask for sources"
python main.py explain list
python main.py explain render <lesson> --again
```

In the web UI it is the **Iro explains** page in the side bar: pick a lesson or type a topic, watch
it being made, play it, copy the caption, download the cover, edit the words, or have Claude write
it again.

**What costs money.** Drawing is free and takes about half a minute for a 38 second lesson. Claude
writes a lesson from a topic in one request (a few cents); the three starters are already written.
The voice is ElevenLabs, about 550 characters a lesson, read once and reused while the words and
the voice stay the same. With no `ELEVENLABS_API_KEY` the video has no voice and the words keep an
even pace. Long silences in the reading are cut down the same way as in Choice stories.

**A lesson** is a hook, two to five points and a close, 70 to 135 words in all (about 30 to 50
seconds). It is JSON you can edit (on the page, or `lesson.json`):

```json
{"title": "The missing line", "caption": "the one line most prompts are missing. do you add it?",
 "hook": {"say": "Your prompts are missing one line, and it is why the answers feel generic.",
          "kicker": "YOUR PROMPTS HAVE", "title": "ONE MISSING LINE", "stamp": "FIX THIS"},
 "points": [
  {"label": "THE PROBLEM", "title": "IT HAS TO GUESS", "accent": "GUESS", "note": "NO READER = GENERIC",
   "say": "When you do not say who it is for, the AI writes for nobody.",
   "card": {"type": "compare", "bad": "write a post about my bakery",
            "good": "write a post about my bakery for parents planning a birthday"}}
 ],
 "close": {"say": "One line, every time. Search Iro AI.", "title": "SAY WHO IT IS FOR"}}
```

| A point's card | It shows |
| --- | --- |
| `compare` | a weak version typed out and crossed, then a strong one typed out and ticked: `bad`, `good` (and `bad_label`, `good_label`) |
| `list` | two to four things, each ticked at the moment Iro says it: `items` |
| `type` | one prompt typed into a chat box and sent: `text` (and `label`) |
| `rule` | one sentence in big letters with a stamp: `text` (and `stamp`) |
| `steps` | two to four single words in a row, lit one by one: `items` |
| `number` | a number that counts up: `value`, `label` (and `suffix`). For a number that is part of the lesson, never a statistic |

The lesson is checked before anything is drawn, and the message names the part. Claude is told to
write no statistics and name no product, but a lesson is shown to viewers as true: **read it
before you post**.

**What a lesson leaves on disk** (`<output folder>/_lessons/<lesson id>/`): `final.mp4` (1080 by
1920, 30 frames a second, the voice over small sounds on every reveal), `cover.jpg` (the hook's
title with Iro under it), `caption.txt`, `lesson.json`, and `voice.mp3` with the time of every word.

## Iro teaches (penguin)

The finthe.penguin format with the Iro 4.0 penguin: a flat blue page, Iro in the middle with one
simple prop above him, and big white caption words landing one at a time while the voice reads.
Nothing moves but the words, so a video costs one ElevenLabs request and nothing else.

A video is one JSON file in `assets/penguin_videos/`: a list of scenes, each with what the voice
says, Iro's pose and a prop. Copy `get_good_at_ai.json` and change the words.

```
python main.py penguin starters                       # the videos in assets/penguin_videos/
python main.py penguin render get_good_at_ai          # stills, voice, captions, final.mp4
python main.py penguin render my_video.json           # any JSON file works too
python main.py penguin render get_good_at_ai --stills-only
python main.py penguin render get_good_at_ai --no-voice           # silent preview, even pace
python main.py penguin render get_good_at_ai --audio my_voice.mp3 # a recording you made yourself
```

The voice: with `elevenlabs` set in `config.local.yaml`, render asks ElevenLabs to read the whole
script once (voice id from the video's `voice_id`, or `--voice`), keeps the time of every word for
the captions, cuts every pause to at most 0.12 s inside a sentence and 0.22 s between sentences,
and plays the voice 1.1x faster (pitch kept; a video can set its own `speed`, 1.0 to 1.25). The narration is kept, so rendering again after changing
only a prop costs nothing. With no key the video is silent and the words keep an even pace;
`--audio` takes an mp3 made on the ElevenLabs site and stretches the captions to its length.

Everything lands in `<output folder>/_penguin/<video id>/`: `final.mp4` (1080 x 1920, 30 fps),
`cover.png`, `stills/NN.png` (clean, no captions), `voiceover.txt`, `caption.txt`, `timing.json`.

A scene:

| field | what it does |
|---|---|
| `say` | what the voice reads (up to 40 words); the captions are these words, four at a time |
| `pose` | `rest`, `wave`, `cheer`, `proud`, `victory`, `down` (the app's share stills) or `notes`, `teach` (wand), `read` (book), `laptop`, `think`, `surprised`, `talk`, `encourage` (rendered from the app's rig by `tools/iro_poses/render.js`) |
| `prop` | `{"type": "circles", "items": ["chatgpt", "claude", "gemini"]}` logos (or words) in round stickers; `chips` word labels; `phone` an Iro 4.0 screen (`screen`, optional `badge`); `drafts` paper sheets (`items`, `pick`); `thought` a thought cloud (`text`); `calendar` (`text`, `label`); `image` any picture (`path`); `none` |
| `layout` | `"cover"` for the title card: `title`, `subtitle`, `list` (a numbered list beside Iro) |
| `captions` | `false` to show no caption words on this scene (the cover) |
| `step` | which list line this scene fills in (default: its place after the cover) |

When the cover has a `list`, the list stays on screen for the whole video (finthe's "in 6 steps" look): the
cover shows only the numbers, each step's scene fills in its line, the prop sits across the page under the
captions, and Iro stands bottom right. Set `"list_spine": false` on the video for the old layout (whole list
on the cover, prop above a centred Iro).

Iro's name is read "eye-roh": the voice gets `Eye-roh`, the captions keep `Iro`. Add other words the
voice says wrong with `"pronounce": {"word": "how to say it"}` on the video.

The video also takes `rank` (Iro's medal: bronze up to iridescent), `background` and `caption` (the
post caption). Iro is the Iro 4.0 mascot from `assets/mascot-4.0/`, used as the files are; props
are separate stickers beside him and never change him. Logos live in `assets/logos/`.

## Local web UI and HTTP API

```bash
python main.py ui                 # http://127.0.0.1:8765/, opens your browser
python main.py ui --port 9000 --no-browser
```

The interface is light by default; "Dark mode" at the foot of the sidebar switches it, and the
choice is remembered in that browser. Its typeface (Inter) ships with VidGen, so it looks the
same on every computer.

A FastAPI server on **127.0.0.1 only** (it holds your API keys; nothing else on the network
can reach it). It calls the same functions as the CLI (`commands.py`), so runs made in the UI
and in the terminal are the same runs in the same output folder. Interactive API docs are at
`/api/docs`.

While a job runs, a progress bar on the run's page shows what it is doing ("Drawing images, 12
of 29"), which step of how many, an overall percentage and the time so far. The same bar, in
small, sits in the job bar at the bottom and under the run in the sidebar. The steps report it
through `progress.py`; `GET /api/jobs` returns it as `progress` on the running job.

The editor (`ui/`: `index.html`, `app.css`, `app.js`; plain HTML/CSS/JS, no build step) has:

- **Sidebar**: New video, Characters, App screens (the screenshot library, see App screens),
  and every run with its format and state (video ready, script only, in progress, running,
  last job failed).
- **Studio** (New video): the formats grouped by kind (Pixar stories, People talking, Animated
  looks, Letters and songs) with a search box. Each card shows its cover, description, length
  and an "about $X a video" estimate from the format's own limits. Pick one to open its create
  screen: a ready-made story to pick (when the format has any) or your own premise, output
  (full video or script only), the app screens to show, provider, and
  the Generate button with the cost, which stays in view as you scroll. Beside it, "How this video goes": length, shots, clips,
  cast, the beats in order, and the reference videos the format is modelled on. Setup problems
  from `doctor` show in one line on top; open Details for the list.
- **Run**: one bright button top right is always the next thing to do ("Make the images",
  "Record the voices", then "Download video"). Under it, the numbered steps with their progress
  (click any step to run it again). Two tabs:
  - **Shots**: the cast sheets and a 9:16 card per shot (keyframe; the clip plays silently on
    hover; the play button plays the clip once with its sound as the video will have it; the
    speaker button plays the line alone; Reroll / Image / Voice; the star to use it as the
    format's cover).
    Select several shots and **Reroll** gives all of them a new picture and a new clip in
    one job (made side by side, not one after another), or redo just their images, video or
    voice.
  - **Script and editing**: every shot as a row with its picture, speaker, caption and line
    (the two arrows under a row's picture move the shot one place earlier or later; its
    picture, clip and voice move with it and nothing is generated; the bin beside them removes
    the shot, with its picture, clip and voice, after asking)
    (an app screen row has a Change screen button).
    Between any two rows, **Add a shot here** opens a short form: a scene shot (who is in it,
    what we see, how it moves, an optional line and who says it), text messages on the phone,
    or a time card. VidGen writes the shot from the answers (`shot_new.py`): the cast's
    descriptions word for word, the place carried over from the shot before when it continues
    that scene, and nobody called by name in the picture prompt. The later shots keep their
    pictures, clips and voices under their new numbers. The new shot has no picture yet;
    "Make its picture" draws just that one.
    A script you edit may go past the format's shot and word counts, which are targets for
    whoever writes it. What makes the format (its time card, its progress shots, its montage,
    the lines that come back) still has to hold, and the error says which.
    "Picture, motion and sound" under a row opens the rest (scene description, motion, sound
    effect, progress number, time-card text). Save with the button or Ctrl+S (Cmd+S on a Mac);
    it validates and offers to redo only what changed. A dot on the tab means unsaved edits.
  **Delete** in the header (and the bin beside each video in the sidebar) removes a video and
  everything made for it, after asking. It cannot be undone, and it is refused while a job is
  working on that video.
  The right column holds the final video with Download, the caption style, the voices and the
  cost so far. A run made with the Claude Code engine has the same header and steps (Story,
  Scenes, Voice, Render), its stills, and the story editor in the right column.
- **Jobs drawer**: the live log of the running job, the queue, and recent jobs with the error
  line of any that failed.
  The log is shown as a list, not as terminal text: a heading for each step ("Putting the
  video together"), a row for each shot, warnings and errors picked out in colour, and the
  cost as a small table. **Copy log** gives the lines exactly as the steps printed them.

Every paid action asks first with an estimate (keyframes × image price, clips × clip length ×
price per second, voice characters × price), using the prices in `config.yaml` (served by
`/api/config`).
Dry runs, Assemble and Recast make no paid calls and do not ask. Buttons on a run are disabled
while it has a queued or running job, and the run refreshes (with fresh media) when a job ends.

Commands run as **jobs**, one at a time on a background thread; the rest wait in a queue. Each
job has an id, the run it belongs to, an action (`new`, `step`, `reroll`, `recast`), a status
(`queued`, `running`, `done`, `failed`), start and finish times, and its log: everything the
pipeline prints while it runs. Job history is kept in `jobs.json` in the output folder; a job
that was running or queued when the server stopped is marked failed on the next start.

| endpoint | does |
|---|---|
| `GET /api/formats` | installed formats, descriptions, beats, cast |
| `GET /api/config` | default providers, available providers, which keys are set (never their values), locked cast |
| `GET /api/doctor` | the `doctor` checks as JSON |
| `POST /api/runs` `{premise, format, provider, dry_run}` | creates the run and queues `new`; returns `job_id` and `run_id` |
| `GET /api/runs` | every run: premise, format, created, status per step, final video, estimated cost |
| `GET /api/runs/{run_id}` | the script, per-shot image / clip / audio URLs and word timings, step status, cost rows |
| `POST /api/runs/{run_id}/step` `{step, only, provider}` | reruns one step (`only`: shot numbers, for images / video / voice) |
| `POST /api/runs/{run_id}/reroll` `{shot, provider}` | new image + clip for one shot |
| `POST /api/runs/{run_id}/finish` `{provider}` | every step after the script that still has work, as one job: missing pictures, clips and lines, then the cut. What exists is kept (the "Finish the video" button) |
| `GET /api/music` | your tracks, the levels' ranges and the music new videos start with |
| `POST /api/music` `{title, filename, file}` | add a track (`file` is a data: URL of a sound file, or of a video whose sound is used) |
| `DELETE /api/music/{name}` | remove a track |
| `PUT /api/music/default` `{music}` | the music and levels new videos start with (`null` = none) |
| `PUT /api/runs/{run_id}/music` `{track, level, loud, voices, speed, start}` | this video's track and levels |
| `POST /api/runs/{run_id}/remix` | mix the sound again on the picture the video already has (a job; no API calls) |
| `PUT /api/runs/{run_id}/shots/{n}/clip-voice` `{on}` | mark (or unmark) a spoken shot as "its clip says the line": the voice step then takes the line from the clip whatever the word finder heard |
| `POST /api/runs/{run_id}/reroll-many` `{shots, provider}` | the same for several shots as one job: their pictures, then their clips (and, with clip sound, their lines) |
| `POST /api/runs/{run_id}/review` `{what, shots, again, fix}` | the self-review as a job: `all`, `pictures`, `clips` or `final`; `fix` also makes what it flags again |
| `POST /api/runs/{run_id}/review/fix` `{shots, what}` | make these shots' pictures (`picture`) or clips (`clip`) again with the reviewer's fix, then check them again |
| `POST /api/runs/{run_id}/review/ignore` `{n, what, ignored}` | set a flag aside (or bring it back) |
| `PUT /api/runs/{run_id}/review-settings` `{on, auto_fix}` | check this video's shots as they are made, and make what it flags again |
| `POST /api/runs/{run_id}/clip-start` `{n, start}` | use a shot's clip from this second (0 = from its start) |
| `POST /api/runs/{run_id}/recast` | recast |
| `DELETE /api/runs/{run_id}` | deletes the video's folder (409 while a job is working on it, or while one of its files is open in another program: nothing is half deleted) |
| `POST /api/runs/{run_id}/shots` `{after, shot}` | adds a shot after shot `after` (0 = first); `shot` is the form's answers, `{kind: scene / texts / card, ...}`. 422 with the reason when an answer is missing or the format's rules refuse it |
| `DELETE /api/runs/{run_id}/shots/{n}` | removes shot `n` with its files; the later shots move up |
| `PUT /api/runs/{run_id}/script` | saves an edited script.json after validating it with the run's format (422 with the errors otherwise; 409 while a job is working on that run) |
| `GET /api/contrast`, `POST /api/contrast` | the Contrast batches; a new one (`{"source": "starter" \| "write" \| "scenes", "name", "count", "about", "scenes", "end_tag", "render"}`). Drawing and writing run as jobs with `params.batch` |
| `GET /api/contrast/{id}`, `DELETE /api/contrast/{id}` | one batch: its scenes, which videos are made, the job it is busy with; delete it |
| `POST /api/contrast/{id}/render` | draw what is missing (`{"only": [3, 7], "again": false}`) |
| `POST /api/contrast/{id}/vary` | Claude writes more scenes like the ones named (`{"of": [3, 11], "each": 10, "render": true}`) |
| `PUT /api/contrast/{id}/scenes/{n}`, `DELETE .../scenes/{n}` | edit a scene (`template`, `left`, `right`, `caption`) or take it out |
| `PUT /api/contrast/{id}/tag`, `GET /api/contrast/{id}/zip` | the words at the end; every finished video and the captions in one zip |
| `GET /api/stories`, `POST /api/stories` | the Choice story series and the starters; a new series (`{"starter" \| "premise" \| "script", "name", "iro", "end_tag", "voice_id", "render"}`). Writing and video making run as jobs with `params.series` |
| `GET /api/stories/{id}`, `PUT /api/stories/{id}`, `DELETE /api/stories/{id}` | one series with its episodes; change its name, end words, narrator or Iro; delete it |
| `POST /api/stories/{id}/next` `{choice, script, render}` | the next episode from the choice that won (`a` or `b`): Claude writes it, or you send its script |
| `POST /api/stories/{id}/render` `{episode, again, voice}` | make an episode's video (the newest by default) |
| `PUT /api/stories/{id}/episodes/{n}` `{script}`, `DELETE /api/stories/{id}/episodes/last` | save an edited script (400 with the reasons if it cannot be drawn); take the newest episode out |
| `GET /api/lessons`, `POST /api/lessons` | the Iro explains lessons and the starters; a new lesson (`{"starter" \| "topic" \| "script", "must", "name", "end_tag", "voice_id", "render"}`). Writing and video making run as jobs with `params.lesson` |
| `GET /api/lessons/{id}`, `PUT /api/lessons/{id}`, `DELETE /api/lessons/{id}` | one lesson with its script and video; change its name, end words or voice; delete it |
| `PUT /api/lessons/{id}/script` `{script}` | save an edited lesson (422 with the reasons if it cannot be drawn) |
| `POST /api/lessons/{id}/write` `{topic, must, render}`, `POST /api/lessons/{id}/render` `{again, voice}` | Claude writes the lesson again from its topic; make its video |
| `GET /api/jobs`, `GET /api/jobs/{id}?since=N` | job status and log (from line N) |
| `GET /api/jobs/{id}/stream` | Server-Sent Events: `log` events (one per line, `id` = line number, resumable with `Last-Event-ID`) and `status` events; ends when the job does |
| `GET /files/<run_id>/...` | images, clips, audio, captions, final.mp4 from the output folder (supports Range for video seeking) |

`provider` is `"fal"`, `"sume"` or `{"images": "...", "video": "..."}` and applies to that job
only; leave it out to use the configured providers. Writes must be JSON
(`content-type: application/json`), requests must use the `127.0.0.1` / `localhost` host name,
and requests from other web pages are refused, so a website you visit cannot drive the server.
`/files` only serves media and text files inside the output folder.

## Run layout

```
runs/<run_id>/
  premise.txt           the premise as given
  run.json              run metadata, including the format it was made with
  script.json           output of the script step
  characters/<id>.png   reference sheet per character
  shots/<n>.png         keyframe per shot
  shots/<n>.mp4         clip, only for shots with animate: true
  audio/<n>.mp3         voice-over per spoken shot
  audio/<n>.json        per-word timings for that clip
  app/                  the hand holding the phone, previews, the drawn chat screens of texts shots
  build/                intermediate clips, captions.ass, sfx.wav + sfx.json, the pre-outro mix
  build/timeline.json   where each shot sits in the cut and which part of its clip it uses
  final.mp4             the finished short
  qa_report.json        the self-review's verdicts, when it ran (review/ holds the strips it looked at)
characters_cache/<id>.png   generated sheets for locked characters, reused by every run
characters_cache/<id>.txt   the description each sheet was drawn from
```

`<run_id>` is a timestamp plus a slug of the premise.

## Configuration (`config.yaml`)

| key                  | purpose                                                       |
|----------------------|---------------------------------------------------------------|
| `voice_id`           | default ElevenLabs voice                                       |
| `script.model`       | Claude model for the script step (`claude-sonnet-5-5`)         |
| `script.max_tokens`  | cap on one script reply, the model's thinking included (64000) |
| `script.effort`      | how hard the model thinks: `low` to `max`; empty = its default |
| `characters_cache_dir` | where generated locked-character sheets are cached           |
| `fal.image_model`    | text-to-image endpoint (`fal-ai/nano-banana`)                  |
| `fal.image_edit_model` | reference-image endpoint (`fal-ai/nano-banana/edit`)         |
| `fal.video_model`    | image-to-video endpoint (`bytedance/seedance-2.0/fast/image-to-video`) |
| `fal.video_resolution` / `fal.video_audio` | clip size (480p or 720p, default 480p), audio (off); clip length is the format's `clip_seconds` |
| `fal.image_cost` | USD per image for the printed estimates |
| `fal.video_cost_per_second` | USD per second of video, keyed by resolution; the active one is used |
| `providers.images` / `providers.video` | `sume` (default) or `fal`, chosen separately |
| `sume.*`             | Sume models, settings, prices, `max_concurrent` and retry/poll limits |
| `voices`             | speaker id to ElevenLabs voice id; empty entries fall back to `voice_id` |
| `elevenlabs.model_id` / `output_format` / `cost_per_1k_chars` | TTS model, audio format, rate for the estimate |
| `music_path`         | music bed under the whole cut; empty = none (add it on-platform) |
| `outro_path`         | clip appended after the last shot; empty = none |
| `assemble.music_volume` | level of the music bed under the voice                     |
| `sfx.source` / `sfx.volume` | where sound effects come from (`auto`, `elevenlabs`, `builtin`) and how loud they are together |

Set by the format (`formats/<name>/format.yaml`), overridable in `config.local.yaml`:

| format key           | becomes                                                        |
|----------------------|---------------------------------------------------------------|
| `style`              | style line prepended word-for-word to every `image_prompt`     |
| `max_animated_shots` | cap on shots marked `animate: true` (when `animate_all` is off) |
| `extends`            | another format to start from; this file then lists only what differs |
| `animate_all`        | `true`: every drawn shot becomes a video clip (set by the format; Pixar Arc: on) |
| `sfx`                | `true`: sound effects under the cut (set by the format; Pixar Arc: on). `sfx: false` or `sfx: {enabled: true}` in `config.local.yaml` decides for every format |
| `clip_sound`         | clips made with their own sound, lines taken from them (see Clip sound). Off unless switched on per video or in `config.local.yaml` |
| `assemble.caption_style` | caption style for new videos (see Caption styles); empty = the format's own |
| `app_screens`        | a format's own app screenshots (`path`, `shows`); every format also gets the whole library (see App screens) |
| `locked_characters` (with `cast: locked`) | recurring cast: `id`, `role`, `description`, `image_path` |
| `resolution`, `fps`  | `assemble.width` / `height` / `fps`                            |
| `clip_seconds`       | `fal.video_seconds` and `sume.video_seconds`                   |
| `captions.*`         | `assemble.caption_*` (font, size, y, max_words, colours, outline, blur, pop) and `assemble.card_fade_ms` |
| `grade.*`            | `assemble.saturation`, `assemble.colorbalance`                 |
| `timing.*`           | `assemble.*` shot lengths and zooms                            |
| `rules`              | what the script validator enforces                             |

## The script step

`steps/script.py` sends the premise to the Claude Messages API with a system prompt that
demands JSON only. The response is stripped of any code fences, parsed and validated against
this schema:

```json
{
  "characters": [{"id": "marcus", "description": "one locked sentence, reused word for word"}],
  "shots": [{
    "n": 1,
    "characters": ["marcus"],
    "image_prompt": "<style line>, <scene>",
    "motion_prompt": "...",
    "vo_line": "...",
    "speaker": "narrator | <character id>",
    "caption": "1-2 WORDS IN CAPS or empty",
    "animate": true
  }]
}
```

### Ready-made scripts

A format can ship scripts that are already written, shot by shot. A run made from one skips
the script step: Claude is not called, the script costs nothing, and you get the same video
every time apart from what the image and video models draw.

```bash
python main.py ready                                        # what is there, with the command for each
python main.py new --format pixar_steps --ready the_cactus  # make the video
python main.py new --format pixar_steps --ready the_cactus --dry-run   # only write script.json, to read or edit first
```

In the UI the create screen shows them in a **Story** card above the premise. Pick one and
the premise fills in; pick "Write my own" to go back to Claude writing it.

| Format          | Script           | Story                                                                    |
| --------------- | ---------------- | ------------------------------------------------------------------------ |
| `pixar_arc`     | `the_livestream` | called an idiot and fired on the company's live stream; thirty days later the stream opens with him |
| `pixar_mirror`  | `the_standup`    | laughed at in the Monday meeting; six months later they bring him coffee |
| `pixar_mirror`  | `two_minute_fix` | sent to another table in a coffee shop; later she slides him the laptop   |
| `pixar_mirror`  | `the_wingman`    | she makes him her wingman at a party; later he makes her his              |
| `pixar_revenge` | `the_fountain`   | she says no at the fountain; two years later his car pulls up beside theirs |
| `pixar_ladder`  | `the_cafe`       | his cafe is dead; the app he builds for it fills the room                |
| `pixar_steps`   | `the_cactus`     | four steps to a first client, and the line he used is the last step      |
| `side_by_side`  | `works_harder`   | two coffee shops; one works harder, one learns AI; day 1 to year 1 |
| `two_rooms`     | `the_layoff`     | same job, same salary; one scrolls, one learns AI skills; then both are laid off |
| `open_world_heist` | `the_big_score` | a masked crew robs a bank in daylight; the leader walks past the gold and takes the phone |
| `portal_lab` | `the_brain_helmet` | Doc's AI helmet blows up on Gus's head, so he tosses him the app he actually uses |

After the run is made it is an ordinary run: edit lines, swap app screens, redo shots and
recast voices on the run page as usual. App screens cannot be pinned on a ready-made script
(it already says which ones it shows), and the Claude Code engine does not use them.

To write your own, add `formats/<format>/scripts/<name>.json`:

```json
{
  "title": "The Monday meeting",
  "premise": "One or two sentences. Saved as the run's premise.",
  "shots": [
    {
      "characters": ["tyler"],
      "image_prompt": "close shot, chest up, a glass-walled meeting room, {tyler}, in a navy waistcoat, leaning back with a lazy smirk. Vertical composition, no text anywhere in the image.",
      "motion_prompt": "Tyler waves his hand without looking up, his mouth moving as he drawls the line. Slow push-in on his smirk.",
      "vo_line": "That's cute, Marcus.",
      "speaker": "tyler"
    },
    { "app_screen": "assets/screens/learn.jpg", "label": "OPENS IRO" }
  ]
}
```

It is the script schema above with three shortcuts. Leave the style line off `image_prompt`;
it is put in front. Write `{tyler}` (a locked character's id in braces) where the character's
description goes, and the format's own wording is filled in, so recasting a role does not
break the script. Leave out `n`, the top `characters` list and any field that would be empty.
The name is lower case letters, digits and underscores.

The built script goes through the same check as one Claude wrote, so a script that breaks the
format's rules (too few shots, too many words, a line that does not come back) is refused with
the reason, and `python main.py ready` only lists files it can read.

**When a ready-made script is improved later.** A video keeps its own copy of the script it was
made from. If the script in `formats/<format>/scripts/` changes afterwards (a shot rewritten,
one added, one taken out), the video's page says so and offers **Update this video**: the video
gets the script as it is now, and every shot whose picture is described the same way keeps its
picture, clip and line under its new number (`ready_update.py`). A shot with the same picture
and a new movement or line keeps the picture and has its clip made again. Nothing is generated
by the update; **Finish the video** then makes what is new and shows the cost first. Changes
made to the video's script by hand are replaced by the script's own version. Over HTTP:
`POST /api/runs/{run_id}/update-script`; `GET /api/runs/{run_id}` carries `script_update` (what
an update would change) or null.

### Story formula

Every script follows the same 10 beats in order: loss + diss (with a quoted insult),
rock bottom, mentor (Iro appears and the hero opens the Iro AI app), the bet, grind with a
climbing counter (streak days and Bronze/Silver/Gold/Diamond rank, at least one failure first),
overshoot win, flex, the ex returns, reversal ("i'm good", Iro says "that's my boy"), and a
closing CTA shot of the app with the caption `SEARCH IRO AI`.

The hero (marcus), love interest (jess), rival (tyler), mentor (iro), boss and new partner
(sofia, a goth girl who always dresses in black) come from `locked_characters` in `formats/pixar_arc/format.yaml` and are reused by id with their
descriptions copied word for word. Iro's reference image is `assets/iro.png`, the gold mascot
from the Kiro app; `assets/app_icon.png` is the app icon for the CTA shot. Descriptions are physical identity
only; each image prompt adds a scene-fitting outfit (work clothes in setbacks, upgraded clothes in
wins). A character can also have an `outfit:` line in `locked_characters` for a look they keep in
every scene (sofia's all-black goth style). Jess leaves Marcus for Tyler in beat 1, and the insult comes from her or Tyler, never the
boss. Iro is always the penguin mascot.
New characters are only invented for minor roles. Setbacks are cold office light, wins are
golden hour. A real AI tool (Claude or ChatGPT) is named at least once.

### Validation

Rules enforced by the prompt and checked by the validator (the numbers and wording are the
`pixar_arc` format's `rules`):

- 15 to 22 shots, numbered from 1 with no gaps
- every locked character is present and its description matches config exactly
- there is no narrator: every `vo_line` is dialogue spoken by a cast member (marcus, jess, tyler,
  boss, sofia, iro) who is in the shot, and the dialogue tells the story: lines answer each
  other, each beat's key fact is said out loud, and Iro acts as the running commentary. A
  `narrator` speaker fails validation
- at most 2 story shots in a row are silent (`rules.silent_run_max`)
- a shot's `sfx` is a sound name or `none`; anything else is dropped, and so are sounds past the
  fifth (see Sound effects)
- total `vo_line` words across the script is 70 to 120
- the image model never draws the Iro app: a character using a phone is shown with the back
  of the phone toward camera and the screen glow on their face, and an `image_prompt` that
  names "Iro AI", the app's UI, a logo or what a screen shows fails validation (the mascot's
  own name is fine). The closing CTA shot is a back-of-phone shot under `SEARCH IRO AI`
- the real app appears in `app_screen` shots (optional `"app_screen": "assets/screens/lesson.jpg"`
  field): exactly one right after the hero opens the app in the mentor beat and optionally one
  in the grind, using a path from the app screen library (see App screens). An app_screen shot has no
  characters, no `vo_line`, `animate: false`, and is never the first or last shot. If no listed
  screenshot exists, none are asked for
- text messages go on the same phone with a `texts` shot (see Text messages on the phone): at
  most two in a script, no characters, no `vo_line`, never first or last. It sits on top of the
  story shots like the montage, so it does not use up the format's shot count
- a FLEX MONTAGE of 6 to 8 consecutive shots right before the CTA (after the "that's my boy"
  reversal): the hero living the life (luxury car, watch close-up, suit outside a glass tower,
  rooftop at night, holographic AI dashboards with Iro, private jet, beach sunset with sofia,
  ending on a smirk at camera), warm golden or neon-night light, no dialogue. Montage shots
  carry the optional `"montage": true` field and `animate: false`, sit outside the 15-22 story
  shots, and never count toward the word budget. Scripts without montage shots still assemble
- 1 to 3 time-jump card shots (optional `"card": "6 MONTHS LATER"` field) at the natural jumps
  in time; a card shot has no characters, no `vo_line`, `animate: false`, and is never the
  first or last shot. Shots without a `card` field work exactly as before
- the last shot's caption is exactly `SEARCH IRO AI` (not in a format with `closing_shot: false`,
  which ends on its last story shot)
- the style line opens every `image_prompt` (prepended if the model forgets)
- no more than `max_animated_shots` shots are `animate: true`, reserved for shots where motion is the beat;
  with `animate_all` on (the default for this format) every drawn shot is `animate: true` instead
- `speaker` is a known character id (never `narrator`); captions are at most two words (except the CTA)
- dialogue sounds spoken, not written by AI: a `vo_line` with an em dash, a semicolon, "it's not X,
  it's Y", "not just X but Y", filler ("here's the thing", "let that sink in"), fake suspense
  ("plot twist:") or an AI word (unlock, game-changer, next level, ...) fails validation
  (`rules.banned_vo_line` in the format, taken from the viral-video-writing skill's checker)

The prompt also asks for: a hook in shot 1 (open mid-action on the insult or the firing, readable
on mute, an immediate camera move), something new at least every 8 seconds with the strongest
grind moment in the middle, and at most one one-word line. These come from the
viral-video-writing skill in `skills/`.

If the JSON is invalid or fails validation, the errors are sent back to the model and it gets
one retry. The result is saved to `runs/<run_id>/script.json` and printed as a shot table.

## The images step

`steps/images.py` first makes sure every character in `script.json` has a reference sheet at
`runs/<run_id>/characters/<id>.png`. The source is, in order: the `image_path` set in
`locked_characters`, a cached sheet in `characters_cache/`, a sheet already in the run, or a
freshly generated sheet (front, three-quarter and side view on a plain light grey background).
**App screens in a hand.** With `app_screen_hand: true` (Pixar Arc), an app-screen shot shows
the real screenshot on a phone held in the hero's hand, not a bare phone frame. The image model
never draws the app: the images step draws one picture of a hand holding a phone with a plain
green screen (once per format, cached as `characters_cache/hand@<format>-<hash>.png`, copied to
`runs/<id>/app/hand.png`), and the assemble step puts the real screenshot on the green area, so
a thumb over the edge of the screen stays in front. A picture with no clean green screen is
thrown away and tried once more; if that fails too, the shot uses the plain phone frame. To get
the hand on a run made earlier, run its images step again, then assemble. A wide app screen
gets a laptop the same way (`runs/<id>/app/desk.png`, see "Wide screens go on a laptop").

**Scene continuity.** Each picture is drawn from its own text, so three shots of one
conversation can come out with three different outfits and backgrounds. A shot marked
`"same_scene": true` in `script.json` continues the previous shot's scene (same place, same
moment); it is drawn with the scene's first shot as an extra reference image, so the place, the
light and everyone's clothes carry over. A provider takes only so many reference pictures in
one request (`sume.max_reference_images`, 3 for nano-banana on Sume; a request with more is
refused). The character sheets come first. When the scene's first shot and the clothes pictures
do not all fit in what is left, an earlier shot of the scene that has someone of this shot
stands in for the scene's first shot: it shows the place and their clothes in one picture, and
the log says which shot it was. The script step marks these shots itself; scene
starters are drawn first, then the shots that continue them. An app screenshot in between does
not break a scene; a time card or a montage shot does. In the UI the shot shows a "scene" badge,
and "Picture and motion" in the script panel has a checkbox to turn it on or off for a shot
(then redo that shot's image and video). Redoing a scene's first shot prints which shots follow
it, in case they need redoing too.

**Continuity rules for every format.** A reference picture is not enough on its own: what the
words leave open still comes back different from shot to shot (a black suit with a white shirt
in one, a black shirt in the next; two cars swapping sides; the wrong car driving off). So every
format's script writer gets the same four rules after its own prompt (`SCENE_NOTE` in
`steps/script.py`), whatever its `script_prompt.md` says:

- **Clothes**: one phrase straight after the person, every piece and its colour, word for word
  in every shot of the scene; never "the same jacket".
- **Things**: whatever stays in a scene is in its first picture, and every wide shot names it
  again in the same words and says where it stands.
- **People**: each keeps a side of the frame; a shot with three or more says where every one is
  and that nobody else is in the picture.
- **Movement**: starts from what the picture shows, says who or what moves and what stays put,
  and nobody climbs onto something or gets into a car inside a movement.

**The clothes check.** `clothes_drift` in `steps/script.py` reads a script and finds where one
person's clothes are worded two ways inside one scene, or point at another shot ("the same
white jacket"). It costs nothing and calls no model.

- When Claude writes a script with such a place, it is sent back once with the exact shots
  quoted. The second answer is taken as it is: a script is never refused over clothes.
- A video's page shows what is left ("Clothes are worded differently in 2 places", each with
  both wordings) and a button into the script, until the video is finished. Put the words right
  before drawing the pictures; editing the script is free.
- It is advice, not a rule: a ready-made script or one you edited is never stopped by it.

For what words cannot catch (a face that changed, a hand with six fingers), turn on
**Self-review** when you make the video: Claude looks at every picture beside the character
sheets and the scene's first picture before any clip is made.

The picture model copies the scene's first shot closely. A thing that first appears in a later
wide shot of the scene (a second car pulling up) is usually not drawn, so write the scene's
first shot with everything that stays in the scene already in it. And a picture is the first
frame of its clip: the movement starts from what the picture shows (he steps out of the car;
the car does not arrive again). The three Pixar reel formats tell the script writer both.

**The shape is checked.** A keyframe is asked for at 9:16, but now and then the picture service
returns a square or a landscape picture, and every shot of the scene drawn from it copies that
shape. The clip made from it is not 9:16 either, and the cut crops its sides to fill the screen,
so whatever stood at the edges is gone. Each keyframe is measured as it arrives. One that is not
9:16 is drawn again (up to two more times, with the shape spelled out; each try costs one
picture and the step's cost line counts them). One that is still wrong is kept, with a WARNING
in the log. In the UI such a shot carries a "not 9:16" mark, and the video's page shows a notice
with a button that rerolls all of them, a scene's first shot before the shots that follow it.

New sheets for locked characters are copied into `characters_cache/` for later runs, with a
note (`<id>.txt`) of the look they were drawn from. Change a locked character's description or
`outfit` and their cached sheet is redrawn the next time it is needed (the Cast list in the UI
shows "New look" until then). For a run that already
exists, `python main.py recast <run_id>` applies the new description to it.

Then it generates one 9:16 keyframe per shot at `runs/<run_id>/shots/<n>.png`. Shots with
characters go through the edit endpoint with those characters' sheets attached as references
and a note telling the model which reference is which. Shots with no characters use plain
text-to-image. A running cost estimate is printed at the end.

## The video step

**Length: Short, Standard or Long.** Every format is written for one length (its own, shown
first and picked by default), and the create screen offers the longer ones: Short 15-30 s,
Standard 40-60 s, Long 75-100 s (`--length short|standard|long` on the command line). A longer
video's counts grow with it: shots, spoken words (never faster than about 2.7 words a second),
how many shots move, flashes, app screens, and a montage (by less: it is a burst). The script
writer is told the new numbers and where the time goes: every beat stays, in the same order,
and the extra room goes to the middle of the story (a first try that fails, a setback, more of
the change shown), never to padding. The validator, the cost estimate and the Claude Code story
step all use the same numbers. Shorter than a format was written for is not offered (a Pixar
arc's montage, time card and call to action do not fit in half the shots), a format can narrow
the choice with `lengths: [short, standard]` in its format.yaml (Product Launch stops at
Standard: a film cut to music drags past about 45 seconds), and a ready-made script keeps its
own length. The choice is kept in the video's run.json as "length"; the cost grows with it.

**Video model: Seedance 2.0 Mini, 2.0 Fast, 2.0, 2.5, or Grok Imagine 1.5.** Pick it on the
create screen, switch it for a video on its page (clips already made stay as they are; new and
redone clips use the new one), or `--model mini|fast|standard|2.5|grok` on the command line.
Each has its own price, so the estimates follow the choice. On Sume, per second at 480p / 720p:
Mini $0.035 / $0.076, Fast $0.056 / $0.121, 2.0 $0.070 / $0.151, 2.5 $0.103 / $0.231, Grok
$0.080 / $0.140 (a 4 second clip at 480p: $0.14 / $0.22 / $0.28 / $0.41 / $0.32). **Mini is the
cheap one**: about 37% under Fast, the same family, with sound. **Grok Imagine 1.5 on Sume costs
more than Seedance Fast**, and Sume lists no sound for it: with clip sound on, its clips are made
silent and the lines are spoken by the added voices. (xAI sells a cheaper Grok, 1.5 Lite at
$0.02 a second, only through its own API, which VidGen does not talk to.) Mini and Grok are on
Sume only; with fal making the clips the video step says so before anything is spent. A model
that refuses a field (`aspect_ratio`, `generate_audio`) is asked again without it; a refused
request costs nothing. Neither has been run from here: try one shot first. What is known about quality
(November 2026): on the Artificial Analysis image-to-video board with sound, 2.5 ranks first and
2.0 third, close behind; Fast is not ranked, and vendors say it falls behind most on busy motion.
Nobody has published lip-sync or first-frame likeness numbers for any of them, so try a few
shots before switching a whole video. On fal, 2.5 takes the clip's shape from the keyframe
(already 9:16), so VidGen sends it "auto". The choice is kept in the video's run.json as
"video_model"; with none, the config's `video_model` is used.

**Clip timing: which part of a clip the cut uses.** A clip is 4 seconds; a silent shot is on
screen for less (the format's `min_shot_seconds`, 1.8 s in Pixar Revenge), from the clip's first
frame, so an action late in the clip (a car pulling away) can be cut before it happens. Under
"Picture, motion and sound" in the script editor, "Clip timing" sets where the shot starts in its
clip ("clip_start", seconds) and how long it stays on screen ("seconds"): start at 1.5 and stay 2.5
shows 1.5 to 4.0 s, and past the clip's end its last frame holds. A spoken shot stays up at least
that long; a shot that says its line from its own clip always uses the stretch where the line is
said. Save, then assemble again: nothing is generated.

**Clip quality: 480p or 720p.** Seedance makes a clip at 480p or 720p, and the finished video
is 1080x1920 either way, so a 480p clip is stretched further and looks softer next to reels made
at 720p. 720p costs a little over twice as much per second (Sume: $0.056 against $0.121). The
config's `sume.video_resolution` / `fal.video_resolution` is what every video uses; a video can
choose for itself under **Clip quality** on the create screen (Standard 480p, Sharp 720p;
remembered in that browser, and shown in the box that asks "Generate?") or in the Clip quality
panel on its page. The choice is kept in the video's `run.json` (`"video_resolution"`,
`clip_quality.py`) and is read when a clip is made: clips already made stay as they are until
they are redone, and the panel offers that. Over HTTP: `quality` on `POST /api/runs`,
`PUT /api/runs/{run_id}/clip-quality` `{quality}`, and `clip_quality` on `GET /api/runs/{run_id}`.

**Every shot is a clip (`animate_all`).** A format with `animate_all: true` (Pixar Arc) turns
every drawn shot into a video clip, flex-montage shots included, so nothing in the video is a
still picture with a slow zoom. Only time-jump cards and app screenshots are not clips. It is
the main cost of a video: about 26 clips instead of 8. The script prompt then asks for real
movement in every `motion_prompt`, and a run whose script was written earlier is brought up
to date when its video step next runs. Set `animate_all: false` in the format, or in
`config.local.yaml` for every format, to animate only the key shots (at most
`max_animated_shots`) and keep the rest as stills; `animate_all: true` in `config.local.yaml`
turns it on for every format.

**Mouths move.** When a shot has a line and its speaker is in the picture, the motion prompt
sent to the video model also says who is talking and what they say, so the character's mouth
moves while the line is heard. This is not exact lip-sync (the voice is added at assembly); set
`mouths_move: false` in `config.local.yaml` to send the motion prompt as written.

**A clip the service turns down.** A video service sometimes makes a clip and then refuses its
own result ("the output video may be related to copyright restrictions"). That clip is tried
once more by itself; another take of the same shot usually passes. If it fails again, the step
stops with the service's reason, but a video being made in one go does not lose the rest: the
clips that were made are kept, their lines are still recorded, and the job ends saying which
shot is left. Reroll that shot (a new picture gets a different clip), then press **Finish the
video** on the run's page: whenever more than one step still has work, that is the page's
bright button, and it makes whatever is missing and assembles the video as one job. The
numbered step buttons next to it still run a single step.

**Dropped downloads.** A provider can finish a clip and then drop the connection while the file
is downloaded. Downloads are tried five times, and the file's address is kept next to where it
will be saved (`shots/18.mp4.url`) until it is safely on disk. If every try fails, running the
step again downloads the finished file first and only generates again when that address no
longer works, so a clip you paid for is not made twice.

`steps/video.py` turns each `animate: true` keyframe into a 4 second, silent 9:16 clip at
`fal.video_resolution` (480p by default; assembly upscales to 1080x1920 either way)
at `runs/<run_id>/shots/<n>.mp4` using the shot's `motion_prompt`. It prints the estimated cost
per shot (seconds × the per-second rate for the configured resolution) with a running total, and
a total at the end. fal publishes the 720p rate ($0.2419/s); the 480p rate ($0.1125/s) is derived
from fal's token formula, as explained in `config.yaml`.

## The voice step

`steps/voice.py` makes one ElevenLabs text-to-speech call per spoken shot through the
`with-timestamps` endpoint and writes `audio/<n>.mp3` plus `audio/<n>.json`, which holds the
clip's per-word start and end times grouped from the character alignment. The speaker is mapped
to a voice through `voices` in config, falling back to `voice_id`. Silent shots are skipped, and
existing clips are skipped unless named with `--only`.

## The assemble step

`steps/assemble.py` drives ffmpeg through subprocess and prints a clear error if ffmpeg or
ffprobe is missing.

The sound is mixed in Python, not by ffmpeg. `audio_mix.py` has ffmpeg turn each sound into a
plain wav on its own (one file in, one file out), then puts the voice lines, the clips' own
sound, the effects and the music at their places and adds them up. One ffmpeg command with an
input per sound (forty or more in a fast cut) is the obvious way, and some Windows ffmpeg
builds stop in the middle of it and never finish; the same command takes under a second
elsewhere. Any ffmpeg command that has no progress to watch is also stopped, and named, if it
has not finished in ten minutes, so the final cut can no longer sit at 99%.

### Self-review: Claude checks every shot

`review.py`. Claude looks at the video the way a stranger would, and says what is wrong, at the
three points where catching it is cheapest:

- **Each picture, before its clip is made.** The keyframe goes in next to the character sheets of
  the people in it and the earlier shot of its scene. It catches someone missing or extra, a face
  that is not the character, people or a car on the other side than the shot before, someone
  standing who should sit, broken hands, writing nobody asked for. A picture costs about $0.04
  and a clip $0.30 to $1, so a bad picture caught here saves its clip.
- **Each clip, as it lands.** The clip is shown as a strip of 8 frames with their times, the
  frames in the part the cut uses marked green. It catches people fading, flickering or
  vanishing, melting faces, a jump to another angle, a parked car rolling away, a car driving off
  the wrong side. When what the shot needs happens in the clip but after the part the cut uses
  (the car only drives off at 3.1 s), it says from when to use it, and the card offers
  **Use from 2.4s** (no new clip; it shows once the video is put together again).
- **The finished cut.** Free checks with ffmpeg: black stretches (the time cards' black is not
  counted), a clip that stands still, dead air, a shot on screen longer than 5 s. Then one look
  at a strip of the cut for captions over faces or cut off at an edge.

A problem a viewer would notice that a new take fixes is **redo**; everything else is a note. The
verdicts go in `qa_report.json` in the run folder, each tied to the file it judged: a picture or
clip made again is checked again, and an old verdict never sticks to a new file. The run page
shows them on the shot cards (**Redraw with fix**, **Redo with fix**, **Leave it**) and in the
Self-review panel, with the review's cost so far.

Switch it on for a video when you make it (**Self-review** on the create screen, or `new
--review`), on the video's page, or for every video with `review.enabled: true` in
config.local.yaml. **Check and redo** (`--auto-fix`) also makes a flagged picture or clip again
with the reviewer's fix added to its prompt, and checks it again: a picture at most
`review.max_fixes` (2) times, a clip at most `review.max_clip_fixes` (1) time. Each new take
costs what a picture or clip costs, and is said before it is made.

**It never redoes most of a video.** When more than a third of the pictures or clips it checked
are flagged (`review.max_fix_share`, and at least four of them), it makes none of them again and
says so: that many flags mean the review is being too strict, not that the shots are bad, and
redoing them would cost as much as the video did. The flags stay on the shot cards, and you
press **Redo with fix** on the ones you agree with and **Leave it** on the rest. The first real
video with Check and redo on (The livestream, on Seedance 2.5) had 19 of its 26 clips flagged,
mostly for small differences from the script such as standing where it said sitting, and was
remaking all of them; the reviewer now treats a different pose for the same moment, and a
movement it cannot make out in a few frames, as minor.

Each check is one request to Claude (`review.model`, Sonnet 5.5 by default) with small pictures,
on your `ANTHROPIC_API_KEY`: about 1 to 3 cents, so a 34-shot video is roughly $1 to $2 for
pictures, clips and the cut. The review never stops a video: when a check fails it says so and
the video carries on.

**Claude Eyes** (optional, [github.com/moritzkremb/claude-eyes](https://github.com/moritzkremb/claude-eyes),
MIT). When the `eyes` command is installed, the check of the finished cut also runs it on the
video to measure cuts per minute, shot lengths, how fast the voice speaks, when the first word
comes and how loud it is, and notes what is off for a short (over about 190 words a minute, the
first word after 2 s, louder or quieter than phones play shorts). It runs on this computer and is
given no API key, so nothing leaves it. Install it into VidGen's own environment: `pip install
git+https://github.com/moritzkremb/claude-eyes`, then `eyes setup --fix` (VidGen finds it there
even when the environment is not activated, and lends it its ffmpeg). Without it,
every other check works the same. `review.eyes: off` skips it. Tested with Eyes 0.2.0: it takes
about two minutes on an 80 second video without a graphics card. Its optional transcriber
(whisper.cpp, which `eyes setup` reports as missing on Windows) is not needed: how fast the voice
speaks and when the first word comes are worked out from the word timings VidGen already has for
every line, with or without Eyes.

The reviewer's brief borrows ideas from the review room of
[Take One](https://github.com/talsiach/take-one) (MIT): a reviewer who has seen none of the work,
told what cannot change, who names only what is visible and never reports a pass that did not
happen. No code from it is copied.

### Caption styles

A format sets its own captions. A caption style swaps the look (font, colours, outline, shadow)
and keeps the format's size, position and words per caption, so any style works with any format.

| style        | look                                              |
|--------------|---------------------------------------------------|
| `format`     | the format's own (Pixar Arc: white with a pink glow) |
| `classic`    | bold white with a soft shadow                     |
| `outline`    | bold white with a thick black edge                |
| `yellow_pop` | yellow with a black edge and a bigger pop         |
| `comic`      | comic-book lettering with a hard shadow           |
| `headline`   | tall condensed capitals                           |
| `banner`     | white text on a black bar                         |
| `off`        | no word-by-word captions; time cards and a shot's own caption (the closing one) stay |

Pick one on the create screen, with `new --captions <style>`, or for every new video with
`assemble: {caption_style: yellow_pop}` in `config.local.yaml`. The choice is saved in the run's
`run.json`. To change a finished video, pick another style on its page (or
`python main.py captions <run_id> <style>`) and run the assemble step again; assembling makes no
API calls, so it costs nothing. The presets live in `caption_styles.py`; the fonts (Poppins,
Anton, Bangers, Montserrat) are bundled in `assets/fonts/` under the SIL Open Font License.

**Words at a time.** A caption shows one, two or three words. The format sets it
(`captions.max_words`: 1 for `pixar_arc`, 3 for `pixar_mirror`, like the ads it copies) and a
video can choose for itself in its Captions panel (`"caption_words": 2` in its `run.json`,
`PUT /api/runs/{run_id}/caption-words`). A line is shared out evenly between its captions, so
no word is left on its own: seven words at three a time show as 3, 2, 2. A full stop, a
question mark or an exclamation mark always ends a caption; at three words a comma does not,
so "Wait, what?" is one caption. At three words the lettering is 16% smaller so a caption fits
on one line. Like the style, it takes effect when the assemble step runs again.

**Three words is the default.** A format that was drawn for one word at a time (Pixar Arc,
Pixar Steps and the style formats) shows three by default, with the lettering a little smaller
so they fit a line: `assemble.caption_words_default: 3` in `config.yaml`. A format that asks for
two or more keeps its own, a video's own choice wins over both, and `caption_words_default: 1`
in `config.local.yaml` puts those formats back to one word.

**Size.** The Captions panel also has Small, Normal, Large and Extra large: 0.85, 1, 1.2 and 1.45
times the format's own size (`"caption_size": 1.2` in `run.json`,
`PUT /api/runs/{run_id}/caption-size`). `pixar_mirror` is 92 at Normal. A caption too wide for
the frame at the larger sizes wraps onto two lines.

- Each shot lasts its voice-over length plus 0.25 s, with a 1.2 s minimum.
- Animated shots are trimmed to that length (the last frame is held if the clip is shorter).
  Still shots get a slow push-in from 1.00 to 1.08 on the keyframe.
- Every shot is scaled and cropped to fill 1080x1920 with no black bars, then all shots are
  concatenated and the voice-over clips are placed at their shot start times.
- Captions come from a generated `.ass` file and are burned in. Every spoken word is shown,
  one word at a time in all caps for `pixar_arc` (the format's `captions.max_words`; set it to
  2 for two-word chunks), built from the word timings in `audio/<n>.json`: a chunk never holds
  more than `max_words` words and always breaks after punctuation (see Words at a time), appears when its first
  word starts and stays until the next chunk starts (the last one until the shot ends). Each
  chunk pops in from 85% to 100% scale over 80 ms. Commas and periods are dropped from the
  display; `!` and `?` are kept. Silent shots show the shot's `caption` field for the whole
  shot instead. Bold italic white text with a soft pink-white glow, centred at 55% height, 90 px. Montserrat
  Black Italic is used when installed, otherwise Arial Black, otherwise a substituted sans with
  a printed warning.
- An app screen with a recording plays it for its own length (see App screens); otherwise:
- App screen shots are 1.5 s (`assemble.app_screen_seconds`) of the real screenshot inside a
  rounded phone frame, centred on a blurred, darkened copy of the previous scene's last frame,
  with a slight push-in from 1.00 to 1.04 (`assemble.app_screen_zoom_end`). No captions are drawn
  over them. The images, video and voice steps make nothing for these shots.
- Flex montage shots are 0.5 s each (`assemble.montage_seconds`) with hard cuts and a quick
  eased punch-in from 1.00 to 1.12 (`assemble.montage_zoom_end`), and no captions. If a montage
  shot was animated anyway, its clip gets the same punch-in.
- Time-jump card shots are 1.5 s of black (`assemble.card_seconds`) with the card text centred
  in the caption style, fading in and out over 200 ms (`assemble.card_fade_ms`), with no zoom
  or pop. The images, video and voice steps make nothing for card shots.
- A light grade is applied to the whole cut: saturation 0.85 and a slight cool tint.
- Sound effects, when the format has them, are mixed under the voice (see Sound effects below).
- A music bed is mixed under the cut only when `music_path` is set, and the outro is appended
  only when `outro_path` is set. The result is `runs/<run_id>/final.mp4`, H.264 + AAC at 30 fps,
  and the step ends with an estimated cost breakdown for images, video and voice.

### Clip sound: the clips speak for themselves

By default a clip is silent: the picture moves, an ElevenLabs voice is laid over it afterwards,
and the mouth was animated without ever hearing the line, so lips and words do not match. With
**clip sound** on, the video model makes each clip together with its sound: a character says
the line with lips that match, a door slams when it shuts, feet are heard on the floor.

Switch it on for one video in the **Sound** choice on the create screen or the Sound panel on
its run page. The create screen remembers what you chose last in this browser and starts the
next video there, and the box that asks "Generate?" has a **Sound** row saying which of the two
this video will be made with, before anything is paid for. The job log says it too: the clip
step's first line ends "each with its own sound" or "without sound (voices are added after)".
A video made the other way can be switched in its Sound panel: it then offers to redo only the
clips someone talks in (about half of them, and their lines are read from the new clips by
themselves) or all of them, which also gives the silent shots their own sound.
For every video, in every browser, set it in `config.local.yaml`:

```yaml
clip_sound:
  enabled: true
  level: 0.8       # how loud a shot's own sound plays when nobody speaks in it
  match: 0.7       # how much of a line must be heard in its clip (0-1) to use the clip's voice
```

What each step then does:

| step     | with clip sound                                                                    |
|----------|------------------------------------------------------------------------------------|
| video    | every clip is requested with sound. The prompt says who speaks, that the line is said one time and then nobody talks (asked to keep "talking throughout" a clip longer than its line, the model says the line twice), and how the voice sounds (the character's `voice_style` in `format.yaml`, so it stays alike from shot to shot), and asks for the sound of the scene with no music. A clip that comes back with no sound in it although sound was asked for is named in the log when it arrives and again at the end of the step ("came back WITHOUT SOUND"), so it can be redone before the voices are read. Nobody is named in it: characters are called by their look ("the man with slick blond hair"), because a model that makes sound says a name it reads |
| voice    | for a spoken shot, the words in its clip are found with ElevenLabs Speech to Text (one short call per shot). If they are the line, that stretch of the clip becomes the shot's voice file and the captions follow those words. A stray word before or after the line ("Marcus? I could do it with AI.") is cut off and named in the log; a word in the middle of the line cannot be cut and counts against the match. The words are compared by ear, not by spelling: "Sophia" is "Sofia", "wing man" is "wingman", "500?" is "Five hundred?!", "How did" is "How'd". If the clip says something else, or nothing, the line is spoken by the ElevenLabs voice as before, and the log says so. Redoing the video of chosen shots, or rerolling one, reads their lines again by itself |
| assemble | a shot that speaks from its clip shows the same stretch of the clip, so sound and picture stay together. A shot where nobody speaks plays its clip's own sound under the cut |

Things to know:

- The voices are the video model's own, not the ElevenLabs voices in the Voices panel. Those are
  used only for lines a clip got wrong, lines over an app screen, and narration.
- The run page shows how many spoken shots use their clip's own voice. **Reroll** on one that
  does not gives the clip another try (a reroll then also reads the line again).
- A clip that says the line but trips over it is still used, and its card says so with what
  the clip said: a word in the middle that is not in the line ("Go tell Tyler, go Tyler, I think
  he's hot"), or part of the line twice ("Never. Never again."). **Redo clip** on the card makes
  the clip again from the same picture and reads the line from the new one. The Sound panel
  lists every such shot with one button for all of them.
- A card also says when its line is the added voice laid over a clip that said something else
  (the lips will not match), and shows what the clip said. **Check again** listens to the same
  clip once more, at no cost for a new clip; **Redo clip** makes a new one.
- **Use the clip's voice** on such a card is for when you have played the clip and it does say
  the line, but the word finder heard something else. The shot is marked in `run.json`
  (`"clip_voice": [25]`), the words found in the clip are taken as the line, and the video
  uses the clip's own voice and lips. **Undo** on the card takes it back; a new clip for the
  shot takes it back by itself.
- Changing a line under Script and editing: the clip still says the old one, so the editor
  offers **Redo its clip** rather than redoing the voice.
- Clips made before the switch stay silent. After switching a finished video over, redo its
  clips, then the voices, then assemble; the Sound panel offers the buttons.
- A line has to fit in the clip: a long line in a 4 second clip is rushed or cut off, and then
  falls back to the ElevenLabs voice.

### Text messages on the phone

The story ads this copies cut to the hero's phone when a text lands ("OMG TYLER JUST KISSED
ME", then "best wingman ever"). A `texts` shot does that:

```json
{ "texts": { "from": "Jess", "messages": ["OMG TYLER JUST KISSED ME <3", "best wingman ever"] } }
```

- The screen is drawn in the shape of the phone it goes on (read from the hand picture), with
  a full top bar: the time, the dark pill, signal, wifi and battery. A drawn phone is usually
  shorter than a real screenshot, and a screen taller than the phone lost its top and bottom.
- `phone_texts.py` draws the chat screen itself (bundled Inter font), so every letter is right;
  the image model is never asked to write text. The assemble step puts it on the phone exactly
  as it does a real app screenshot: in the hero's hand when the format has `app_screen_hand`,
  else in the plain phone frame over the shot before it.
- One to three messages of at most 60 characters, from a name of at most 18. They arrive one at
  a time, a beat each (`assemble.texts_seconds`, 1.2), with a soft pop when sound effects are on.
  `<3` (or a heart emoji) is drawn as a red heart; other emoji are left out.
- No picture, clip or voice is generated for it, so it costs nothing. On the run page its card
  shows the screen straight away, and under Script and editing the name and each message are
  plain text boxes: change them, save, assemble again.
- Any format can use one in a ready-made script or by editing a script. The script prompts do
  not ask Claude for them yet.

### Music and levels

The **Music** panel on a video's page sets the track and how loud everything is:

- **Add a track**: an mp3, wav, m4a, ogg or flac you have, up to 40 MB, or a video file
  (mp4, mov, webm) whose sound is used. Tracks are kept in `assets/music/` on this computer
  (not in git) and offered to every video. A file dropped into that folder by hand is listed
  too. VidGen does not download music during a run. The shared library comes from one setup
  command (see [Music library](#music-library)).
- **Music under the talking** and **Music in the montage**: two levels for the same track. The
  music sits low while people talk, comes up over the half second before the first montage
  shot, stays up to the end and fades out over the last 0.8 seconds. A script with no montage
  plays it at the first level all the way.
- **Voices and clip sound**: one level for every spoken line and for the clips' own sound.
- **Speed**: Slowed (85%), Slower (80%) and Very slow (75%) play the track slower and lower in
  pitch, the way a slowed version of a song sounds; Sped up is 115%. The player in the panel plays the
  track the way the video will, at the chosen speed and from the chosen start, and follows the
  speed while it plays, so the choices can be compared by ear before anything is assembled. **Start the track at** skips its opening seconds.
- **Mix the sound again** puts the new sound on the picture the video already has. Only the
  sound is made, so it takes seconds and makes no API calls. It is offered once a video has
  been assembled; if a shot's length has changed since (a new line, a new clip), the whole
  video is assembled instead.
- **Use this music and these levels for new videos** makes them the starting point of every
  video made after that.

A video keeps its choice in `run.json`:

```json
"music": { "track": "legacy_slowed.mp3", "level": 0.1, "loud": 0.6, "voices": 1.0, "speed": 0.85, "start": 0 }
```

A video with no `music` block uses `music_path` and `assemble.music_volume` from the config,
at one level, as before. Music you add is yours to clear: a song you do not have the rights
to can get a post muted or taken down, and an ad for a product needs a licence that covers
commercial use.

### Music library

A library of 102 proven TikTok tracks (plus PIXY LEGACY) is kept for these videos. Most tracks
come as a full song and a `_clip` file, which is the section TikTok made viral. It adds up to
178 MP3s and about 540 MB. The audio is **not in this repo**: the songs are commercial
recordings or TikTok sounds that we have no right to redistribute, and this repo is public.
The files are assets of a release on the private repo `alexf351/vidgen-audio-library`, and
`tools/music_library/catalog.json` (committed here) lists every track, with checksums.

```bash
python tools/music_library/sync.py            # everything (about 540 MB, a few minutes)
python tools/music_library/sync.py --clips    # only the file each track recommends (about 165 MB)
python tools/music_library/sync.py --check    # what it would do; changes nothing
python tools/music_library/sync.py --verify   # every local file against its sha256
```

It needs read access to the private repo: `gh auth login` as an account that can see it, or
`GITHUB_TOKEN` (or `GH_TOKEN`) set to a token with **Contents: read** on
`alexf351/vidgen-audio-library`. The token is sent to api.github.com only and never printed.
It needs only the Python standard library, so it runs before `pip install`.

The files land in `assets/music/`, the folder the Music panel already lists, and their titles go
into `assets/music/index.json` (for example "12 Sunset in Girona · viral clip"), so every track
shows up in the picker with no further step. The script downloads only missing files, checks each
one's sha256 before moving it into place, and never overwrites, renames or deletes anything:
a file that differs from the catalog is reported and left alone, titles you changed stay, and
your own tracks are untouched. Run it again any time; it picks up where it stopped.

**Choosing a track.** Each entry in `catalog.json` has `id`, `title`, `artist`,
`duration_seconds`, `category` / `category_key`, `mood`, `under_dialogue` (yes / partly / no),
`recommended_segment`, `source` (the original source URL, the TikTok sound URL and usage
counts), `licensing` and `files` (local path, size, sha256). `recommended_segment.file` is the
file to use. It is the TikTok section already, so `start` is 0. The section's offset in the
full song is there too, for when you want it to run longer. To pick a track:

```bash
python tools/music_library/pick.py --list-categories
python tools/music_library/pick.py --category educational --talking      # under a spoken line
python tools/music_library/pick.py --mood hype -n 3 --json
python tools/music_library/pick.py --cleared-only                      # optional: only the CC BY tracks
```

It prints the music block for both kinds of video. A UGC video (`ugc.py`) takes
`{"track", "level"}`, and a story video's `run.json` takes the full block above
(`track`, `level`, `loud`, `voices`, `speed`, `start`). Categories: `upbeat`, `emotional`,
`humor`, `chill`, `high_energy`, `suspense`, `educational`, `cinematic`.

**Licensing.** Alex approved the whole library for his videos (Dec 7-8, 2026) and accepted the
platform risk: a copyrighted song rendered into a video can be muted, blocked in some countries,
or, on YouTube, have its ad revenue claimed. `pick.py` picks from all tracks by default. The
licensing fields in the catalog are information only: per track `commercial_use`, `commercial_usage`,
`platform_restrictions`, `attribution` and `tiktok_native_only`. Of the 102 tracks, 2 are CC BY 4.0
by Kevin MacLeod (their credit line is printed with the pick and goes in the caption), 82 are label
tracks not checked for commercial use, 15 are TikTok sounds usually best added inside the TikTok
app, and 3 have unverified licensing; PIXY LEGACY's source is unknown. `--cleared-only` filters to
the 2 CC BY tracks. Never commit the audio to this repo.

### Sound effects

With `sfx: true` (Pixar Arc), the assemble step lays short effects under the voice. `sfx.py`
decides where from the cut itself:

| where                                   | sound                                      |
|-----------------------------------------|--------------------------------------------|
| a change of scene                       | `whoosh`, its loudest point on the cut     |
| a time-jump card                        | `impact`                                   |
| an app screen                           | `pop`                                      |
| a `texts` shot                          | `pop` as the phone lights up, and one for each later message |
| the first montage shot                  | `riser` that ends on the cut, then `impact` |
| every montage cut after it              | `swish` (a short whoosh)                   |
| every other cut between two drawn shots | a quieter `swish` (`sfx.cuts`, on by default) |

A change of scene is a drawn shot that does not carry `"same_scene": true`; a script with no
`same_scene` at all gets no scene whooshes. Cuts inside a conversation get the quieter swish,
the way fast-cut story ads do; `sfx: {cuts: false}` in `config.local.yaml` keeps them clean.
The whoosh and the swish are kept light and high: whatever ElevenLabs returns for them is
pitched up a little with its low end cut (your own files in `assets/sfx/` are never changed). Two scene
whooshes are never closer than 0.9 s.

A shot can also carry its own `"sfx"` in `script.json`: `whoosh`, `swish`, `impact`, `pop` or
`riser` plays that sound on the shot's first frame in place of the automatic one, and `none`
keeps the shot silent. The script step may set `impact` or `pop` on up to five shots where the
picture shows something that makes the sound (a door slams, a notification lands). In the UI it
is the Sound choice under Picture, motion and sound on each shot; after changing it, assemble
again.

Each sound comes from the first of these that exists:

1. your own file: `assets/sfx/<name>.wav` (or `.mp3`, `.m4a`, `.ogg`), for example
   `assets/sfx/whoosh.mp3`
2. ElevenLabs Sound Effects, when `ELEVENLABS_API_KEY` is set and `sfx.source` is `auto` or
   `elevenlabs`: five short sounds, generated the first time they are needed and kept in
   `cache/sfx/` for every later video
3. a built-in sound, synthesized locally (`sfx.source: builtin` uses these only)

Whatever the source, a sound is trimmed to start on the sound and brought to one level, so a
file from a sample pack sits where a built-in one would. If ElevenLabs cannot make a sound, the
built-in one is used and the log says so; the step does not fail. `sfx.volume` scales all
effects together (1.0 = normal). The effects are written to `build/sfx.wav`, and `build/sfx.json`
lists each one with its time. Song formats never get effects.

### Pixar Mirror: one scene, played twice

`pixar_mirror` is a second story shape for the Pixar cast, modelled on short app ads that tell
their story twice (about 45-55 seconds, 45-90 spoken words):

1. a small public brush-off, 5-7 lines, opening inside the scene on a line that makes sense by itself, with the line that stings by shot 3 or 4
2. "Enough is enough", alone
3. the app in his hand, with a small `*OPENS IRO*` label
4. three progress shots, each with the rank and a number drawn over it
5. one time card
6. the same place and people again, with at least two lines repeated word for word and now
   meaning the opposite; he is polite, brief and leaves
7. the flex montage, whose last shot (a smirk at the camera) is the end

It has no closing call-to-action shot: the ads it copies end on the story, because the app was
shown in it. That is `closing_shot: false` under `rules` in its `format.yaml`; set it to `true`
(or delete the line) and scripts again end on a shot captioned `SEARCH IRO AI`, as every other
format's do. A video made before this change still has its closing shot: remove it under
Script and editing (the bin on its row) and assemble again. In any format, a script you edit
by hand may drop the closing shot when a montage comes before it.

Pick it like any format: `python main.py new "..." --format pixar_mirror`, or its card in the
UI. A premise only needs the small scene: who brushes him off, where, and over what.

It is defined by `extends: pixar_arc` in `formats/pixar_mirror/format.yaml`, so the cast, the
look, the captions and the app screenshots are Pixar Arc's and are edited there once. A format
that extends another starts from its settings (mappings merge key by key; lists and single
values are replaced) and uses its prompt files wherever it has none of its own. Title,
description and beats are never inherited, and a format cannot extend one that itself extends.

**Progress overlay.** A shot with `"stat": {"rank": "GOLD II", "value": 40, "unit": "DAY STREAK"}`
gets the rank on a dark card top left and the number, large, lower left. The number starts one
lower and ticks up partway through the shot, with a pop on the sound track. The image model
draws none of it, so the digits are always right. The format's `rules.stats` lists how many
such shots a script has (`count`), the ranks from lowest to highest (`ranks`; a division I, II
or III may follow the name) and what the number may count (`units`). The validator checks that
the number climbs and the rank never drops. In the UI, each progress shot has Rank, Number and
Counts fields under Picture, motion and sound; after changing them, assemble again. The
format's `stat:` block sets the look (`eyebrow`, `size`, `rank_size`, `x`, `y`, `rank_y`,
`seconds`, `tick`).

**Labels.** With `rules.labels: true` a shot may carry a short `label`, shown for the whole
shot: here dark text on a white box with an asterisk either side, on the app screen and on one
stage direction (`*DROPS THEM ON PURPOSE*`). `rules.label_max_words` caps its length and the
format's `labels:` block sets `y`, `size`, `text`, `box` and `wrap`.

**Mirrored lines.** `rules.mirror_lines_min: 2` makes the validator count the lines after the
time card that repeat a line from before it (capitals and punctuation aside) and reject a
script with fewer than two.

### The other Pixar story shapes

Three more formats extend `pixar_arc` the same way `pixar_mirror` does. Each is one proven ad
template; pick whichever fits the premise.

| format | length | spoken words | where Iro appears |
|---|---|---|---|
| `pixar_mirror` | 45-55 s | 45-90 | the app in his hand, then three shots with his rank and a climbing number |
| `pixar_revenge` | 40-45 s | 20-45 | the app in his hand at the turn; Iro beside him through the flashes |
| `pixar_ladder` | 45-50 s | 45-90 | the app with `LEARNED IT ON IRO`, before the work |
| `pixar_steps` | 90-110 s | 160-250 | one of the spoken steps, said over the app |

`pixar_mirror`, `pixar_ladder` and `pixar_revenge` end on the last shot of their montage, with no
`SEARCH IRO AI` shot (`closing_shot: false`), and show captions two or three words at a time at
size 92. Their colour is the pictures' own (`grade.saturation: 1.0`, no tint): Pixar Arc takes the
colour down and tints it cool, and next to the bright, warm reels these formats follow that
looked grey. A recording of the app with nothing said over it plays for 2 seconds at most in them
(`timing.app_clip_max_seconds`; 6 elsewhere), so the story does not stop for the phone. Their
script prompts also give the people talking a fixed side of the frame, keep each person's
clothes the same through a scene, and allow one thing per hand in a shot (a picture asked for
two cups and a pointing finger comes back with three arms). `pixar_steps` is still as it
was: a closing shot, and one word at a time.

The videos each one is modelled on (also listed in each `format.yaml` under `references` and
shown in the UI under Format details):

| format | reference videos |
|---|---|
| `pixar_mirror` | [RepStandard, the wingman](https://www.instagram.com/reel/DexjmDmBOw0/) · [RepStandard, the keys](https://www.instagram.com/reel/De79Dn5hIfg/) |
| `pixar_revenge` | [Paris proposal, 9.8M](https://www.instagram.com/reel/DeV-XBfgvTC/) · [the wedding, 4.6M](https://www.instagram.com/reel/DehudnaAmce/) |
| `pixar_ladder` | [the car detailer, 11M](https://www.instagram.com/reel/DeukYhBBTKE/) · [the barber, 7.1M](https://www.instagram.com/reel/De4oLmjgWld/) |
| `pixar_steps` | [Higgsfield, the yacht](https://www.instagram.com/reel/DfD0qcCMqJy/) · [Higgsfield, the airport](https://www.instagram.com/reel/DfYfGF6RLCq/) |

Two more were studied and are not a format yet:
[the five-day trading bet](https://www.instagram.com/reel/DdaDED9OrPj/) (one room, one argument,
a bet with a deadline) and [the ghost of your future](https://www.instagram.com/reel/De4IALIok-C/)
(an older self shows the hero three futures).

What a premise needs:

- `pixar_revenge`: where he is rejected and what she leaves him for. "Marcus proposes on a
  rooftop. Jess says no and leaves with Tyler in his sports car."
- `pixar_ladder`: the visible problem and who is arguing over it. "Jess and Tyler are fighting
  over their empty cafe and its ugly menu. Marcus says he can fix it with AI."
- `pixar_steps`: the rejection and the METHOD the steps teach. Name a real one; without it the
  script uses the three-part prompt from Iro's first lesson (a role, a goal, what good looks
  like). The steps never promise money.

**Flash shots.** `pixar_revenge` shows the grind as 8-12 shots with `"flash": true`, half a
second each (`timing.flash_seconds`), the hero in the centre of each while the room behind him
grows. With `rules.flashes.animate: true` (Pixar Revenge) each flash is a clip, and the cut
shows half a second from 1.2 s inside it (`timing.flash_clip_from`), where he is already
moving: a clip opens on its still picture, so its first frames look frozen. As stills the run
read as a slideshow. That is ten more clips per video; set `animate: false` there for stills
that cost an image each (and they are stills anyway when `animate_all` is off). They must be
consecutive and in the middle of the story (`rules.flashes`). On the sound track a swish starts
the run, a riser builds through it and a hit lands on the shot after it.

**Pixar Revenge, shot by shot.** It opens on both of them in one frame, him holding out the
ring and her refusing, so the "no" has a question. A full-screen card ("6 MONTHS EARLIER")
comes before the flashback and another ("2 YEARS LATER") before the reunion, so the format
asks for exactly two cards. After his comeback line his new partner gets a silent shot of her
own (a look at the ex, a wink) and the two of them leave in his car, as the ex left him.

**A line over the app screen.** With `rules.app_screen_voice: true` (`pixar_steps`), an
app-screen shot may carry a `vo_line` and a `speaker`. The shot then lasts as long as the line,
with the usual word captions over the phone, so "Step three. Open Iro..." is said over the real
app. In the UI, such a shot's line and speaker can be edited like any other.

### Your own pictures and clips

Every drawn shot can use a picture or a clip you made somewhere else: ChatGPT, Midjourney, Grok,
Kling, anything that gives you a file. On the shot card:

- **Copy prompt** copies what the shot's picture should show. Paste it where you make pictures and
  ask for a tall 9:16 picture.
- **My picture** puts your PNG, JPEG or WebP in as the shot's picture. No picture model is called.
  A clip made from the old picture is taken out (VidGen asks first), so make the clip again from
  yours or bring your own clip too. A picture of another shape is cropped to fill the screen.
- **My clip** puts your MP4 or MOV in as the shot's clip. No video model is called. It is cut to
  15 seconds, and a shot with no picture yet gets the clip's first frame as its picture.

The images and clips steps leave your files alone. When every shot has its picture (or clip), the
step says so and needs no key at all, and the cost estimate leaves your files out. A shot made
again by VidGen later counts as paid again.

## UGC videos: a VolumeReel reaction, then Iro

The **UGC videos** page (sidebar) makes the classic UGC hook ad without any model: a real-looking
reaction clip of an AI persona from [VolumeReel](https://volumereel.com/docs), then one of your
Iro demo videos with lines of text over it, then (if you want) a second reaction of the same
person. The video is cut and captioned with ffmpeg, so making one costs nothing.

**Setup.** Put your VolumeReel key in `config.local.yaml` and restart VidGen:

```yaml
keys:
  volumereel: "vrk_live_..."
```

It is sent only in the Authorization header. Every clip a video uses is downloaded once and
kept in `<output>/_volumereel/` (the library allows 30 downloads a minute).

**Making one.** A video is a **timeline** of pieces, as many as you like (up to 16, 90 s in
all), in any order: **reactions** (a VolumeReel clip of your persona) and **app clips** (a
stretch of one of your demo videos or app recordings). A new video starts with a reaction then
an app clip; mix several app clips between the reactions to cut a demo out of your recordings.

1. Pick **your persona** once. Every new video starts with her; one video can switch to another
   in its Persona menu (its reactions are then picked again; the app clips stay).
2. In the **Timeline**, click a piece to open it. **+ App clip** and **+ Reaction** add a piece
   after the open one; the arrows move a piece earlier or later; the cross removes it.
3. A **reaction**: pick it (filter by emotion, hover to play, click to use). A reaction plays
   whole unless you set **Show for**.
4. An **app clip**: pick the demo video, then **Start at** and **Show for** (or scrub the preview
   and press **Start the piece here**). The list opens on the **Iro 4.0 library** (below), one
   category at a time from its menu; *Your demo videos* are your uploads (`assets/demos/`, not
   committed); *Legacy: Iro 3.x screens* are the older recordings in `assets/screens/`, labelled
   so they are never picked by mistake. **Layout**: *Full screen* (the default): the recording
   exactly as filmed, with the text put in a real gap of the screen (between the question and the
   answers, under the score, above the buttons); `"y": "auto"` finds the clearest gap. Two other
   layouts exist for special cases: *Text band on top* pushes the clip down under a band for the
   text, and *Framed* shows a smaller clip over a blurred copy of itself.
5. Every piece has its own **text overlays** (up to 6), separate from anything spoken: the words,
   a **preset**, then size, weight, text colour, outline colour and thickness, box or strip colour
   and opacity, alignment, position across and down, maximum width, and from/until (seconds into
   the piece). **Drag a text in the preview** to move it. **Keep this clip's own sound** mixes in
   the sound of a demo video that has some (VolumeReel reactions are silent).
6. An optional **spoken line** per piece (off by default: an AI voice is the easiest part to spot,
   so the templates carry the hook as text only): the words, an ElevenLabs voice and when it starts. It is
   made once per line and voice and cached in `_ugc/_voices/`.
7. **Music** (beside the video), from the whole VidGen music library: search by title, artist or
   mood, filter by category and mood, listen with the play button, **Use**. **Suggest for this
   video** ranks every track for the open video (its hook text and spoken lines, mood, pace, the
   persona's account, its length) and says why each fits. Each track shows its licence from the
   catalog, as information: *Cleared, credit needed* (the two CC BY 4.0 tracks: put the credit
   line in the caption), *TikTok-native: add in TikTok* (a TikTok sound: better added in the
   TikTok app than rendered in; ranked lower by the suggestions) or *Copyrighted: check before
   posting* (Alex approved the whole library for his videos; a platform can still mute it, block
   it in some countries or claim its YouTube ad revenue). The licence never limits the choice; it
   is checked before posting (below). *Only the CC BY tracks* is an optional filter. Then: music level, start
   point in the track, fade in and out, loop to the video's length (or stop when the track ends),
   **dip under speech** and how far, and the levels of the spoken lines and the clips' own sound.
   *No music* is a choice too. The mix is brought to -16 LUFS (the loudness TikTok, Reels and
   Shorts play at) with one fixed gain, so the balance and the dips stay as set.
8. **Make the video**, then **Download** or **Post**. It is 1080x1920.

**The preview is the export.** The editor never draws text itself: each overlay is drawn on the
server by the same code that burns it into the video (`ugc_text.py`), and shown at the place it
will be. **Exact frame** makes the frame at the preview's time exactly as the export will (same
clip fitting, same text pictures) to compare. The **guides** show where TikTok, Instagram Reels
and YouTube Shorts put their header, buttons and caption; the **green band** is where text covers
none of the app (above a framed clip, or an empty band of a library clip). Neither is ever drawn
into the video. A text over a face, under an app's buttons or over the app's own UI is listed
under the video's name ("N to check").

**Text presets** (`ugc_text.PRESETS`), drawn with free fonts that ship with their licences in
`assets/fonts/` (TikTok Sans and Inter, SIL OFL; the apps' own fonts are not bundled):

- **Snapchat Classic**: regular white sans, centred, on a semi-transparent black strip across the
  whole width, as tall as the lines, compact, no rounding or effects.
- **TikTok Classic**: bold white with a black outline (thickness adjustable), tight lines, no box;
  centred, or left or right.
- **TikTok Background**: a compact box behind each line that follows the text, subtly rounded;
  text and box colours adjustable.
- **VidGen white box, dark box, plain, outline**: the earlier VidGen look (videos made before the
  presets keep it).

**Templates** keep a video's settings to reuse: the timeline (clips, trims, layout, text, spoken
lines), the music and the mix. **Templates** (beside the video) lays one onto the open video:
*Use all*, *Sound only* or *Text only*; **Save this video as a template** keeps yours in
`_ugc/_templates/`. Three ship in `assets/ugc-templates/` (Mei, Ari and Official Iro).

**From a script, or by Claude.** The same thing without the editor, and the same spec always
gives the same video:

```bash
python tools/ugc_make.py --list                          # templates, presets, the music library
python tools/ugc_make.py --suggest --pace fast --mood funny --persona terrence   # rank the tracks
python tools/ugc_make.py --template mei-snapchat-lesson  # make a video from a template
python tools/ugc_make.py --spec my_video.json            # or from your own spec
python tools/ugc_make.py --spec my_video.json --no-render   # create it, finish it in the editor
```

A spec is `ugc.make()`'s dict; the templates are complete examples. A track can be any library
id or file. `"music": {"pick": {"category": "humor", "mood": "funny", "pace": "fast"}}` chooses
for you from the whole library (`ugc.pick_tracks`): category and `talking` filter, while mood,
pace (`fast`, `medium`, `slow`), the hook's words (`hook`, or the first piece's text and spoken
line), the persona's account and the video's length are scored. TikTok-native sounds rank lower
unless `"native": true`; `"cleared_only": true` keeps to the CC BY tracks. The video's state
records the choice and why (`music_pick`) and the music's rights (`music_rights`: its licence,
the issues, whether a person should confirm). The API has the same (`POST /api/ugc/make`,
`/api/ugc/music-library`, `/api/ugc/{id}/music-suggest`, `/api/ugc/text-presets`, `/api/ugc/text-layer`,
`/api/ugc/{id}/frame`, `/api/ugc/templates`, `/api/ugc/{id}/apply-template`,
`/api/ugc/{id}/template`).

**The Iro 4.0 demo library** (`assets/iro-4.0/demo-library/`) is the approved footage of the
released app: 1080x1920 clips in five categories (learning and gameplay, AI tool mastery,
Training Grounds, Operator, more), each described in `catalog.json` (title, feature, length,
theme, suggested uses, the creator accounts it suits, a thumbnail). Each clip also says what is
not a real learner's real result (`flags`: fixture AI output, simulated score, sample names,
seeded progress, replayed real AI News) and where text covers none of the app (`text_zone`, or
null when the screen has no empty band). Light and dark clips cut together without a seam. Its
README lists every clip. It is filmed by the Content Capture Lab in the app repo and rebuilt with
`python tools/iro_demo_library/build.py <capture out>` (`--meta-only` refreshes the flags and
text zones). `tools/iro_demo_library/sample_ugc.py` makes the three template videos.

Videos made before the timeline open as the same three pieces (hook, demo, second reaction).

### Posting through Post Bridge

A made UGC video can go straight to TikTok, Instagram, YouTube and the rest from its page,
through [Post Bridge](https://www.post-bridge.com). Put your Post Bridge API key in `.env`:

```
POSTBRIDGE_API_KEY=...
```

Under the video, **Post** lists the accounts connected in Post Bridge (one that needs
reconnecting is greyed out). Tick the accounts, write the caption (up to 2,200 characters, the
TikTok and Instagram limit), then **Now** or **Schedule** a date and time.

- **TikTok: send to drafts** (on by default) puts it in TikTok's drafts, so you add a sound in
  the app and post it yourself.
- **YouTube title**: the caption's first line if you leave it empty (up to 100 characters).
- **AI-generated label**: off by default; on, it sets TikTok's, YouTube's and Instagram's labels.
- **Music rights**: before anything is uploaded the music is checked (`ugc.music_rights`). A
  copyrighted or unknown track, a TikTok-native sound rendered into the video, or a CC BY credit
  missing from the caption is listed, and **Post** waits for *I've checked the music for these
  accounts* (`music_ok` in the API; without it the API answers 409 with the issues). This is the
  one place the licence matters: making the video is never restricted.

Everything is checked before the upload (an empty caption, an account that is not connected, a
time in the past), so a mistake costs nothing. The page then remembers each post: **Check**
asks Post Bridge how it went and shows the links once it is live. The ticked accounts and the
two switches are remembered for the next video.

### Side by Side: one street, DAY 1 to YEAR 1

`side_by_side` is built on a reel that passed 49M views (brandtoons8, "sale focused vs brand
focused"): two shops side by side in one fixed picture, each named at the top for the whole
video, and a stamp in the corner that jumps DAY 1, WEEK 2, MONTH 3, YEAR 1. The left one wins
early and fades; the right one starts slow and grows until it towers over the street. No voice,
no lines of text beyond the names and the stamp. The street, the people and the story are
VidGen's own.

```bash
python main.py new --format side_by_side --ready works_harder   # the script that ships
```

**Works harder vs learned AI.** Tom (left, navy apron) and Nadia (right, mustard apron) open the
same small coffee shop. Tom works harder: his hours sign climbs from OPEN 9-5 to OPEN 6AM-11PM
and he hires help. Nadia learns AI: a laptop with an AI chat on her counter, a tablet taking
orders, a streak sign that climbs from DAY 1 to 365 DAYS, a robot penguin toy by the laptop.
By year 1 her shop is a lit three-storey building with a penguin sign on top and Tom sits
alone outside his.

| Shot | On screen | Stamp |
| --- | --- | --- |
| 1 | 5 s (a 7 s clip at 1.25x) | DAY 1 |
| 2 | 5 s | WEEK 2 |
| 3 | 5 s | MONTH 3 |
| 4 | 5 s | YEAR 1 |

**New in the script: `"sides"`.** `{"left": "WORKS HARDER", "right": "LEARNED AI"}` at the top of
the script names the two halves, in capitals over each half from the first frame to the last (a
format turns it on with `rules.sides: true`; its look is `sides: {size, y, outline}`). The time
stamp is each shot's `"label"`, put in the top-left corner by the format's `labels: {x, anchor:
left}`. Both are edited under **Script and editing** (the names are the **Sides** row at the top)
and need only the assemble step again.

**Making the pictures in ChatGPT.** The four pictures must be the SAME street. Copy shot 1's
prompt with **Copy prompt** (it now writes out both people and the style, ready to paste), make
it, then for shots 2 to 4 attach the Day 1 picture and ask ChatGPT to edit it: "Keep this exact
picture, same street, same two shops, same people and clothes, same framing. Change only: ..."
followed by what that shot's prompt changes (the signs' words, the customers, the scaffolding,
the building at year 1). Upload each with **My picture**.

**What it costs.** Four 7 s clips: 28 seconds, about $3.40 on Seedance 2.0 Fast at 720p. Turn
**Clip sound** on for the cafe chatter, the order chime and the hammering. Add music in the app.

### Two Rooms: three shots, no voice

`two_rooms` is built on a reel that passed 13K likes in a day
([compoundlab.in](https://www.instagram.com/reel/DgG8Ivftr2E/)): a cutaway of two identical rooms,
one above the other. Upstairs he scrolls. Downstairs he works, and a board on his wall fills up.
Then the same bad morning hits both of them, and the video comes back to the two rooms to see who
it broke. Nobody speaks, there is no ad at the end, and it closes on a question people answer in
the comments. The house, the people and the look are VidGen's own.

```bash
python main.py new --format two_rooms --ready the_layoff     # the script that ships: no Claude request
python main.py new --format two_rooms "Two students share a flat. One games every night, one \
  draws. Then the scholarship results come out."            # Claude writes a new pair
```

| Shot | Runs | Picture | Lines on screen |
| --- | --- | --- | --- |
| 1 | 12 s | the two rooms at night | Same job. / Same salary. / Different nights. / One scrolled. / One learned AI skills. / Every single night. / For months. |
| 2 | 9 s | both at their desks on a bright morning, each packing a box | Then one morning. / Same layoff. / One panicked. / One had clients. |
| 3 | 8 s | the rooms again; the upstairs light goes out | Weeks later. / One is still scrolling. / Which room are you in? |

**What it costs.** Three pictures, two character sheets and 29 seconds of clip: about $3.20 on
Sume with Seedance 2.5 at 480p, about $6.90 at 720p. No voice is made, so no ElevenLabs key is
needed. The video comes out silent: add the music in the app you post from, or pick a track in
the Music panel.

**What to check before you post.** The clip model has to do two things in one take: fill the
board with notes in shot 1 and put the upstairs light out in shot 3. If a take misses one,
redo that shot's clip (the picture stays). The small robot penguin toy on his desk is the only
sign of Iro; put "Search Iro" in a pinned comment, where it does not cost you viewers.

Two Rooms needed three things no other format had, and any format can now use them:

- **Several lines of text on one silent shot.** A shot may carry `"captions"`: a list of
  `{"text", "at", "to", "y"}`. `at` is when the line comes up (seconds into the shot) and `to`
  when it goes (left out: when the next one comes; the last stays to the end of the shot).
  `y` is how far down the screen it sits, from 0 (the top) to 1 (the bottom); left out, it sits
  where the format's captions sit. A line break in the text is kept. Plain strings work too and
  share the shot evenly. The lines are drawn as written, not in capitals, and each fades in and
  out. A format switches this on with `rules.timed_captions: {max: 8, max_words: 6}`; the
  script editor then has a "Lines on screen" box on every shot. Changing a line needs only the
  assemble step again.
- **Clips as long as their shot.** With `rules.long_clips: true`, a silent shot's clip is asked
  for at the length of the shot's `"seconds"` (rounded up, from 4 to 15) instead of the
  format's `clip_seconds`, and the cost lines count the real seconds. Every other format still
  makes clips of one length.
- **Sped-up shots.** `"speed": 1.25` (up to 2) on a silent moving shot makes its clip that much
  longer (still at most 15 s) and plays it fast, so the shot keeps its length and packs in more
  action, the busy time-lapse look. The script editor has a Speed choice under Clip timing;
  changing it needs a new clip for that shot. With clip sound on, its sound (typing, footsteps)
  is sped up the same way, so it stays with the picture.
  An uploaded clip (**My clip**) is sped up the same way, so make it the longer length.
- **A place the story comes back to.** `"scene": "rooms"` on two shots that are not next to each
  other draws the later one with the earlier one's picture as a reference, so the house stays
  the same house after the office shot in between. (`"same_scene": true` only continues the shot
  right before it.)

The voice step now finishes at once, without asking for a key, when no shot has a spoken line.

## Providers: fal or Sume

Images and video can each run on [Sume](https://sume.com/docs) (the default, about half the
price for the same models) or on [fal.ai](https://fal.ai). Switch them independently in
`config.yaml` or `config.local.yaml`:

```yaml
providers:
  images: sume
  video: fal
```

`default_video_provider` / `default_image_provider` in `config.local.yaml` (from the example
file) are the same settings and win over `config.yaml`, so a `fal` left there keeps fal as your
default. The provider menu on a run's page and on the create screen overrides it for one job.

Sume runs the same models: `nano-banana` for sheets and keyframes (one model id covers
text-to-image and reference-image edits) and `seedance-2-fast` for clips, with the video
settings in the `sume` block (4 s, 480p or 720p, 9:16, no audio). Its prices are Sume's
published rates: $0.039 per image, $0.056246/s at 480p and $0.12096/s at 720p. The step
estimates and the final cost report use the rates of whichever provider made each kind.

Sume caps how many jobs a workspace has in flight (queued and running both count), and
refuses requests over the cap without charging them. VidGen runs up to `sume.max_concurrent`
jobs at once (default 2, Sume's cap for a workspace with no funds added in the last 28 days)
and resends a refused request with the same `Idempotency-Key` after a backoff, for up to
`sume.retry_window_seconds`. A shared reference sheet is uploaded once per run. If one shot
fails, the others still finish and are saved before the step reports the error. With fal,
requests stay one at a time exactly as before.
