# Keeping the render worker up to date

The render worker (`tools/growth_os_worker.py`) runs on the computer that renders. It asks the
hosted Growth OS for render jobs and makes them with the code that is on that computer. This
file is about that code: how to install it once, how to see which version runs, how it is
updated, and what to do when an update is refused.

Everything here is off, or a dry run, unless you switch it on. Nothing here posts, and nothing
here calls a paid service.

## The short version

```bash
python tools/growth_os_worker.py --check                 # which code is this, can this computer render?
python tools/growth_os_worker_update.py --dry-run        # what would an update do? changes nothing
python tools/growth_os_worker_update.py                  # update: fetch, fast-forward, self-check
```

An update never throws anything away. It only moves forward along the branch (a fast-forward).
With local changes, or with commits the remote does not have, it stops and says what to do.

## The two layouts

VidGen can sit in two places. Every command in this file works in both: the tools look for the
nearest `.git` above VidGen's folder.

| | Today | Target |
| --- | --- | --- |
| The checkout on the rendering computer | VidGen's own repository | The Growth OS repository |
| VidGen's folder | the checkout itself | `vidgen/` inside it |
| Footage, screenshots, mascot art | in git | not in git: copied in once with `tools/media_sync.py` |
| Run commands from | the checkout | `vidgen/` (or as `python vidgen/tools/...`) |
| The commit the worker reports | VidGen's | the Growth OS repository's |
| What an update fetches | VidGen's branch | the Growth OS repository's branch |

Until the cut-over, changes to VidGen are made in VidGen's repository and reach Growth OS
through its `scripts/vidgen-pull.sh`. A worker in the target layout sees a change only after
that pull has been merged and pushed in Growth OS.

## Install the worker once

### In VidGen's own repository (today)

1. Get the code. VidGen has no `main`; the branch in use is the one Growth OS imports
   (`claude/ecstatic-davinci-v0zas0` at the time of writing).
   ```bash
   git clone -b <branch> https://github.com/alexf351/VidGen
   cd VidGen
   ```
2. Python 3.11 or newer, in its own environment, and the packages:
   ```bash
   python -m venv .venv
   .venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
   ```
   Use this environment's `python` for every command below. An update installs changed
   requirements into the Python it is run with.
3. FFmpeg with libx264 (`python main.py doctor` checks it, and the keys for story videos).
4. The music, if jobs will use it: `python tools/music_library/sync.py --clips` (see `CLAUDE.md`).
5. Check: `python tools/growth_os_worker.py --check`. It asks Growth OS nothing and makes nothing.
6. The address and the token, in the terminal the worker runs in, never in a file inside the
   repository: `GROWTH_OS_URL`, `GROWTH_OS_TOKEN` (and `GROWTH_OS_VERCEL_BYPASS` for a preview).
   The first run against the hosted site is described step by step in Growth OS's
   `docs/growth-os/render-worker-hosted-check.md`.
7. Start it, with a name of its own for this computer:
   ```bash
   GROWTH_OS_WORKER_ENABLED=1 python tools/growth_os_worker.py --worker-name <this computer>
   ```

### In the Growth OS repository (target)

1. Clone the Growth OS repository and go into `vidgen/`. It is a private repository, so this
   computer needs to be signed in to GitHub for git (`gh auth login`, or the system's git
   credential manager). The worker's updates use the same sign-in.
2. Steps 2 and 3 above, inside `vidgen/` (`python -m venv .venv` there; `vidgen/.gitignore`
   already keeps `.venv/` out of git).
3. Keep a file `vidgen/.env`, even an empty one. VidGen loads the nearest `.env` above its
   folder; without `vidgen/.env` it would load the dashboard's.
4. The ignore lines must be in the Growth OS repository's top `.gitignore` before any media is
   copied in. They are printed by `python tools/media_sync.py --gitignore`. This is done once,
   in the Growth OS repository, not per computer. `media_sync.py` refuses to copy while they are
   missing.
5. The media that git does not carry there:
   ```bash
   python tools/media_sync.py --check                        # what is missing (reads only)
   python tools/media_sync.py --from <a VidGen checkout>     # a dry run: what would be copied
   python tools/media_sync.py --from <a VidGen checkout> --apply
   ```
   Add `--own` to bring your own folders too (`assets/demos`, `assets/screens/mine`,
   `assets/handheld`, `library`). Add `--link` to link to the old checkout's files instead of
   copying 173 MB; the old checkout then has to stay where it is.
6. The output folder. It holds more than videos: the reaction clips already fetched
   (`_volumereel/`), the spoken lines already paid for (`_ugc/_voices/`), and the worker's job
   list (`_growth_os/worker_jobs.json`, which is what stops a job from being made twice).
   Either move the old `runs/` folder to `vidgen/runs/`, or point at it:
   `VIDGEN_OUTPUT_DIR=<the old runs folder>`.
7. The music: `python tools/music_library/sync.py --clips`, as before. It goes to
   `vidgen/assets/music/`. `media_sync.py` never touches music.
8. Steps 5 to 7 of the first list.

