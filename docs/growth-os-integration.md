# VidGen and Growth OS

How VidGen (this repository: local Python and FFmpeg) connects to Growth OS (the hosted
dashboard). The rule under all of it: **videos are made on this computer and stay on this
computer.** Growth OS gets small JSON records about them. Nothing renders in a hosted function,
no video or audio file is uploaded, and nothing here posts.

Three pieces exist today. All are additive and all are off, or silent, until switched on.

| Piece | Where | Contract | On by default |
|---|---|---|---|
| Creative metadata record | `growth_os/creative_meta.py`, `tools/growth_os_meta.py` | `growth-os.creative/v1` | The file beside the video: yes (`GROWTH_OS_META=0` turns it off). Sending it: no |
| Asset catalog | `tools/growth_os_assets.py` | `growth-os.assets/v1` | Only when run by hand. Sending it: no |
| Render worker | `tools/growth_os_worker.py` | `growth-os.render-job/v1` (below) | No: a dry run unless `GROWTH_OS_WORKER_ENABLED=1` |

Settings, all environment variables, none of them required:

| Variable | Meaning |
|---|---|
| `GROWTH_OS_URL`, `GROWTH_OS_TOKEN` | The dashboard's address and a bearer token. Nothing is sent unless both are set. The token is only ever put in the `Authorization` header |
| `GROWTH_OS_VERCEL_BYPASS` | Only for a Vercel preview behind Vercel's sign-in: the project's "Protection Bypass for Automation" secret. When set it is sent as the `x-vercel-protection-bypass` header on every call, and nowhere else (never in a URL, a message or a file). Unset, the requests are exactly what they were before |
| `GROWTH_OS_META` | `0` stops the record being written at the end of a render |
| `GROWTH_OS_WORKSPACE`, `GROWTH_OS_AGENT` | The record's `workspace` (default `iro`) and `agent` |
| `GROWTH_OS_WORKER_ENABLED` | `1` lets the worker claim and make jobs. Anything else is a dry run |
| `GROWTH_OS_WORKER_MAX_CHARS` | The worker's own ceiling on new spoken characters in one job, even with approval (default 2000) |
| `GROWTH_OS_WORKER_UNAPPROVED_CHARS` | New spoken characters a job may cost with no approval (default 0) |
| `GROWTH_OS_WORKER_AUTO_UPDATE` | `notify` or `apply`: a worker that keeps asking looks between jobs whether its code is behind. Unset: it never looks. See `docs/worker-update.md` |
| `GROWTH_OS_WORKER_UPDATE_MINUTES`, `GROWTH_OS_WORKER_UPDATE_REMOTE`, `GROWTH_OS_WORKER_UPDATE_REF` | How often it looks (default 30 minutes, never under 5), and which remote and branch or tag it follows (default: the checked-out branch's upstream) |
| `GROWTH_OS_WORKER_SEND_INFO` | `1` adds a `worker_info` field to the claim and the reports (below). Growth OS keeps it from the reports and shows the commit on its queue page; a release older than that ignores it |

Which code a worker runs, how it is updated, and the media a worker needs when VidGen sits
inside the Growth OS repository: `docs/worker-update.md`. Opening the editor from another
device of yours: `docs/private-network-editor.md`.

Every call to Growth OS goes through `growth_os/client.py`: a 10 second timeout, one retry on a
network error or a 5xx answer, and a failure is a warning on stderr, never an error.

A redirect is never followed, and a web page where JSON belongs is a failure, not an empty
success. A Vercel preview answers every request that has no Vercel login, API calls included,
with its sign-in page; the tools then say `Vercel's sign-in answered, not Growth OS` and name
`GROWTH_OS_VERCEL_BYPASS`. Before this, a sign-in redirect was followed with the bearer token
attached, the worker read the page as "no job is waiting", and the asset export printed "sent".

## (a) Render jobs: `growth-os.render-job/v1`

Growth OS holds a queue of render jobs. A worker on the computer that has VidGen asks for one,
makes it with VidGen's own functions, and reports back. The worker always calls Growth OS;
Growth OS never calls the worker, so the computer needs no open port.

### Claim

```
POST {GROWTH_OS_URL}/api/v1/render-jobs/claim
Authorization: Bearer {GROWTH_OS_TOKEN}          token scope: render:work
{ "worker": "vidgen-worker", "capabilities": ["ugc", "story"] }
```

Answers:

- `204`, or `200` with `{"job": null}`: no job is waiting.
- `200` with one job, never more (the job itself, or `{"job": {...}}`):

```json
{
  "job_id": "job_8f3a",
  "kind": "ugc",
  "spec": { },
  "source": { "finding_id": "find_77", "concept_id": "con_9" },
  "requested_by": "the person or agent who asked",
  "approved_spend": false,
  "spend_cap": { "elevenlabs_characters": 300 },
  "production_id": "optional: the production id Growth OS wants the record to carry",
  "lease_expires_at": "2026-12-09T12:30:00Z"
}
```

| Field | Rule |
|---|---|
| `job_id` | Required. 1 to 128 of `A-Z a-z 0-9 . _ : -`, starting with a letter or digit |
| `kind` | `ugc` or `story`. Anything else is refused (`unsupported_kind`) |
| `spec` | For `ugc`: exactly what `python tools/ugc_make.py --spec` takes (`ugc.make`): `name`, `persona`, `template`, `timeline`, `music`, `mix`, for a Wall of Text video `format`, `wall` and `duration`, and the optional `growth_os` block. A timeline piece may carry `speed` (0.5 to 4); the record keeps it per piece in `tool_data.pieces` as `speed` and `plays_seconds`. For `story`: what a run's `run.json` holds and `python main.py new` takes: `premise`, `format`, `cast`, `engine`, `captions`, `screens`, `ready_script`, `length`, `music`, `growth_os`. A field outside these lists is refused (`invalid_spec`) |
| `source` | Optional. `finding_id` and `concept_id` are copied into the record's `source` |
| `approved_spend` | Optional. Only the JSON value `true` counts. See (b) |
| `spend_cap` | Optional. `elevenlabs_characters`: the most new spoken characters this job may cost |
| `production_id` | Optional (8 to 120 of `a-z 0-9 -`). Without it the record's id is `vidgen-job-<job id, lower case>` |
| anything else | Ignored, unless its name asks for posting. See (b) |

The worker changes one thing in the spec before making it: it writes the `growth_os` block
(`finding_id`, `concept_id`, `production_id`) so the record points back to the job.

### Status

```
POST {GROWTH_OS_URL}/api/v1/render-jobs/{job_id}/status
{ "schema": "growth-os.render-job/v1", "worker": "vidgen-worker",
  "status": "running" | "succeeded" | "failed",
  "message": "short text or null",
  "code": null | "asks_to_post" | "spend_not_approved" | "over_spend_cap" | "invalid_spec"
               | "invalid_job" | "unsupported_kind" | "render_failed" | "interrupted",
  "production": { the growth-os.creative/v1 record },      only with "succeeded"
  "local_path": "runs/_ugc/<video id>/final.mp4" }          only with "succeeded"
```

- `running` is sent once before the render starts and again every 60 seconds while it runs.
  Its `message` names the code that renders: `rendering on this computer (VidGen 8da47fb,
  worker 3)`, with `+changes` after the commit when tracked files were edited on that computer,
  and `; update available: <commit>` when the worker was told to look and found its checkout
  behind. Growth OS stores the message with the job's progress and its queue page shows it, so
  no change to the contract was needed.
- With `GROWTH_OS_WORKER_SEND_INFO=1` the claim and every report also carry
  `"worker_info": {"commit", "dirty", "branch", "layout", "worker_version", "update"}`
  (`layout` is `standalone`, `subfolder` or `no-git`; `update` is `"available"` or null). It is
  outside `growth-os.render-job/v1` until Growth OS accepts it: today the server reads the
  fields it knows and drops this one, which is why it is off by default.
- `succeeded` carries the whole creative metadata record. `local_path` is the file's place under
  VidGen's output folder, relative, the same string as `production.outputs[0].path`.
- **The rendered file is never uploaded.** Growth OS stores the record and the path. No request
  in this contract carries video or audio bytes, and the worker has no code that would send any.
- Messages never contain a folder of the worker's computer.
- When records are switched on and Growth OS is configured, the render's own hook also sends
  the same record to `POST /api/v1/productions`. Growth OS should treat the two as the same
  production (same `production_id` and `revision`).

### Idempotency and the lease

What Growth OS should do:

- A claim gives the job to that worker name under a **lease**. A claim by the same worker while
  the lease holds returns the **same job**, not a new one.
- Every `running` status extends the lease. The worker sends one every 60 seconds, so a lease
  of 5 minutes survives a missed beat or two. A UGC render takes seconds to a few minutes; a
  story video can take much longer, which is what the beats are for.
- When a lease runs out with no final status, the job goes back to the queue.
- `succeeded` and `failed` are final and repeatable: the same final status sent twice changes
  nothing. A status for a job whose lease moved elsewhere should get `409`.

What the worker does:

- It keeps every job's outcome in `<output folder>/_growth_os/worker_jobs.json`. A job that is
  handed out again is **answered from that file and never made twice**, whatever its outcome.
- If the `running` report is not accepted, it does not start. Nothing was made, so the job can
  simply be handed out again.
- If the final report does not get through, the outcome stays in the file marked unsent, and
  the next pass sends it before asking for new work.
- If the worker stops in the middle of a render, the job is reported `failed` with code
  `interrupted` the next time it is handed out. It is not made again on its own, so a paid call
  is never repeated without someone queueing a new job.
- One working worker per output folder. A second one started while the first is still working
  does nothing and exits with code 3 (`_growth_os/worker.lock`, held while a worker works and
  freed when it ends, a crash included). Without it the second worker read the first one's job
  as "left by a crash" and reported it `failed` while it was still being made. A dry run takes
  no lock.
- Give each rendering computer its own `--worker-name`. Growth OS hands a worker that asks
  again its own job back, so two computers with one name can both be given the same job and
  both make it.

### Failures

| What happens | Result |
|---|---|
| Growth OS cannot be reached, or answers 5xx | One retry, then a warning. Exit code 2. Nothing is made |
| The job is refused (posting, spend, a spec the make functions would not accept) | `failed` with the code and the reasons. Nothing is made, nothing is spent |
| The render raises (a missing clip, FFmpeg, a service down) | `failed`, code `render_failed`, the error text. Whatever the pipeline wrote stays in the output folder |
| The record cannot be written beside the video | The video is still made; the worker builds the record in memory and reports it |
| The job list file cannot be written | A warning; the job is still made and reported |

Exit codes of `tools/growth_os_worker.py`: 0 nothing to do or the job was done, 1 the job was
refused or failed, 2 Growth OS could not be reached or is not configured, 3 another worker is
already working in this output folder, 4 the worker updated itself
(`GROWTH_OS_WORKER_AUTO_UPDATE=apply`) and the new code failed its self-check.
`python tools/growth_os_worker.py --check` (the self-check: asks Growth OS nothing, makes
nothing) exits 0 or 1; `--version` prints one line.

### A job can never post

There is no posting step in this contract and none in the worker: it does not import
`postbridge.py` or the server, and a job with a posting field is refused before anything runs.
Posting stays where it is today: a person presses Post in the editor (`music_ok` asked), or an
agent using the Post Bridge connector names the music rights issues to the owner and gets a yes
first (`CLAUDE.md`, "Rights before posting"). A finished render job changes none of that.

## (b) What a job may not ask for without a person

**Anything that posts: never.** A field named `post`, `posts`, `publish`, `schedule`,
`scheduled_at`, `social_accounts`, `accounts`, `postbridge`, `auto_post`, `tiktok_draft`,
`music_ok`, `upload`, `share` (and names starting `post_`, `publish_`, `schedule_`, `upload_`),
at any depth of the job, refuses the whole job with code `asks_to_post`. No approval changes
this. The `growth_os` block's `platform` and `account` are allowed: they say where a video is
meant for and trigger nothing.

**Paid calls: only with the owner's yes.**

| What the spec asks for | Cost | Rule |
|---|---|---|
| A spoken line (`"say"` on a piece) not spoken before | ElevenLabs characters, once; then cached | Refused (`spend_not_approved`) unless `"approved_spend": true`. With it, refused (`over_spend_cap`) if the new characters are more than `spend_cap.elevenlabs_characters` or the worker's `GROWTH_OS_WORKER_MAX_CHARS` |
| A spoken line already in the cache | Nothing | Allowed |
| Any `story` job | The script, image, video and voice services, or the Claude Code engine | Refused unless `"approved_spend": true`. VidGen has no estimate before the run, so there is no cap to hold it to: the approval is for the whole video |
| A reaction clip not on this computer yet | A VolumeReel download, once (a licence key, a rate limit, no charge per clip that the repository records) | Allowed |
| App clips, text overlays, a library track that is already synced | Nothing | Allowed |

`approved_spend` must be the JSON value `true`. The worker cannot see who set it: it trusts the
token it claims with. So **Growth OS must only ever set it from an action of the owner**, never
from an agent's request and never as a default. A UGC job with no spoken line needs no approval.

The worker never syncs the music library. A job naming a track that is not on this computer
fails with the same message `ugc.make` gives.

## (c) What stays exactly as it is

Nothing that existed before was renamed, moved or given a new default.

- **Commands and files.** Every command, flag, output file name and exit code is unchanged.
  `tools/growth_os_assets.py` and `tools/growth_os_worker.py` are new files that nothing imports.
- **The local editor** (`python main.py ui`, `127.0.0.1` only). Unchanged. Its Post writes one
  extra note (the Post Bridge post id in the record) after the post has succeeded.
- **The pipelines.** Four places gained one guarded call each: the end of `ugc.produce`, of
  the assemble step, of the Claude Code engine's render, and after `ugc.add_post` in the server.
  Each is wrapped so that any failure prints one `[growth-os] warning:` line on stderr and the
  render carries on. With `GROWTH_OS_META=0` they do nothing.
- **New files in the output folder** (already gitignored): `final.mp4.growthos.json` beside a
  video, `growthos.spec.json` when a spec named a template or carried a `growth_os` block,
  `_growth_os/productions.json`, and `_growth_os/worker_jobs.json` and `_growth_os/worker.lock`
  once the worker has run.
- **Templates and specs.** A spec may carry a `growth_os` block; `ugc.make` passes over it.
- **The private music library.** Not read, not copied, not synced by any of this. The asset
  catalog lists the tracks from `tools/music_library/catalog.json` alone and gives each a
  locator in the private repository. `assets/music/` is never written to.
- **Footage.** The catalog references each file where it is. Nothing is moved or uploaded.
- **Not hooked yet:** Contrast, choice stories, lessons and the penguin videos write no record
  on their own. `python tools/growth_os_meta.py <video>` writes one for any finished file, with
  null for what it cannot know.

## (d) Bringing VidGen into the consolidated repository

### What depends on where the code sits

VidGen finds its own files from the location of its Python files, not from the folder a
command is run in. That is why it can move under `vidgen/` without code changes.

| Depends on | Examples | After the move |
|---|---|---|
| The repository root, taken from `__file__` | `common.py:13` (`ROOT`), `common.py:15-16` (`config.yaml`, `config.local.yaml`), `format_loader.py:31` (`formats/`), `format_loader.py:251` (`skills/`), `ugc.py:46-51,81` (`assets/...`), `music.py:44` (`assets/music`), `code_engine.py:49` (`cache/code_engine`), `tools/ugc_make.py:50`, `tools/music_library/sync.py:40`, `tools/music_library/pick.py:30-31` | Works as is: the root becomes `vidgen/` |
| Flat imports (`import ugc`, `import common`) | `main.py` relies on its own folder being first on the path; each tool adds the root itself (`tools/ugc_make.py:51`) | Works when run as `python vidgen/main.py ...` or from inside `vidgen/`. It is not a package: `import vidgen.ugc` from other code will not work without packaging work |
| The working directory | Nothing in the pipelines. Only `skills/famous-reel-editor/scripts/transcribe.py:40` looks for `.env` in it | Nothing to do |
| `.env` lookup | `main.py:689` calls `load_dotenv()`, which searches upward from `main.py`'s folder | **Check this.** If `vidgen/.env` is missing, a `.env` at the consolidated root (Growth OS's own) would be loaded into VidGen. Keep a `vidgen/.env`, even an empty one |
| Absolute paths | None in tracked files. `config.local.example.yaml:23` shows one as an example. `output_dir` and `ffmpeg_path` may be absolute in a person's `config.local.yaml` (`common.py:162`, `common.py:480`) | Nothing to do |
| git | `growth_os/creative_meta.py:88` and `tools/growth_os_assets.py:89` read the short commit for `tool_version`; the catalog asks `git ls-files` what is tracked | Both work inside a subfolder. `tool_version` becomes the consolidated repository's commit |
| Paths inside records | `outputs[].path`, `local_path`, and the catalog's `path` are relative to VidGen's root | They stay relative to `vidgen/`, not to the consolidated root. Growth OS should store them as "relative to the VidGen root" |

