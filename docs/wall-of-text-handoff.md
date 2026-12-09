# Wall of Text UGC format: handoff for Growth OS

Branch: `claude/vidgen-wall-of-text` (from `claude/zen-cannon-jicw6q` at `51b7644`).
Growth OS was not touched. Nothing was posted. No paid generation was used (the
background clip is existing VolumeReel footage, no voice).

## What it is

A second UGC format beside Hook + Demo: one long block of text (up to 2,200 characters,
paragraph breaks kept) over one reaction or lifestyle clip that loops, 9 s by default, no
app footage, no voiceover. Same editor, same renderer, same music picker.

## Files

| File | Change |
| --- | --- |
| `ugc_text.py` | `wall_of_text` preset (bold white, 6 px black outline, centred, no box); `WALL_TEXT_MAX` 2200; automatic font fit; paragraph gaps; `wall_report()` (size, lines, reading time, problems, warnings). The other presets render pixel-identical to before; `TEXT_MAX` stays 160. |
| `ugc.py` | Video-level `format` (`hook_demo` default, `wall_of_text`), `wall`, `duration`; piece `loop` (`off`, `loop`, `pingpong`); `wall_info()`; produce refuses text that runs off the frame. Hook + Demo specs save, key and render exactly as before. |
| `server.py` | `format`, `wall`, `duration` on create and update; the text preview route returns the wall report. |
| `ui/app.js`, `ui/app.css` | Format choice on the UGC home; the Wall of Text panel (text box, character count, reading time, warnings, size, line spacing, outline, width, position, length). |
| `tools/ugc_make.py` | `--text`, `--text-file`, `--duration`; prints the fitted size and warnings; output JSON carries `format` and `wall`. |
| `assets/ugc-templates/mei-wall-of-text.json` | Mei (`mina`) at her desk, `mina-tired-633`, pingpong loop, 9 s. |
| `CLAUDE.md`, `AGENTS.md` | One bullet in the UGC section. |

## For Duet (CLI)

```bash
python tools/ugc_make.py --template mei-wall-of-text --text-file story.txt
python tools/ugc_make.py --spec spec.json
# spec.json: {"template": "mei-wall-of-text", "name": "...", "wall": {"text": "..."},
#             "duration": 10, "music": {"pick": {"category": "cinematic"}}}
```

Any persona works: `{"persona": "terrence", "format": "wall_of_text", "timeline": [{"type":
"reaction", "clip": "<terrence clip>", "loop": "pingpong"}], "wall": {"text": "..."}}`.

## The one change Growth OS needs

Done in the merge that brought this format onto the Growth OS branch: a Wall of Text video's
record has `format` `ugc_wall_of_text`, `hook_text` the first 160 characters of the text,
`caption_style` `wall_of_text`, and the whole text with its size, lines and reading time in
`tool_data.wall`. The render worker's check accepts `format`, `wall` and `duration` in a `ugc`
job. Tests: `tests/test_growth_os_creative_meta.py`, `tests/test_growth_os_worker.py`. What
follows is the note as it was handed over.

`growth_os/creative_meta.py`, `ugc_record` (about line 585 on
`claude/ecstatic-davinci-v0zas0`) labels every UGC video `ugc_reaction` or `ugc`. A Wall of
Text video's state carries `"format": "wall_of_text"`, its text in `state["wall"]["text"]`
and the fitted size in `state["wall_info"]["size"]`. Suggested:

```python
format=("ugc_wall_of_text" if state.get("format") == "wall_of_text"
        else "ugc_reaction" if first.get("type") == "reaction" else "ugc"),
```

and, for a wall video, take `hook_text` from `state["wall"]["text"]` (first 160 characters is
fine for the hook field) and `caption_style` = `"wall_of_text"`. Hook + Demo states have no
`format` key, so they keep today's labels.