Never run `git clean -x` (or `-X`) in a Growth OS checkout that renders: it deletes ignored
files, and here that is the footage, the music and the output folder.

### What `media_sync.py` copies and what it leaves

It copies the 384 files listed in `tools/media_manifest.json`: the media VidGen's repository
tracks and Growth OS's pull script removes.

| Files | Count | Used by |
| --- | ---: | --- |
| `assets/iro-4.0/demo-library/clips/*.mp4` | 92 | UGC videos (`lib/<id>.mp4`): every shipped template |
| `assets/iro-4.0/demo-library/thumbs/*.jpg` | 92 | the editor's clip picker, the asset catalog |
| `assets/screens/*.mp4`, `*.jpg` | 53 | UGC pieces that name `app/<file>` (legacy 3.x), story videos' app screens |
| `assets/iro.png`, `assets/app_icon.png` | 2 | story videos |
| `assets/mascot-4.0/`, `assets/logos/`, `assets/iro-4.0/raw/` | 96 | penguin videos, the asset catalog |
| `assets/iro-4.0/app-store/`, `assets/archive/`, `tools/record_app/status-bar.png` | 49 | the asset catalog; no render reads them |

A worker that only makes UGC videos needs the first row, the third if a spec names an `app/`
clip, and the fonts (`assets/fonts/`, which are in git in both layouts).

It is a dry run unless `--apply`. It never deletes. A file that is already there is left alone;
one that differs is replaced only with `--update`, and never when the one there is newer. It
never copies `assets/music/`, the output folder, `cache/`, `.env` or `config.local.yaml`.

When media is added to or removed from VidGen's repository, run
`python tools/media_sync.py --write-manifest` and commit the manifest. A test fails until then.

One thing changes for the asset catalog in the target layout: `tools/growth_os_assets.py` says
of each file whether git carries it. Footage copied in by hand is listed as `local_only`, with
no `path`, where VidGen's own repository says `git`. The asset ids are the same.

## Which version runs

- Every start of the worker prints one line:
  `VidGen 8da47fb on <branch>, no local changes; worker version 3, contract growth-os.render-job/v1; VidGen's own repository`
- `python tools/growth_os_worker.py --version` prints that line and stops.
- `python tools/growth_os_worker.py --check` prints it with a check of this computer: the
  modules load, FFmpeg and the encoder are there, the output folder can be written to, a job
  that asks to post is refused, a story without approval is refused, which media is missing.
  It exits with 1 when something is wrong. Missing media is a note, not a failure.
- On Growth OS: while a job runs, the queue page shows
  `Worker says: rendering on this computer (VidGen 8da47fb, worker 3)`. The words stay in the
  job's stored progress. A finished video's creative record carries the short commit as
  `tool_version`.

`+changes` after the commit means tracked files in VidGen's folder were edited on that
computer: the code that runs is not exactly that commit. In the target layout the commit is the
Growth OS repository's, so it also moves when only the dashboard changed.

"worker version" is the worker's own number (`WORKER_VERSION` in the file). It goes up when
what the worker accepts, sends or does changes: 1 UGC and story jobs, 2 Wall of Text specs,
3 version reporting and the update check.

## How updates happen

### By hand

1. Stop the worker (Ctrl-C in its window).
2. `python tools/growth_os_worker_update.py --dry-run` shows what would happen.
3. `python tools/growth_os_worker_update.py` does it:
   - it takes the worker's lock, so no render can start meanwhile;
   - it refuses if tracked files have local changes;
   - `git fetch <remote> <branch>`;
   - `git merge --ff-only`: a fast-forward or nothing;
   - if `requirements*.txt` in VidGen's folder changed, `pip install -r` it; otherwise no pip;
   - it runs `python tools/growth_os_worker.py --check` in a new process, so the new code
     checks itself.
4. Start the worker again.

`--wait` instead of step 1: the update waits until the running worker has stopped, then goes.
`--ref <branch or tag>` follows something other than the checked-out branch's upstream.
`--capabilities ugc` makes the self-check look only at what a UGC-only computer needs.

The only network calls are that one `git fetch` (a dry run: one `git ls-remote`) and, only
when a requirements file changed, pip.

### By itself, between jobs

A worker that keeps asking can look for updates. Off by default.

| `GROWTH_OS_WORKER_AUTO_UPDATE` | What the worker does between jobs |
| --- | --- |
| unset (default) | Never looks |
| `notify` | Looks (`git ls-remote`, nothing is fetched). When the checkout is behind it prints one line, once per new commit, and its next "running" report ends with `; update available: <commit>`, which the queue page shows |
| `apply` | The same look. When behind, it runs the update above while holding its own lock, and if the self-check passes it starts itself again on the new code. If the update is refused it prints why, keeps working on the code it has, and does not try that commit again. If the new code fails its self-check the worker stops with exit code 4 and prints the way back |

It looks after a job, or after finding none, and at most every
`GROWTH_OS_WORKER_UPDATE_MINUTES` (default 30, never under 5). A worker started with `--once`
never looks. A render is never interrupted: the look happens only between jobs.