### Folders git does not carry (`.gitignore`)

`runs/` (every video, the reaction and voice caches, the Growth OS notes), `.env`,
`config.local.yaml`, `assets/music/` (the audio), `assets/demos/`, `assets/screens/mine/`,
`assets/handheld/` (stock plates), `library/` (the character library), `cache/` (node packages,
sound effects, previews), `characters_cache/`, `.venv/`. A subtree import brings none of them.
They must be **moved by hand on the computer that has them**, into the same places under
`vidgen/`. `vidgen/.gitignore` comes along with the import and keeps working, because its rules
are relative to its own folder.

The consolidated repository's import also leaves out the media VidGen's own repository tracks
(384 files, 173 MB: the app clips, their thumbnails, the legacy screens, the mascot art).
`python tools/media_sync.py --check` lists what is missing in a checkout, and
`python tools/media_sync.py --from <a VidGen checkout> --apply` copies it in; it needs ignore
lines in the consolidated repository's top `.gitignore` first and prints them with
`--gitignore`. `docs/worker-update.md` has the steps.

The audio stays in its private repository. Do not add it to the consolidated one.

### Environment variables

| Variable | Read at |
|---|---|
| `ANTHROPIC_API_KEY`, `FAL_KEY`, `ELEVENLABS_API_KEY`, `SUME_API_KEY`, `VOLUMEREEL_API_KEY`, `POSTBRIDGE_API_KEY` | `common.py:19-21` (also settable as `keys:` in `config.local.yaml`), `steps/voice.py:34`, `fal_api.py:17`, `sume_api.py:52`, `volumereel.py:26`, `postbridge.py:24` |
| `VIDGEN_FFMPEG_PATH`, `VIDGEN_FFPROBE_PATH`, `VIDGEN_OUTPUT_DIR`, `VIDGEN_IMAGE_PROVIDER`, `VIDGEN_VIDEO_PROVIDER` | `common.py:23-26` |
| `GITHUB_TOKEN` or `GH_TOKEN` (the music library; `VIDGEN_AUDIO_TOKEN` by the convention in `CLAUDE.md`) | `tools/music_library/sync.py:71-73` |
| `GROWTH_OS_URL`, `GROWTH_OS_TOKEN`, `GROWTH_OS_VERCEL_BYPASS` | `growth_os/client.py` (`URL_VAR`, `TOKEN_VAR`, `BYPASS_VAR`) |
| `GROWTH_OS_META`, `GROWTH_OS_WORKSPACE`, `GROWTH_OS_AGENT` | `growth_os/creative_meta.py:69,340,343` |
| `GROWTH_OS_WORKER_ENABLED`, `GROWTH_OS_WORKER_UNAPPROVED_CHARS`, `GROWTH_OS_WORKER_MAX_CHARS`, `GROWTH_OS_WORKER_AUTO_UPDATE`, `GROWTH_OS_WORKER_UPDATE_MINUTES`, `GROWTH_OS_WORKER_SEND_INFO` | `tools/growth_os_worker.py` (`ENABLED_VAR` and the constants beside it) |
| `GROWTH_OS_WORKER_UPDATE_REMOTE`, `GROWTH_OS_WORKER_UPDATE_REF` | `tools/growth_os_worker_update.py` (`REMOTE_VAR`, `REF_VAR`) |
| `VIDGEN_ALLOWED_HOSTS`, `VIDGEN_FRAME_ANCESTORS`, `VIDGEN_EDITOR_BIND` (the editor only) | `editor_access.py` |

