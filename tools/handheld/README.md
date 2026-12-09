# Handheld screen replacement (pilot)

A prototype for showing Iro gameplay as if someone filmed their phone, instead
of a fullscreen screen recording. A real handheld shot (the "plate") has a
phone with a green screen; we track that screen and put an Iro library clip on
it frame by frame. The app footage is never redrawn: it is warped onto the
phone and only its light level is adjusted.

Prototype only: nothing in `ugc.py`, the templates or the UI uses it yet.

## Run it

```bash
pip install opencv-python-headless numpy pillow        # once, in any venv
python tools/handheld/fetch_plates.py                  # download the three plates (not in git)
python tools/handheld/track.py                         # only when a plate is new or changed
python tools/handheld/composite.py couch lesson-playthrough-light out/couch.mp4
python tools/handheld/composite.py desk_laptop learn-map-light out/desk.mp4 --end 9.5
python tools/handheld/composite.py window_seat streak-milestone-100-light out/window.mp4 --end 9
```

`composite.py PLATE CLIP OUT` takes any clip id from
`assets/iro-4.0/demo-library/catalog.json`. Options: `--clip-start S` (where in
the clip to begin), `--start S` / `--end S` (trim the plate), `--crop-x X` (move
the vertical crop), `--debug` (draw the tracked quad).

Output: 1080x1920 H.264, at the plate's frame rate, no audio (VidGen adds music
as it does for every other video).

## Files

| File | What it is |
|---|---|
| `plates.json` | The plates: source page, licence, setting, each screen's seed point, device shape and crop width |
| `tracks/<plate>.json` | Per-frame screen corners (committed; regenerate with `track.py`) |
| `track.py` | Finds each green screen per frame and fits a perspective quad |
| `composite.py` | Puts a clip on the tracked screen and writes the vertical MP4 |
| `fetch_plates.py` | Downloads the plates into `assets/handheld/plates/` (gitignored) |

## How it works

**Tracking** (`track.py`). Key the green, keep the green area nearest the
screen's position in the previous frame, take its convex hull (fingers and
printed marks then do not bend it), get four rough corners, then refit each
side as a straight line through its middle 70 % and intersect the sides. That
skips the rounded corners and gives sub-pixel corners. Corners are smoothed
over time with a centred Gaussian, so there is no lag. Measured jitter after
smoothing: 0.4 to 1.4 px at 720p.

**Compositing** (`composite.py`), per frame:

1. A vertical crop of the plate around the phone, scaled to 1080x1920. It is
   fixed, or (`crop_follow_s` in `plates.json`) a slow smoothed pan that
   follows the phone when it drifts, like a camera operator reframing.
2. The clip frame is fitted to the device's screen shape without scaling the
   UI (a taller screen gets the app's own top and bottom colour above and
   below), then gets a status bar and, on modern iPhones, a home indicator.
3. It is warped onto the tracked corners with a perspective transform.
4. The screen's outline is geometry (the tracked quad with the device's
   corner radius, anti-aliased at 4x). The green key only decides where
   something real sits on the glass: a finger or the notch, i.e. a non-green
   area that reaches the screen's edge. Marks printed on the green are covered.
5. Light: a little desaturation, lifted blacks and softer whites (how a
   camera sees a screen), the plate's own shading (a plane fitted to the green
   screen's brightness, 60 % strength), a faint reflection band that stays put
   while the phone moves.
6. Motion blur along the screen's own motion (half-frame shutter), a touch of
   softness to match the 720p plate, green spill removed from the bezel and
   fingers, and one fine grain over the whole frame.

## Plates in this pilot

All three are free Mixkit clips (Mixkit Stock Video Free License: commercial
use and changes allowed, no credit needed, the raw clip may not be passed on).
That is why they are fetched, not committed.

| Plate | Setting | Notes |
|---|---|---|
| `desk_laptop` | Phone held at a desk, takeaway coffee cup behind | The laptop sits outside the vertical crop most of the time; the phone is small in the source, so the crop is tight (330 px of 720p) |
| `couch` | Both hands holding the phone on a couch | Largest screen, an older iPhone shape (16:9, square screen corners), the best of the three |
| `window_seat` | Phone held up by a bright window, plant and glass behind | Stand-in for the café: free stock had no café shot with a green phone screen |

## Limits found

- Every plate is 720p, so the room is upscaled 2.7x to 3.3x and looks soft.
  The phone screen is rendered at full resolution, which keeps the app legible.
  Your own 4K recordings remove this.
- The plates are green-screen stock: the phone screens glow evenly, so there
  are no real reflections to keep; the sheen is added.
- No finger taps on the glass. Plates where a finger touches the screen are
  avoided, because the taps would not match what the app does.
- Render time, one render at a time on this 4-core box: about 10 s per output
  second at 25 fps (desk, couch), about 20 s at 50 fps (window seat), so a
  10-second video takes 1.5 to 3.5 minutes. Plain OpenCV per frame, not yet
  optimised (the alpha and shading work could drop to half resolution).
  Cost per render: $0 (no model calls; the plates are free stock).