### In the target layout

The update is a fetch and fast-forward of the whole Growth OS checkout. A commit that touches
only the dashboard still moves the checkout (and the commit the worker reports); it says
`nothing inside vidgen/ changes`, installs nothing, and runs the self-check. Follow a branch
that only gets reviewed work: set `GROWTH_OS_WORKER_UPDATE_REF` if that is not the branch that
is checked out.

## When an update is refused

| It says | Why | What to do |
| --- | --- | --- |
| `a worker is running here` or `a worker is making a video here right now` (exit 3) | Updating the code under a running worker could break the video being made | Stop the worker and run it again, or use `--wait` |
| `tracked file(s) have local changes` (exit 1) | Someone edited VidGen's files on this computer. An update never discards an edit | It prints the three commands: `git stash`, the update, `git stash pop`. Or commit the edits on a branch of your own |
| `this is not a fast-forward` (exit 1) | This checkout has commits the remote does not have | It prints how to see them, and the two commands to keep them under a name and merge by hand. It never rebases or resets |
| `no branch is checked out here` (exit 1) | The checkout sits on a bare commit (for example after going back, below) | `--ref <branch>`, or `git checkout <branch>` first |
| `could not fetch ...` (exit 2) | No network, or this computer may not read the repository | Nothing was changed. Check the network and the GitHub sign-in |
| `refused by git: ...` (exit 1) | Usually a file that is not in git sits where a new tracked file wants to go | Move that file aside and run it again |
| `The new code is in place, but the self-check failed` or `... but pip could not install requirements.txt` (exit 4) | The update went through, and the new code does not pass its check on this computer or its packages did not install | See the next section |

### Going back after a failed self-check

The update prints the exact command, with the commit that ran before:

```bash
git -C "<the checkout>" checkout --detach <previous commit>
python -m pip install -r requirements.txt        # only printed when requirements had changed
```

This checks the previous commit out as it was. Nothing is thrown away: the branch stays on the
new commit, and `git checkout <branch>` returns to it. The update does not go back by itself;
it tells you. The same facts are kept in `<output folder>/_growth_os/worker_update.json`
(previous and current commit, time, whether the check passed), in case the window is gone.

While the previous commit is checked out this way, an update needs `--ref <branch>`, and a
worker with `GROWTH_OS_WORKER_AUTO_UPDATE` set says it cannot tell and does nothing. So a
broken update is not applied again by itself.

## Settings

All environment variables, none required. Unset, the worker and the tools behave as before.

| Variable | Meaning |
| --- | --- |
| `GROWTH_OS_WORKER_AUTO_UPDATE` | `notify` or `apply`, see above. Anything else: never looks |
| `GROWTH_OS_WORKER_UPDATE_MINUTES` | The least minutes between two looks (default 30, never under 5) |
| `GROWTH_OS_WORKER_UPDATE_REMOTE` | The remote's name (default: the checked-out branch's own remote, else `origin`) |
| `GROWTH_OS_WORKER_UPDATE_REF` | The branch or tag to follow (default: the checked-out branch's upstream) |
| `GROWTH_OS_WORKER_SEND_INFO` | `1` also sends the version as a `worker_info` field in the claim and the reports. A Growth OS release that has the worker version on its queue page keeps these six fields from the reports and shows the commit there; an older release ignores the field |
| `VIDGEN_OUTPUT_DIR` | The output folder. `python main.py` and the editor always read it; now `tools/ugc_make.py`, the worker and the update command do too |

Exit codes of `tools/growth_os_worker_update.py`: 0 updated or nothing to do, 1 refused,
2 git is missing or the remote could not be reached, 3 a worker is running here, 4 updated but
the self-check failed.

## Two small fixes that came with this

- `python main.py doctor` no longer creates the output folder while checking it. When the
  folder is not there yet it checks the folder it would be made in.
- `tools/ugc_make.py` and the worker now follow `VIDGEN_OUTPUT_DIR`. Before, a UGC video made
  by either went to `runs/` in the repository even when the variable pointed elsewhere, while
  a story video and the editor followed it. With the variable unset nothing changes.
  `output_dir` in `config.local.yaml` is still read only by `python main.py` and the editor.

## Not verified

- **Windows.** Nothing here was run on Windows. The lock is the one the worker already had
  (it has a Windows branch); starting again after an update uses a child process there, so the
  old process stays in the background until the new one ends; `--link` falls back to copying
  when Windows refuses to make links.
- **A real remote.** The tests use repositories on the same disk. A fetch from GitHub with a
  sign-in, and a private repository, were not tried.
- **pip.** The install step is replaced in the tests; `pip install -r` itself was not run by
  an update.
- **Shallow clones.** A checkout made with `--depth` can look like "not a fast-forward". The
  message says so and names `git fetch --unshallow`. Not tried.
- **Growth OS does not store the version as data.** It keeps the words in the report's message.
  Showing a version for an idle worker, or as a field, needs a change in Growth OS.
- **The asset catalog in the target layout** was run on a copy made for the tests, not against
  the hosted site.