None of these belong in Vercel. VidGen's keys stay on the computer that renders.

### What it needs installed

- Python 3.11 or newer (`README.md`).
- FFmpeg and ffprobe, built with libass and libx264 (`python main.py doctor` checks).
- `pip install -r requirements.txt`: anthropic, python-dotenv, PyYAML, fal-client, requests,
  Pillow, fastapi, uvicorn, sse-starlette. `pytest` for the tests (not in `requirements.txt`).
- Only for some formats: Node.js 20+ and npm, and the `claude` command (the Claude Code
  engine, `code_engine.py:143-166`); Blender (`blender_engine.py:67-68`).
- Only for the music library: `gh`, or a token (`tools/music_library/sync.py`).
- The Growth OS pieces use the standard library only, plus PyYAML and Pillow which VidGen
  already needs.

### The import, keeping history

In the consolidated repository, on a new branch, with a clean working tree:

```bash
git remote add vidgen https://github.com/alexf351/VidGen
git fetch vidgen
git subtree add --prefix=vidgen vidgen <branch to import>      # no --squash: the history comes with it
```

This adds every VidGen commit to the consolidated history and one merge commit that places the
files under `vidgen/`. Later changes made in the old repository can be pulled the same way:

```bash
git subtree pull --prefix=vidgen vidgen <branch>
```

One limit to know: the old commits still name files without the `vidgen/` prefix, so
`git log -- vidgen/ugc.py` shows only the import commit. The older history of a file is read
with `git log <import commit>^2 -- ugc.py`.

If per-file history under the new path matters more than keeping the old commit ids, rewrite
a fresh clone first and merge that instead (needs `git-filter-repo`):

```bash
git clone https://github.com/alexf351/VidGen vidgen-import && cd vidgen-import
git filter-repo --to-subdirectory-filter vidgen
cd ../consolidated
git remote add vidgen-import ../vidgen-import && git fetch vidgen-import
git merge --allow-unrelated-histories vidgen-import/<branch>
```

Then, on the computer that renders:

1. Move the gitignored folders listed above into `vidgen/`.
2. Run `python vidgen/main.py doctor`, `python -m pytest vidgen/tests -q`,
   `python vidgen/tools/ugc_make.py --list`, and make one template video.
3. Keep the old repository read-only until that works.

Things to decide before the import, not after:

- **VidGen is public; the consolidated repository presumably is not.** Moving in is safe.
  Publishing anything back out needs the same care as today (no audio, no keys, no home paths).
- **Vercel must not build `vidgen/`.** It holds about 175 MB of tracked media. Set the
  project's root directory to the dashboard's folder, or ignore `vidgen/` in the build.
- The consolidated repository grows by VidGen's whole history (the media included).

### What must be re-pointed

| What | Today | After |
|---|---|---|
| Commands in agent instructions | `python main.py ...`, `python tools/ugc_make.py ...`, `python tools/music_library/sync.py` (`CLAUDE.md`, `AGENTS.md`, `README.md`) | Prefix with `vidgen/`, or say "run from `vidgen/`". Both work |
| `CLAUDE.md` and `AGENTS.md` | At the repository root, which is where Claude Code reads them | They land in `vidgen/`. Claude Code reads a subfolder's `CLAUDE.md` only when working in that folder. Either start VidGen sessions in `vidgen/`, or add a short pointer to the root `CLAUDE.md` ("for video work read `vidgen/CLAUDE.md` first") |
| Paths written inside those notes | `assets/music/`, `assets/ugc-templates/`, `tools/music_library/catalog.json`, `assets/iro-4.0/demo-library/catalog.json` | Correct relative to `vidgen/`. Wrong if read from the root |
| Format skills | `skills/<name>/` found by `format_loader.py:251` | Move with the code. No change |
| Skills held outside the repository (an agent's own skills that call VidGen by path, such as a Post Bridge drafting skill) | Whatever checkout path they name | Every such path needs `vidgen/` added. They are not in this repository, so they were not checked |
| Scheduled or standing agents (Duet, the VidGen agent) | Clone `alexf351/VidGen` and work at its root | Point them at the consolidated repository and the `vidgen/` folder; their music token setup is unchanged |
| The worker | `python tools/growth_os_worker.py` | `python vidgen/tools/growth_os_worker.py` |
| Growth OS | Stores `local_path` relative to the VidGen root | Unchanged, as long as it keeps treating the path that way |

## (e) Not verified

- **Tried against Growth OS on one computer, not the hosted site.** With the dashboard's
  `claude/growth-os-intelligence` branch running locally on a test database:
  `tools/growth_os_assets.py --send` stored 482 assets (a second run changed nothing), and
  `tools/growth_os_worker.py --once` claimed a UGC job, made the video with FFmpeg, and its
  report stored the creative record. A queued job that asked to post was failed by the server
  and never handed out. `/productions/{id}/publications` was checked from the dashboard's own
  test suite, not from VidGen. The hosted site has none of these endpoints until that branch
  is deployed and its migration applied.
- **The lease lives on the Growth OS side**: 300 seconds, renewed by every `running` report,
  a job handed out 3 times with no final status is failed (`abandoned`). See the dashboard's
  `docs/growth-os/render-jobs.md`.
- **Who may set `approved_spend`** is enforced by Growth OS alone. The worker cannot check it.
- **No paid or outside service was called.** No spoken line was made, no reaction clip
  downloaded, no story video made, nothing posted, no music synced. The story path of the
  worker ran only with the make functions replaced; the UGC path ran for real with one app
  clip, no voice and no music.
- **The reaction clip rule.** A VolumeReel download is treated as free because the repository
  records a licence key and a rate limit and no price. If downloads are metered, they belong
  under the approval rule.
- **Story cost has no cap.** VidGen estimates a story's cost after it is made, so the worker
  cannot hold a story job to an amount.
- **The Post Bridge link** was tested with the posting function replaced, and only for
  VidGen's own Post. A post made through the Post Bridge connector by an agent does not pass
  through VidGen, so nothing links it.
- **The import.** `git subtree add` was tried in a scratch repository from a shallow copy:
  the tests passed from inside `vidgen/` and the commands ran. It was not tried against the real
  consolidated repository, with full history, or on Windows. The `git filter-repo` route was not
  run. The `.env` lookup is read from python-dotenv's code, not tried.
- **Licences.** The asset catalog repeats what the repository records. It records no licence
  for the Iro footage, the mascot, the screenshots or the voices, so those say `unknown`. Whether
  they should say `owned` is the owner's call.
- **`assets/screens/`.** `ugc.py:47` calls the folder legacy 3.x recordings; its own
  `library.yaml` says it was regenerated from Iro 4.0 footage. The catalog reports both and
  decides neither.
- **This environment** has no fastapi, anthropic or fal-client installed, so the editor's Post
  test is skipped here unless fastapi is added, and nothing that needs those packages was run.
