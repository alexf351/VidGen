/* VidGen editor: a single-page frontend for the local API (server.py). No build step. */
"use strict";

// Fallback prices, used only if /api/config has no "prices" (an older server). They mirror
// config.yaml (fal.* and sume.* image_cost / video_cost_per_second, elevenlabs.cost_per_1k_chars).
const RATES = {
  fal: { image: 0.0398, video: { "480p": 0.1125, "720p": 0.2419 } },
  sume: { image: 0.039, video: { "480p": 0.056246, "720p": 0.12096 } },
  voicePer1k: 0.22,
  talkPerSecond: 0.0562,
  songPerMinute: 0.30,
};
// Upper-bound guess for a full run when a format reports no limits (an older server).
const NEW_RUN_GUESS = { images: 30, sheets: 6, clips: 8, voiceChars: 650 };
const PREMISE_MAX = 2000;                // characters the premise box accepts
const STEPS = ["script", "images", "video", "voice", "assemble"];
const ACTIVE = new Set(["queued", "running"]);

const S = {
  config: null, formats: [], runs: [], jobs: [],
  run: null, runId: null, stamps: {}, selected: new Set(),
  draft: null, draftFor: null, saveErrors: null, afterSave: null, moved: null,
  provider: "", viewJob: null, viewPinned: false, es: null,
  jobStatus: new Map(), jobsLoaded: false, doctor: null,
  chars: [], charsLoaded: false, storyDraft: null, storyFor: null, storyErrors: null,
  voices: null, voicesError: null, preview: null,
  lookOpen: new Set(),         // shots whose Picture and motion editor is open
  runTab: {},                  // run id -> "shots" | "script": the tab open on that video's page
  studioQuery: "",             // what is typed in the format search box
  screens: [], screenGroups: [],   // the app screenshot library (GET /api/screens)
  logText: [],                 // the lines of the log on show, as they came (for Copy log)
  musicPlayer: null,           // the Music panel's one <audio>, kept while the page is drawn again
};
const CODE_STEPS = ["story", "scenes", "voice", "render"];

// ------------------------------------------------------------------ helpers
function h(tag, props, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "style") el.style.cssText = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "html") throw new Error("no html");
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
const $ = (sel) => document.querySelector(sel);

// Line icons, drawn inline (no icon font, no network). icon("check", 14) -> an <svg>.
const ICONS = {
  plus: ["M12 5v14", "M5 12h14"], check: ["M20 6L9 17l-5-5"], x: ["M18 6L6 18", "M6 6l12 12"],
  search: ["M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16z", "M21 21l-4.3-4.3"],
  "chevron-left": ["M15 18l-6-6 6-6"], "chevron-up": ["M18 15l-6-6-6 6"], "chevron-down": ["M6 9l6 6 6-6"],
  "arrow-right": ["M5 12h14", "M12 5l7 7-7 7"],
  alert: ["M12 9v4", "M12 17h.01", "M10.3 3.9L1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"],
  external: ["M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6", "M15 3h6v6", "M10 14L21 3"],
  download: ["M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4", "M7 10l5 5 5-5", "M12 15V3"],
  star: ["M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21l1.2-6.8-5-4.9 6.9-1z"],
  grid: ["M3 3h7v7H3z", "M14 3h7v7h-7z", "M14 14h7v7h-7z", "M3 14h7v7H3z"],
  text: ["M4 6h16", "M4 12h16", "M4 18h10"],
  phone: ["M8 2h8a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2z", "M11 18h2"],
  play: ["M7 4v16l13-8z"],
  volume: ["M11 5L6 9H2v6h4l5 4V5z", "M15.5 8.5a5 5 0 0 1 0 7", "M18.8 5.6a9.5 9.5 0 0 1 0 12.8"],
  stop: ["M7 7h10v10H7z"],
  moon: ["M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"],
  sun: ["M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10z", "M12 1v2", "M12 21v2", "M4.2 4.2l1.4 1.4", "M18.4 18.4l1.4 1.4", "M1 12h2", "M21 12h2", "M4.2 19.8l1.4-1.4", "M18.4 5.6l1.4-1.4"],
  trash: ["M3 6h18", "M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2", "M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6", "M10 11v6", "M14 11v6"],
};
function icon(name, size = 16) {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  for (const [k, v] of Object.entries({ viewBox: "0 0 24 24", width: size, height: size, fill: "none", stroke: "currentColor",
    "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", class: "ic" })) svg.setAttribute(k, v);
  for (const d of ICONS[name] || []) { const p = document.createElementNS(NS, "path"); p.setAttribute("d", d); svg.append(p); }
  return svg;
}
const usd = (n) => (n == null ? "–" : n < 0.01 && n > 0 ? "<$0.01" : `$${n.toFixed(2)}`);
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;

function when(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const s = (Date.now() - d) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function errText(detail) {
  if (!detail) return "The request failed and the server gave no reason. The window VidGen was started from has the details.";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ");
  if (detail.message) return detail.message;
  return JSON.stringify(detail);
}

async function api(method, path, body) {
  const opts = { method, headers: {} };
  if (method !== "GET") {
    opts.headers["content-type"] = "application/json";
    opts.body = JSON.stringify(body ?? {});
  }
  const res = await fetch(path, opts);
  let data = null;
  try { data = await res.json(); } catch { /* empty */ }
  if (!res.ok) {
    const err = new Error(errText(data && data.detail));
    err.status = res.status; err.detail = data && data.detail;
    throw err;
  }
  return data;
}

function toast(msg, kind = "") {
  const t = h("div", { class: `toast ${kind}`, role: "status" }, msg);
  $("#toasts").append(t);
  setTimeout(() => t.remove(), kind === "bad" ? 7000 : 4000);
}

function bust(url, runId) {
  if (!url) return null;
  const stamp = S.stamps[runId] || (S.stamps[runId] = Date.now());
  return `${url}${url.includes("?") ? "&" : "?"}t=${stamp}`;
}

// ---------------------------------------------------------------- modal
function confirmDialog({ title, text, rows = [], note, ok = "Run", total, danger = false }) {
  return new Promise((resolve) => {
    const root = $("#modal-root");
    const close = (v) => { root.replaceChildren(); document.removeEventListener("keydown", key); resolve(v); };
    // Enter confirms, except for something that cannot be undone: there the button has to be pressed.
    const key = (e) => { if (e.key === "Escape") close(false); if (e.key === "Enter" && !danger) close(true); };
    document.addEventListener("keydown", key);
    const okBtn = h("button", { class: `btn ${danger ? "danger" : "primary"}`, onclick: () => close(true) }, ok);
    const cancelBtn = h("button", { class: "btn ghost", onclick: () => close(false) }, "Cancel");
    root.replaceChildren(h("div", { class: "modal-back", onclick: (e) => e.target === e.currentTarget && close(false) },
      h("div", { class: "modal", role: "dialog", "aria-modal": "true", "aria-label": title },
        h("h2", {}, title),
        text && h("p", {}, text),
        rows.length ? h("div", { class: "est" },
          rows.map(([k, v]) => h("div", {}, h("span", {}, k), h("span", {}, typeof v === "number" ? usd(v) : v))),
          total !== undefined && h("div", { class: "total" }, h("span", {}, "Estimated"), h("span", {}, usd(total)))) : null,
        note && h("div", { class: "note" }, note),
        h("div", { class: "actions" },
          cancelBtn, okBtn))));
    (danger ? cancelBtn : okBtn).focus();
  });
}

// ------------------------------------------------------------ estimates
function providerFor(kind, choice) {
  const c = choice || S.provider;
  if (c) return c;
  return (S.config && S.config.providers.default[kind]) || "sume";
}
// The clip quality the page is pricing for: the video being looked at or made (S.quality),
// else the config's.
function resolution() { return S.quality || (S.config && S.config.video.resolution) || "480p"; }
const QUALITY = [["480p", "Standard", "480p"], ["720p", "Sharp", "720p, about twice the clip cost"]];
function clipSeconds(formatName) {
  const f = S.formats.find((x) => x.name === formatName);
  return (f && f.clip_seconds) || (S.config && S.config.video.clip_seconds) || 4;
}
function prices() {
  const p = S.config && S.config.prices;
  if (!p) return RATES;
  return { fal: { image: p.fal.image, video: p.fal.video_per_second },
           sume: { image: p.sume.image, video: p.sume.video_per_second }, voicePer1k: p.voice_per_1k_chars,
           talkPerSecond: p.talking_per_second ?? RATES.talkPerSecond, songPerMinute: p.song_per_minute ?? RATES.songPerMinute };
}
function imageRate(choice) { return prices()[providerFor("images", choice)].image; }
// The video model whose prices the estimates use: this video's or the create screen's choice,
// else the config's (video_model.py on the server).
function videoModel() { return S.videoModel || (S.config && S.config.video.model) || null; }
function videoRate(choice) {
  const prov = providerFor("video", choice);
  const m = videoModel(), all = S.config && S.config.prices && S.config.prices.video_models;
  const v = (m && all && all[m] && all[m][prov]) || prices()[prov].video;
  return v[resolution()] ?? Object.values(v)[0];
}
function modelTitle(id) {
  const m = ((S.config && S.config.video.models) || []).find((x) => x.id === id);
  return m ? m.title : "the model in your config";
}
function imageCost(n, choice) { return n * imageRate(choice); }
function clipCost(n, formatName, choice) { return n * clipSeconds(formatName) * videoRate(choice); }
function voiceCost(chars) { return (chars / 1000) * prices().voicePer1k; }
function talkCost(seconds) { return seconds * prices().talkPerSecond; }
function songCost(seconds) { return (seconds / 60) * prices().songPerMinute; }
// Spoken seconds from words (about 2.6 words a second), for talking-clip estimates.
const talkSecondsOf = (text) => (text || "").split(/\s+/).filter(Boolean).length / 2.6 + 0.3;

function targetShots(run, step, only) {
  const shots = run.shots;
  const pick = only ? shots.filter((s) => only.includes(s.n)) : shots;
  if (step === "images") return pick.filter((s) => drawsImage(s) && (only || !s.image));
  if (step === "video") return pick.filter((s) => s.kind !== "card" && s.kind !== "app_screen" && (s.shot.animate || s.shot.talk) && (only || !s.clip));
  if (step === "voice") return pick.filter((s) => (s.kind === "shot" || s.kind === "letter" || s.kind === "app_screen") && (s.shot.vo_line || "").trim() && (only || !s.audio));
  return [];
}

function drawsImage(s) {
  return (s.kind === "shot" || s.kind === "montage" || s.kind === "flash" || s.kind === "letter") && !!(s.shot.image_prompt || "").trim();
}

function missingSheets(run, shots) {
  const need = new Set(shots.flatMap((s) => s.shot.characters || []));
  return run.characters.filter((c) => need.has(c.id) && !c.sheet).length;
}

function estimateStep(run, step, only) {
  const fmt = run.format;
  if (step === "script") {
    return { rows: [["Claude writes the shot list", "a few cents"]], total: undefined,
      note: run.script ? "This replaces the current script.json (and your edits)." : null };
  }
  const shots = targetShots(run, step, only);
  if (step === "images") {
    const sheets = missingSheets(run, shots);
    const rows = [[`${plural(shots.length, "keyframe")}${sheets ? ` + ${plural(sheets, "sheet")}` : ""} × ${usd(imageRate())} (${providerFor("images")})`,
      imageCost(shots.length + sheets)]];
    return { rows, total: imageCost(shots.length + sheets), count: shots.length + sheets,
      note: sheets ? "Sheets for locked characters with a reference image (Iro) cost nothing; counted anyway." : null };
  }
  if (step === "video") {
    const p = providerFor("video");
    const talking = shots.filter((s) => s.shot.talk), moving = shots.filter((s) => !s.shot.talk);
    const secs = talking.reduce((a, s) => a + talkSecondsOf(s.shot.vo_line), 0);
    const rows = [];
    if (moving.length) rows.push([`${plural(moving.length, "clip")} × ${clipSeconds(fmt)}s × ${usd(videoRate())}/s (${p}, ${resolution()})`, clipCost(moving.length, fmt)]);
    if (talking.length) rows.push([`${plural(talking.length, "talking clip")}, ~${Math.round(secs)}s of speech (fal)`, talkCost(secs)]);
    if (!rows.length) rows.push(["no clips to make", 0]);
    const total = clipCost(moving.length, fmt) + talkCost(secs);
    return { rows, total, count: shots.length,
      note: talking.length ? "Talking clips make their voice line first if it is missing (ElevenLabs, a cent or two)." : null };
  }
  if (step === "voice" && run.song) {
    const secs = run.script.shots.reduce((a, s) => a + talkSecondsOf(s.vo_line), 0) + 4;
    return { rows: [[`one song, ~${Math.round(secs)}s (ElevenLabs Music) + lyric timing`, songCost(secs)]],
      total: songCost(secs), count: 1, note: "A song is one piece: the whole song is made again. Music needs a paid ElevenLabs plan." };
  }
  if (step === "voice" && run.clip_sound) {
    // Clips speak for themselves: nothing is spoken here. Each line is found in its own clip
    // (a short listen, a fraction of a cent) and that stretch of the clip becomes the line.
    const own = shots.filter((s) => s.clip && s.kind === "shot" && !s.shot.talk);
    const other = shots.filter((s) => !own.includes(s));
    const otherChars = other.reduce((a, s) => a + s.shot.vo_line.length, 0);
    const allChars = shots.reduce((a, s) => a + s.shot.vo_line.length, 0);
    const rows = [];
    if (own.length) rows.push([`${plural(own.length, "line")} read from ${own.length === 1 ? "its" : "their"} own clip (no voice is added)`, 0.01]);
    if (other.length) rows.push([`${plural(other.length, "line")} with no clip to read, ${otherChars} characters (ElevenLabs)`, voiceCost(otherChars)]);
    return { rows, total: (own.length ? 0.01 : 0) + voiceCost(otherChars), count: shots.length,
      note: own.length ? `The voices are the clips' own. Only a line its clip does not say is spoken by the ElevenLabs voice instead (${usd(voiceCost(allChars))} if that were every line).` : null };
  }
  if (step === "voice") {
    const chars = shots.reduce((a, s) => a + s.shot.vo_line.length, 0);
    return { rows: [[`${plural(shots.length, "line")}, ${chars} characters (ElevenLabs)`, voiceCost(chars)]],
      total: voiceCost(chars), count: shots.length };
  }
  return null;     // assemble / recast: local, free
}

function estimateReroll(run, shot) {
  const sheets = missingSheets(run, [shot]);
  const rows = [[`1 keyframe${sheets ? ` + ${plural(sheets, "sheet")}` : ""} (${providerFor("images")})`, imageCost(1 + sheets)]];
  let total = imageCost(1 + sheets);
  if (shot.shot.talk) {
    const secs = talkSecondsOf(shot.shot.vo_line);
    rows.push([`1 talking clip, ~${Math.round(secs)}s (fal)`, talkCost(secs)]);
    total += talkCost(secs);
  } else if (shot.shot.animate) {
    rows.push([`1 clip × ${clipSeconds(run.format)}s (${providerFor("video")}, ${resolution()})`, clipCost(1, run.format)]);
    total += clipCost(1, run.format);
  }
  return { rows, total };
}

// Upper bound for a whole video in a format, from its limits: every shot drawn, the most
// animated clips it allows, the longest script it allows (about 6 characters a spoken word).
// The limits a video of this format runs to at this length (the format's own when not given).
function lengthLimits(f, length) {
  const l = f && length ? (f.lengths || []).find((x) => x.id === length) : null;
  return l ? l.limits : f && f.limits;
}
function formatSize(formatName, length) {
  const f = S.formats.find((x) => x.name === formatName);
  const L = lengthLimits(f, length);
  if (!L) return { ...NEW_RUN_GUESS, guess: true };
  const flashes = L.flashes ? L.flashes[1] : 0;     // an image each; a clip each too when the format's flashes move
  const still = L.flashes_move ? 0 : flashes;
  const images = L.letter ? 4 : L.story_shots[1] + (L.montage ? L.montage[1] : 0) + flashes - (L.cards ? L.cards[0] : 0);
  return { images, sheets: L.letter ? 0 : f.locked_cast.length + 2, clips: L.animate_all ? images - still : (L.max_animated_shots ?? 8),
    voiceChars: L.song ? 0 : L.vo_words[1] * 6,
    talkSeconds: L.talking ? L.vo_words[1] / 2.6 : 0,
    songSeconds: L.song ? L.vo_words[1] / 2 + 5 : 0 };
}
// A ready-made script's shot list is known, so its cost is a figure and not an upper bound.
function estimateReady(formatName, choice, e) {
  const f = S.formats.find((x) => x.name === formatName);
  const L = (f && f.limits) || {};
  const clips = L.animate_all ? e.drawn - (L.flashes_move ? 0 : e.flashes) : Math.min(e.animated, L.max_animated_shots ?? 8);
  const sheets = e.cast.length;
  const rows = [
    ["Script (ready-made, nothing sent to Claude)", "free"],
    [`${e.drawn} keyframes + up to ${sheets} character sheets (${providerFor("images", choice)})`, imageCost(e.drawn + sheets, choice)],
    clips ? [`${clips} clips × ${clipSeconds(formatName)}s (${providerFor("video", choice)}, ${resolution()})`, clipCost(clips, formatName, choice)] : null,
    e.chars ? [`${e.chars} characters of voice`, voiceCost(e.chars)] : null,
  ].filter(Boolean);
  return { rows, total: rows.reduce((a, [, v]) => a + (typeof v === "number" ? v : 0), 0) };
}
function estimateNew(formatName, choice, length) {
  const g = formatSize(formatName, length);
  const rows = [
    ["Script (Claude)", "a few cents"],
    [`up to ${g.images} keyframes + ~${g.sheets} sheets (${providerFor("images", choice)})`, imageCost(g.images + g.sheets, choice)],
    g.clips ? [`up to ${g.clips} clips × ${clipSeconds(formatName)}s (${providerFor("video", choice)}, ${resolution()})`, clipCost(g.clips, formatName, choice)] : null,
    g.talkSeconds ? [`up to ~${Math.round(g.talkSeconds)}s of talking clips (lip-synced on fal)`, talkCost(g.talkSeconds)] : null,
    g.songSeconds ? [`a ~${Math.round(g.songSeconds)}s song (ElevenLabs Music)`, songCost(g.songSeconds)] : null,
    g.voiceChars ? [`up to ~${g.voiceChars} characters of voice`, voiceCost(g.voiceChars)] : null,
  ].filter(Boolean);
  const total = rows.reduce((a, [, v]) => a + (typeof v === "number" ? v : 0), 0);
  return { rows, total };
}

// ------------------------------------------------------------- actions
function runBusy(runId) {
  return S.jobs.some((j) => j.run_id === runId && ACTIVE.has(j.status));
}

async function submit(promise, label) {
  try {
    const r = await promise;
    toast(`${label}: queued`, "ok");
    await refreshJobs();
    if (r && r.job_id) watchJob(r.job_id, true);
    openDrawer(true);
    return r;
  } catch (e) {
    toast(`${label}: ${e.message}`, "bad");
    return null;
  }
}

function providerBody() { return S.provider || null; }

// Every job reads the SAVED script. With unsaved edits, save them first (or stop), so a reroll or a
// redo never makes the shot from the old text. Returns the run to use, or null to stop.
async function saveFirst(run) {
  if (!(S.draft && S.draftFor === run.run_id && draftChanged().size)) return run;
  const n = draftChanged().size;
  const ok = await confirmDialog({ title: "Save your script changes first?", ok: "Save and continue",
    text: `You have unsaved changes to ${plural(n, "shot")}. Rerolls and redos use the saved script, so they would still use the old text. Save now, then this runs.` });
  if (!ok) return null;
  await saveScript(run);
  if (S.saveErrors) { toast("The script has errors; fix them in Script and editing, then try again.", "bad"); return null; }
  return S.run && S.run.run_id === run.run_id ? S.run : run;
}

async function runStep(run, step, only) {
  run = await saveFirst(run);
  if (!run) return;
  if (only) {
    const applies = targetShots(run, step, only).map((s) => s.n);
    const skipped = only.filter((n) => !applies.includes(n));
    if (!applies.length) {
      toast(`None of those shots ${step === "video" ? "are animated" : step === "voice" ? "have dialogue" : "have an image"}.`);
      return;
    }
    if (skipped.length) toast(`Skipping ${plural(skipped.length, "shot")} with no ${step === "video" ? "clip" : step === "voice" ? "dialogue" : "image"}: ${skipped.join(", ")}`);
    only = applies;
  }
  const est = estimateStep(run, step, only);
  const what = only ? `${step} for ${only.length === 1 ? "shot" : "shots"} ${only.join(", ")}` : `the ${step} step`;
  if (est) {
    if (est.count === 0 && !only) {
      toast(`Nothing to generate: every ${step === "images" ? "keyframe" : step === "video" ? "clip" : "line"} exists. Select shots to redo them.`);
      return;
    }
    const ok = await confirmDialog({ title: `Run ${what}?`, rows: est.rows, total: est.total, note: est.note,
      text: only ? (step === "video" && run.clip_sound
          ? "The selected shots are generated again. Lines spoken in them are then read again from the new clips, so there is no need to redo their voice."
          : "The selected shots are generated again.") : "Shots that already have output are skipped." });
    if (!ok) return;
  }
  releaseMedia();        // a clip still open in the page cannot be replaced on Windows
  await submit(api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/step`,
    { step, only: only || null, provider: providerBody() }), `${step}`);
}

// A video made from a ready-made script that has been improved since: say what an update would
// change and offer it (ready_update.py on the server). Nothing is generated by the update itself.
function scriptUpdateNotice(run, busy) {
  const u = run.script_update;
  if (!u) return null;
  const bits = [];
  if (u.pictures.length) bits.push(`${plural(u.pictures.length, "shot")} new or redrawn`);
  if (u.added.length > u.pictures.length) bits.push(`${plural(u.added.length - u.pictures.length, "card")} added`);
  if (u.clips.length) bits.push(`${plural(u.clips.length, "shot")} with a new movement or line`);
  if (u.removed.length) bits.push(`${plural(u.removed.length, "old shot")} taken out`);
  const what = bits.length ? bits.join(", ") : "small changes that need nothing made again";
  const go = async () => {
    const ok = await confirmDialog({ title: `Update this video to the latest "${u.title}"?`, ok: "Update this video",
      rows: [["Shots that keep their picture, clip and line", String(u.kept - u.clips.length)],
        ["Shots that keep their picture and get a new clip", String(u.clips.length)],
        ["Shots that are new or drawn again", String(u.pictures.length)],
        ["Old shots taken out", String(u.removed.length)]],
      text: "The video gets the ready-made script as it is now. Everything that did not change is kept, under its new shot number.",
      note: "Nothing is generated by this. Afterwards press Finish the video: it makes what is new and shows the cost first. Changes you made to this video's script by hand are replaced by the script's own version." });
    if (!ok) return;
    releaseMedia();        // a clip still open in the page cannot be renamed on Windows
    try {
      await api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/update-script`, {});
      toast("Updated. Press Finish the video to make what is new.");
    } catch (e) { toast(e.message, "bad"); }
    await loadRun(run.run_id);
  };
  return h("div", { class: "notice update-notice", role: "status" },
    h("div", {}, h("b", {}, `"${u.title}" has been improved since this video was made. `), `${sayIt(what)}; ${u.kept - u.clips.length} of its shots stay exactly as they are.`),
    h("button", { class: "btn small primary", type: "button", disabled: busy, onclick: go }, "Update this video"));
}

// Clothes worded two ways inside one scene (steps/script.py clothes_drift): the pictures would
// come back with two outfits. Shown until the video is finished; fixing the words is free.
function continuityNotice(run) {
  const lines = run.continuity || [];
  if (!lines.length) return null;
  const drawn = run.shots.some((s) => s.image && drawsImage(s));
  const short = (t) => t.replace(/ Use the same words in every shot of a scene, or the picture comes back with different clothes\.$/, "")
    .replace(/ Each picture is drawn from its own words, so name every piece and its colour in full instead of pointing at an earlier shot\.$/, " Name every piece and its colour in full.");
  return h("div", { class: "notice update-notice continuity-notice", role: "status" },
    h("div", {}, h("b", {}, `Clothes are worded differently in ${lines.length === 1 ? "one place" : `${lines.length} places`}. `),
      "Each picture is drawn from its own words, so the same person can come back in different clothes within one scene. "
      + (drawn ? "Put the words right in the script, then redraw those shots." : "Put the words right before drawing the pictures: editing the script is free."),
      h("ul", {}, lines.slice(0, 5).map((t) => h("li", {}, short(t).replace(/^s/, "S"))), lines.length > 5 ? h("li", {}, `and ${lines.length - 5} more`) : null)),
    h("button", { class: "btn small primary", type: "button", onclick: () => { S.runTab[run.run_id] = "script"; renderMain(); } }, "Open the script"));
}

// Keyframes that came back in another shape than 9:16 (run_status.off_shape on the server).
function shapeNotice(run, busy) {
  const off = run.shots.filter((s) => s.shape);
  if (!off.length) return null;
  const ns = off.map((s) => s.n);
  // Shots with no picture yet go along: a scene's first shot has to be there before the shots
  // drawn from it, and the job draws them in that order.
  const missing = run.shots.filter((s) => drawsImage(s) && !s.image).map((s) => s.n);
  const all = [...ns, ...missing].sort((a, b) => a - b);
  return h("div", { class: "notice update-notice", role: "status" },
    h("div", {}, h("b", {}, `${ns.length === 1 ? `Shot ${ns[0]}'s picture is` : `${ns.length} pictures are`} not 9:16. `),
      `${ns.length === 1 ? "It" : `Shots ${ns.join(", ")}`} came back ${off[0].shape}${off.some((s) => s.shape !== off[0].shape) ? " or another wrong shape" : ""} from the picture service. `
      + "The video crops the sides of such a picture to fill the screen, so what stands at the edges is cut off."
      + (missing.length ? ` ${missing.length === 1 ? `Shot ${missing[0]} has` : `Shots ${missing.join(", ")} have`} no picture yet and ${missing.length === 1 ? "is" : "are"} drawn in the same go.` : "")),
    h("button", { class: "btn small primary", type: "button", disabled: busy, onclick: () => rerollMany(run, all) },
      all.length === 1 ? "Reroll it" : missing.length ? `Redo these ${all.length}` : `Reroll these ${all.length}`));
}

// Everything that is still missing, then the cut, as one job (commands.finish on the server).
async function finishRun(run) {
  const rows = []; let total = 0; const notes = [];
  for (const step of ["images", "video", "voice"]) {
    const est = estimateStep(run, step);
    if (est && est.count) { rows.push(...est.rows); total += est.total || 0; if (est.note) notes.push(est.note); }
  }
  rows.push(["Assemble the video", "free"]);
  const ok = await confirmDialog({ title: "Finish this video?", rows, total, ok: "Finish the video",
    text: "Makes what is still missing (pictures, clips, voices), then assembles the video. Everything already made is kept.",
    note: notes.join(" ") || null });
  if (!ok) return;
  releaseMedia();        // a clip still open in the page cannot be replaced on Windows
  await submit(api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/finish`, { provider: providerBody() }), "the rest of the video");
}

// "I listened to this clip and it says the line": take the shot's voice from its clip whatever
// the word finder made of it (on = false takes that back and lets the word finder judge again).
async function useClipVoice(run, n, on = true) {
  const ok = await confirmDialog({ title: on ? `Use the clip's own voice for shot ${n}?` : `Check shot ${n}'s clip by ear again?`, ok: on ? "Use it" : "Check it",
    text: on ? "For when you have played the clip and it says the line, but VidGen heard something else. The words found in the clip are taken as the line, and the video uses the clip's own voice and lips. No new clip is made."
      : "The words in the clip are compared with the line again, and the added voice is used if they differ." });
  if (!ok) return;
  try {
    await api("PUT", `/api/runs/${encodeURIComponent(run.run_id)}/shots/${n}/clip-voice`, { on });
  } catch (e) { toast(e.message, "bad"); return; }
  releaseMedia();
  await submit(api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/step`,
    { step: "voice", only: [n], provider: providerBody() }), "voice");
}

async function reroll(run, shot) {
  run = await saveFirst(run);
  if (!run) return;
  shot = run.shots.find((x) => x.n === shot.n) || shot;
  const est = estimateReroll(run, shot);
  const ok = await confirmDialog({ title: `Reroll shot ${shot.n}?`, rows: est.rows, total: est.total,
    text: shot.shot.talk ? "A new keyframe and a new talking clip." : shot.shot.animate ? "A new keyframe and a new clip." : "A new keyframe." });
  if (!ok) return;
  releaseMedia();
  await submit(api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/reroll`,
    { shot: shot.n, provider: providerBody() }), `reroll shot ${shot.n}`);
}

// Reroll every selected shot as one job: new pictures (drawn side by side), then new clips.
async function rerollMany(run, shots) {
  run = await saveFirst(run);
  if (!run) return;
  const picked = run.shots.filter((s) => shots.includes(s.n) && drawsImage(s));
  if (!picked.length) { toast("None of the selected shots has a picture to redo.", "bad"); return; }
  const ns = picked.map((s) => s.n);
  const img = estimateStep(run, "images", ns), vid = estimateStep(run, "video", ns);
  const rows = [...((img && img.rows) || []), ...((vid && vid.rows) || []).filter(([k]) => k !== "no clips to make")];
  const total = ((img && img.total) || 0) + ((vid && vid.total) || 0);
  const ok = await confirmDialog({ title: `Reroll ${ns.length === 1 ? "shot" : `${ns.length} shots`} ${ns.join(", ")}?`, ok: "Reroll", rows, total,
    text: `A new picture for each, then a new clip where the shot moves${run.clip_sound ? ", and its line read again from the new clip" : ""}. They are made together, not one after another.` });
  if (!ok) return;
  releaseMedia();
  S.selected.clear();
  await submit(api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/reroll-many`,
    { shots: ns, provider: providerBody() }), `reroll shots ${ns.join(", ")}`);
}

async function recast(run) {
  const ok = await confirmDialog({ title: "Recast this run?", ok: "Recast",
    text: "Copies the format's current locked-character descriptions into script.json and deletes their stale reference sheets. No API calls; the log lists the shots to regenerate." });
  if (!ok) return;
  await submit(api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/recast`, {}), "recast");
}

// ---------------------------------------------------------------- data
async function loadBasics() {
  const [config, formats] = await Promise.all([api("GET", "/api/config"), api("GET", "/api/formats")]);
  S.config = config; S.formats = formats;
  await Promise.all([loadChars(), loadScreens()]);
}
// ------------------------------------------------------------ app screens
// The app screenshot library (app_assets.py): the real screens a video's demo beat can show.
async function loadScreens() {
  try { const r = await api("GET", "/api/screens"); S.screens = r.screens; S.screenGroups = r.groups; }
  catch { S.screens = S.screens || []; S.screenGroups = S.screenGroups || []; }
  const n = $("#screen-count"); if (n) n.textContent = S.screens.length ? String(S.screens.length) : "";
}
function screenFor(path) { return (S.screens || []).find((x) => x.path === path) || null; }
function screenTitle(path) { const e = screenFor(path); return e ? e.title : String(path || "").split("/").pop(); }

// Play a recording over its picture while the pointer is on it.
function hoverPlay(box, src) {
  if (!src) return;
  let video = null;
  box.addEventListener("mouseenter", () => {
    if (!video) { video = h("video", { class: "hover-clip", muted: true, loop: true, playsinline: true, preload: "auto", src }); video.muted = true; box.append(video); }
    box.classList.add("playing"); video.currentTime = 0; video.play().catch(() => {});
  });
  box.addEventListener("mouseleave", () => { box.classList.remove("playing"); if (video) video.pause(); });
}

// The library as groups of tiles. opts: isOn(path), orderOf(path), onPick(entry) for a picker;
// onGone(path) after one of your own screenshots is removed. Returns the element; it redraws itself.
function screenGrid(opts = {}) {
  const box = h("div", { class: "sgroups" });
  let adding = false, removing = null, busy = false, error = "";
  const tile = (e) => {
    const on = opts.isOn ? opts.isOn(e.path) : false;
    const order = on && opts.orderOf ? opts.orderOf(e.path) : 0;
    const pic = h("span", { class: "stile-pic" + (e.wide ? " wide" : "") },
      e.url ? h("img", { src: e.url, alt: "", loading: "lazy" }) : h("span", { class: "stile-none" }, "missing"),
      e.wide ? h("span", { class: "stile-wide", title: "A wide screen: the video shows it on a laptop the hero is watching" }, "laptop") : null,
      e.clip_url ? h("span", { class: "stile-moves", title: "A recording: the screen moves in the video" }, icon("play", 11), `${Math.round(e.seconds)}s`) : null,
      on ? h("span", { class: "stile-check" }, order ? String(order) : icon("check", 13)) : null);
    hoverPlay(pic, e.clip_url);
    const body = [
      pic,
      h("span", { class: "stile-title" }, e.title),
      h("span", { class: "stile-shows" }, e.shows || "No description yet")];
    const main = opts.onPick
      ? h("button", { class: `stile${on ? " on" : ""}`, type: "button", title: e.shows || e.title, "aria-pressed": on ? "true" : "false",
        onclick: () => { opts.onPick(e); draw(); } }, body)
      : h("div", { class: "stile", title: e.shows || e.title }, body);
    if (!e.mine) return main;
    if (removing === e.path) {
      return h("div", { class: "stile-wrap" }, main, h("div", { class: "stile-ask" },
        h("span", {}, "Remove it?"),
        h("button", { class: "btn small danger", type: "button", disabled: busy, onclick: async () => {
          busy = true; draw();
          try {
            await api("DELETE", `/api/screens/mine/${encodeURIComponent(e.path.split("/").pop())}`);
            await loadScreens();
            if (opts.onGone) opts.onGone(e.path);
          } catch (err) { toast(err.message, "bad"); }
          busy = false; removing = null; draw();
        } }, "Remove"),
        h("button", { class: "btn small ghost", type: "button", onclick: () => { removing = null; draw(); } }, "Keep")));
    }
    return h("div", { class: "stile-wrap" }, main,
      h("button", { class: "stile-del", type: "button", title: "Remove this screenshot", "aria-label": `Remove ${e.title}`,
        onclick: () => { removing = e.path; draw(); } }, icon("x", 13)));
  };
  const addForm = () => {
    const file = h("input", { type: "file", accept: "image/png,image/jpeg,image/webp,video/mp4,video/quicktime,video/webm,.mov,.mp4,.m4v,.webm", "aria-label": "Screenshot or recording file" });
    const title = h("input", { type: "text", maxlength: "60", placeholder: "Streak screen", "aria-label": "Name" });
    const shows = h("input", { type: "text", maxlength: "240", placeholder: "a 30-day streak with the flame and the week row", "aria-label": "What it shows" });
    const go = h("button", { class: "btn primary small", type: "submit", disabled: busy }, busy ? "Adding…" : "Add screenshot");
    file.addEventListener("change", () => {
      const f = file.files[0];
      if (f && !title.value.trim()) title.value = f.name.replace(/\.[a-z0-9]+$/i, "").replace(/[_-]+/g, " ").slice(0, 60);
    });
    return h("form", { class: "sadd", onsubmit: async (ev) => {
      ev.preventDefault();
      const f = file.files[0];
      if (!f) { error = "Choose a screenshot or a screen recording first."; draw(); return; }
      if (!title.value.trim()) { error = "Give it a short name."; draw(); return; }
      const isVideo = /^video\//.test(f.type) || /\.(mov|mp4|m4v|webm)$/i.test(f.name);
      if (isVideo && f.size > 80 * 1024 * 1024) { error = "That recording is over 80 MB. Trim it on your phone first; a few seconds is all a video uses."; draw(); return; }
      busy = true; error = ""; go.disabled = true; go.textContent = isVideo ? "Adding the recording…" : "Adding…";
      try {
        const added = await api("POST", "/api/screens", { title: title.value, shows: shows.value, [isVideo ? "video" : "image"]: await readFile(f) });
        await loadScreens();
        adding = false;
        toast(`Added ${added.title}`, "ok");
      } catch (err) { error = err.message; }
      busy = false; draw();
    } },
      h("div", { class: "sadd-title" }, "Add your own screenshot or recording"),
      h("label", { class: "sadd-field" }, "A phone screenshot (PNG or JPG), or a screen recording (MP4 or MOV, up to 12 seconds are used). A wide one, from a computer, is shown on a laptop.", file),
      h("label", { class: "sadd-field" }, "Name", title),
      h("label", { class: "sadd-field" }, "What it shows, so the script writer knows when to use it", shows),
      error ? h("div", { class: "field-note warn" }, error) : null,
      h("div", { class: "sadd-actions" }, go,
        h("button", { class: "btn ghost small", type: "button", onclick: () => { adding = false; error = ""; draw(); } }, "Cancel")));
  };
  function draw() {
    const kids = [];
    for (const g of S.screenGroups || []) {
      const rows = (S.screens || []).filter((e) => e.group === g.id);
      if (!rows.length && g.id !== "mine") continue;
      kids.push(h("section", { class: "sgroup" },
        h("h3", { class: "sgroup-title" }, g.title, rows.length ? h("span", { class: "muted" }, String(rows.length)) : null),
        g.id === "mine" && !rows.length && !adding ? h("p", { class: "sgroup-note" },
          "Nothing here yet. Add a screenshot or a screen recording from your phone and it can go in any video.") : null,
        h("div", { class: "sgrid" }, rows.map(tile),
          g.id === "mine" && !adding ? h("button", { class: "stile add", type: "button", onclick: () => { adding = true; error = ""; draw(); } },
            h("span", { class: "stile-pic" }, icon("plus", 24)),
            h("span", { class: "stile-title" }, "Add your own"),
            h("span", { class: "stile-shows" }, "A screenshot or a screen recording from your phone")) : null),
        g.id === "mine" && adding ? addForm() : null));
    }
    box.replaceChildren(...kids);
  }
  draw();
  return box;
}

// Choose app screens in a dialog. max 1: one screen (always returns one). max > 1: up to max,
// and none is a fine answer ("let the writer choose"). Resolves to the paths, or null on cancel.
function screenPicker({ title, text, max = 1, selected = [], allowEmpty = false }) {
  return new Promise((resolve) => {
    const root = $("#modal-root");
    let picks = selected.filter((p) => screenFor(p));
    const close = (v) => { root.replaceChildren(); document.removeEventListener("keydown", key); resolve(v); };
    const key = (e) => { if (e.key === "Escape") close(null); };
    document.addEventListener("keydown", key);
    const count = h("span", { class: "spick-count" });
    const okBtn = h("button", { class: "btn primary", type: "button", onclick: () => close(picks) });
    const clearBtn = allowEmpty ? h("button", { class: "btn ghost", type: "button", onclick: () => { picks = []; sync(); gridBox.replaceChildren(makeGrid()); } }, "Clear") : null;
    const sync = () => {
      if (clearBtn) clearBtn.classList.toggle("hidden", !picks.length);
      count.textContent = max > 1 ? `${picks.length} of ${max} picked` : picks.length ? screenTitle(picks[0]) : "";
      okBtn.textContent = !picks.length ? "Let the writer choose" : picks.length === 1 ? "Use this screen" : `Use these ${picks.length}`;
      okBtn.disabled = !picks.length && !allowEmpty;
    };
    const makeGrid = () => screenGrid({
      isOn: (p) => picks.includes(p),
      orderOf: (p) => (max > 1 ? picks.indexOf(p) + 1 : 0),
      onPick: (e) => {
        if (picks.includes(e.path)) picks = allowEmpty || max > 1 ? picks.filter((p) => p !== e.path) : picks;
        else if (max === 1) picks = [e.path];
        else if (picks.length < max) picks = [...picks, e.path];
        else toast(`This format shows at most ${max}. Unpick one first.`, "bad");
        sync();
      },
      onGone: (p) => { picks = picks.filter((x) => x !== p); sync(); },
    });
    const gridBox = h("div", {}, makeGrid());
    sync();
    root.replaceChildren(h("div", { class: "modal-back", onclick: (e) => e.target === e.currentTarget && close(null) },
      h("div", { class: "modal wide", role: "dialog", "aria-modal": "true", "aria-label": title },
        h("div", { class: "modal-head" }, h("div", {}, h("h2", {}, title), text ? h("p", {}, text) : null),
          h("button", { class: "icon-btn", type: "button", title: "Close", "aria-label": "Close", onclick: () => close(null) }, icon("x", 16))),
        h("div", { class: "modal-scroll" }, gridBox),
        h("div", { class: "actions" }, count, h("span", { style: "flex:1" }), clearBtn,
          h("button", { class: "btn ghost", type: "button", onclick: () => close(null) }, "Cancel"), okBtn))));
  });
}

// The create screen's "Story" card, for formats with ready-made scripts: write your own
// premise, or pick a script that is already written (no script step, nothing to pay for it).
function readySection(f, st, onChange) {
  const list = f.ready_scripts || [];
  if (!list.length) return null;
  const box = h("div", { class: "ready-list" });
  const pick = (id) => { st.ready = id; draw(); onChange(); };
  function draw() {
    box.replaceChildren(
      h("button", { type: "button", class: `ready-card${st.ready ? "" : " on"}`, "aria-pressed": st.ready ? "false" : "true", onclick: () => pick(null) },
        h("span", { class: "ready-title" }, "Write my own"),
        h("span", { class: "ready-text" }, "You give a premise, Claude writes the script."),
        h("span", { class: "ready-meta" }, "a few cents")),
      ...list.map((e) => h("button", { type: "button", class: `ready-card${st.ready === e.id ? " on" : ""}`, "aria-pressed": st.ready === e.id ? "true" : "false", onclick: () => pick(e.id) },
        h("span", { class: "ready-title" }, e.title),
        h("span", { class: "ready-text" }, e.premise),
        h("span", { class: "ready-meta" }, `${e.shots} shots · ${e.words} spoken words · script is free`))));
  }
  draw();
  return h("section", { class: "card-sec", id: "sec-ready" },
    h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Story"), h("span", { class: "count-note" }, `${list.length} ready-made`)),
    box,
    h("div", { class: "field-note" }, "A ready-made script was written by hand for this format and already passes its rules. You can still edit every line after the run is made."));
}

// The create screen's "App screens" card: pin the screenshots this video shows, or leave it open.
function screensSection(f, st) {
  const max = (f.limits || {}).app_screens || 0;
  if (!max || !(S.screens || []).length) return null;
  const body = h("div", { class: "spicked" });
  const note = h("span", { class: "count-note" });
  const choose = async () => {
    const r = await screenPicker({ title: max === 1 ? "Which app screen should this video show?" : `Which app screens should this video show? Up to ${max}.`,
      text: "These are the real app. The video shows them on a phone, in the hero's hand. A play mark means the screen moves; hover to watch.", max, selected: st.screens, allowEmpty: true });
    if (r) { st.screens = r; draw(); }
  };
  function draw() {
    st.screens = st.screens.filter((p) => screenFor(p));
    note.textContent = st.screens.length ? `${st.screens.length} of ${max} picked` : "The writer chooses";
    const kids = st.screens.map((p) => {
      const e = screenFor(p);
      return h("div", { class: "spick" }, h("img", { src: e.url, alt: "" }),
        h("span", { class: "spick-text" }, h("b", {}, e.title), h("span", {}, e.shows)),
        h("button", { class: "icon-btn", type: "button", title: "Do not pin this screen", "aria-label": `Unpin ${e.title}`,
          onclick: () => { st.screens = st.screens.filter((x) => x !== p); draw(); } }, icon("x", 14)));
    });
    if (!st.screens.length) {
      const some = S.screens.slice(0, 6);
      kids.push(h("button", { class: "spreview", type: "button", onclick: choose, "aria-label": "Choose app screens" },
        some.map((e) => h("img", { src: e.url, alt: "", loading: "lazy" })),
        S.screens.length > some.length ? h("span", { class: "spreview-more" }, `+${S.screens.length - some.length}`) : null));
    }
    kids.push(h("button", { class: "btn small", type: "button", onclick: choose }, icon("phone", 14),
      st.screens.length ? "Change" : max === 1 ? "Choose the screen" : "Choose screens"));
    body.replaceChildren(...kids);
  }
  draw();
  return h("section", { class: "card-sec", id: "sec-screens" },
    h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "App screens"), note), body,
    h("div", { class: "field-note" }, max === 1
      ? "The demo beat shows one real screenshot on a phone. Pick it here, or leave it to the script writer. You can swap it after, for free."
      : `The demo beat shows real screenshots on a phone. Pick up to ${max} here, or leave it to the script writer. You can swap them after, for free.`));
}

// The library on its own page: everything a video can show, and where you add your own.
function renderScreens() {
  const draw = () => $("#main").replaceChildren(h("div", { class: "view studio" },
    h("div", { class: "studio-head" },
      h("div", {}, h("h1", {}, "App screens"),
        h("p", { class: "lede" }, "Real screens of the app. A video shows them on a phone in its demo beat; a wide one plays on a laptop the hero is watching. The ones with a play mark are recordings: the screen moves. Pick which ones when you make a video, or swap one later in the script editor.")),
      h("span", { class: "muted", style: "font-size:12px;white-space:nowrap" }, plural((S.screens || []).length, "screen"))),
    screenGrid()));
  draw();
  loadScreens().then(() => { if (location.hash === "#/screens") draw(); });
}


// ------------------------------------------------------------ contrast videos
// Ten-second "the hard way vs the Iro way" animations that VidGen draws by itself: no picture,
// clip or voice model. A batch is a list of scenes and every scene becomes one video.
const CT = { home: null, batch: null, picked: new Set(), editing: null, timer: null, each: 10, form: null, error: "", tiles: new Map() };

function ctStop() { if (CT.timer) { clearTimeout(CT.timer); CT.timer = null; } }
function ctOnBatch(id) { return location.hash === `#/contrast/${encodeURIComponent(id)}`; }

// "LEFT | RIGHT | caption | template", one scene a line. A scene with no template gets the next one in turn.
function ctParseList(text, templates) {
  const scenes = [], bad = [];
  text.split("\n").forEach((raw, i) => {
    const line = raw.trim();
    if (!line) return;
    const parts = line.split("|").map((p) => p.trim());
    if (parts.length < 2 || !parts[0] || !parts[1]) { bad.push(`Line ${i + 1} needs two labels with a | between them.`); return; }
    const named = (parts[3] || "").toLowerCase();
    scenes.push({ left: parts[0], right: parts[1], caption: parts[2] || "",
      template: templates.includes(named) ? named : templates[scenes.length % templates.length] });
  });
  return { scenes, bad };
}

async function renderContrast() {
  ctStop();
  const main = $("#main");
  if (!CT.home) main.replaceChildren(h("div", { class: "empty" }, h("span", { class: "spin" }), "  Loading…"));
  try { CT.home = await api("GET", "/api/contrast"); }
  catch (e) { if (location.hash === "#/contrast") main.replaceChildren(h("div", { class: "empty" }, e.message)); return; }
  if (location.hash !== "#/contrast") return;
  const d = CT.home;
  if (!CT.form) CT.form = { source: "starter", name: "", count: 30, about: "", list: "", tag: d.default_tag };
  const f = CT.form;
  const templates = d.templates.map((t) => t.id);
  const extra = h("div", { class: "ct-extra" });
  const note = h("div", { class: "field-note warn", role: "alert" });
  const go = h("button", { class: "btn primary", type: "button" }, "Make the batch");
  const cost = h("span", { class: "muted ct-cost" });
  const drawExtra = () => {
    note.textContent = "";
    if (f.source === "starter") {
      extra.replaceChildren(h("p", { class: "field-note" }, `${d.starter} scenes about using AI well, written already. A good first batch: post them and see which ones people watch.`));
      cost.textContent = "Costs nothing.";
    } else if (f.source === "write") {
      extra.replaceChildren(
        h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "How many scenes"),
          h("input", { type: "number", min: 1, max: d.max_write, value: f.count, style: "width:110px",
            oninput: (e) => { f.count = Math.max(1, Math.min(d.max_write, parseInt(e.target.value, 10) || 1)); } })),
        h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Who the page is for"),
          h("textarea", { rows: 3, placeholder: d.default_about, oninput: (e) => { f.about = e.target.value; } }, f.about)),
        h("p", { class: "field-note" }, "Claude writes the scenes in one request, then VidGen draws them. Leave the box empty for the usual audience."));
      cost.textContent = "One Claude request (a few cents). Drawing costs nothing.";
    } else {
      extra.replaceChildren(
        h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Your scenes, one a line"),
          h("textarea", { rows: 7, class: "ct-list", spellcheck: "false",
            placeholder: "VAGUE PROMPTS | CLEAR PROMPTS | which one are you?\nCOPY PASTE | CHECKS THE ANSWER | be honest\nGUESSING | ASKING AI",
            oninput: (e) => { f.list = e.target.value; } }, f.list)),
        h("p", { class: "field-note" }, `The losing way, a |, the winning way, then the caption for the post if you want one. At most 3 words a label. You can end a line with | and one of: ${templates.join(", ")}.`));
      cost.textContent = "Costs nothing.";
    }
  };
  go.onclick = async () => {
    note.textContent = "";
    const body = { source: f.source, name: f.name.trim(), end_tag: f.tag.trim() || null };
    if (f.source === "write") { body.count = f.count; body.about = f.about.trim(); }
    if (f.source === "scenes") {
      const { scenes, bad } = ctParseList(f.list, templates);
      if (bad.length) { note.textContent = bad[0]; return; }
      if (!scenes.length) { note.textContent = "Write at least one scene."; return; }
      body.scenes = scenes;
    }
    go.disabled = true;
    try {
      const made = await api("POST", "/api/contrast", body);
      CT.form = null; CT.home = null;
      refreshJobs();
      location.hash = `#/contrast/${encodeURIComponent(made.id)}`;
    } catch (e) { note.textContent = e.message; go.disabled = false; }
  };
  drawExtra();
  const batches = d.batches || [];
  main.replaceChildren(h("div", { class: "view studio ct" },
    h("div", { class: "studio-head" },
      h("div", {}, h("h1", {}, "Contrast videos"),
        h("p", { class: "lede" }, `Short animations of two ways to do something: one struggles, Iro wins. ${Math.round(d.seconds)} seconds each, no voice. VidGen draws them itself, so a batch of thirty costs nothing and takes a few minutes. Post many, see which ones people watch, then make more like those.`))),
    h("section", { class: "card-sec ct-new" },
      h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "New batch")),
      chips([["starter", "Starter scenes", String(d.starter)], ["write", "Claude writes them"], ["scenes", "My own list"]], f.source,
        (v) => { f.source = v; drawExtra(); }, "Where the scenes come from"),
      extra,
      h("div", { class: "ct-row" },
        h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Name"),
          h("input", { type: "text", maxlength: 60, placeholder: "For you to tell batches apart", value: f.name, oninput: (e) => { f.name = e.target.value; } })),
        h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Words at the end"),
          h("input", { type: "text", maxlength: 28, placeholder: "None", value: f.tag, oninput: (e) => { f.tag = e.target.value; } }))),
      h("p", { class: "field-note" }, "The words at the end fade in under the winner in the last second and a half. Empty the box for none."),
      note,
      h("div", { class: "ct-actions" }, go, cost)),
    h("div", { class: "ct-list-head" }, h("span", { class: "sec-label" }, "Your batches"), h("span", { class: "muted" }, batches.length ? `${batches.length} ${batches.length === 1 ? "batch" : "batches"}` : "")),
    batches.length ? h("div", { class: "ct-batches" }, batches.map((b) =>
      h("a", { class: "ct-batch", href: `#/contrast/${encodeURIComponent(b.id)}` },
        h("span", { class: "ct-batch-name" }, b.name),
        h("span", { class: "muted" }, b.busy ? h("span", {}, h("span", { class: "spin" }), b.writing ? " writing the scenes" : ` drawing, ${b.made} of ${b.scenes}`)
          : b.error ? "stopped with a problem"
          : `${b.made} of ${plural(b.scenes, "video")} made`),
        h("span", { class: "muted ct-batch-when" }, when(b.created_at)))))
      : h("div", { class: "empty ct-none" }, "No batch yet. Start with the starter scenes.")));
  if (batches.some((b) => b.busy)) CT.timer = setTimeout(() => { if (location.hash === "#/contrast") renderContrast(); }, 3000);
}

async function ctLoad(id) {
  CT.batch = await api("GET", `/api/contrast/${encodeURIComponent(id)}`);
  return CT.batch;
}

async function renderContrastBatch(id) {
  ctStop();
  const main = $("#main");
  if (!CT.batch || CT.batch.id !== id) {
    CT.batch = null; CT.picked.clear(); CT.editing = null; CT.error = ""; CT.tiles.clear();
    main.replaceChildren(h("div", { class: "empty" }, h("span", { class: "spin" }), "  Loading…"));
  }
  try { await ctLoad(id); }
  catch (e) {
    if (ctOnBatch(id)) main.replaceChildren(h("div", { class: "empty" }, `${e.message}. `, h("a", { href: "#/contrast", class: "muted" }, "Back to Contrast videos")));
    return;
  }
  if (ctOnBatch(id)) ctDrawBatch();
}

// Do something to the open batch, then show it again. Problems are shown at the top of the page.
async function ctDo(fn, { reload = true } = {}) {
  const id = CT.batch.id;
  CT.error = "";
  try {
    const out = await fn();
    if (out && out.scenes) CT.batch = out; else if (reload) await ctLoad(id);
    refreshJobs();
  } catch (e) { CT.error = e.message; }
  if (ctOnBatch(id)) ctDrawBatch();
}

function ctPlayer(b, s) {
  const root = $("#modal-root");
  const close = () => { root.replaceChildren(); document.removeEventListener("keydown", key); };
  const key = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", key);
  const shut = h("button", { class: "btn ghost", type: "button", onclick: close }, "Close");
  root.replaceChildren(h("div", { class: "modal-back", onclick: (e) => e.target === e.currentTarget && close() },
    h("div", { class: "modal ct-player", role: "dialog", "aria-modal": "true", "aria-label": `${s.left} vs ${s.right}` },
      h("video", { src: s.video, controls: true, autoplay: true, loop: true, playsinline: true }),
      h("div", { class: "actions" },
        h("a", { class: "btn ghost", href: s.video, download: `${String(s.n).padStart(2, "0")}-${b.id}.mp4` }, icon("download", 14), "Download"), shut))));
  shut.focus();
}

function ctTile(b, s, busy) {
  const num = String(s.n).padStart(2, "0");
  if (CT.editing === s.n) {
    const draft = { template: s.template, left: s.left, right: s.right, caption: s.caption || "" };
    const templates = (CT.home && CT.home.templates.map((t) => t.id)) || ["stairs", "blocks", "doors", "score"];
    return h("form", { class: "ct-tile editing", onsubmit: (e) => { e.preventDefault(); ctDo(async () => {
        const out = await api("PUT", `/api/contrast/${encodeURIComponent(b.id)}/scenes/${s.n}`, draft);
        CT.editing = null;
        if (!out.scenes.find((x) => x.n === s.n).made) await api("POST", `/api/contrast/${encodeURIComponent(b.id)}/render`, { only: [s.n] });
        return null;
      }); } },
      h("span", { class: "sec-label" }, `Scene ${num}`),
      h("label", { class: "ct-field" }, h("span", {}, "The losing way"), h("input", { type: "text", maxlength: 22, value: draft.left, oninput: (e) => { draft.left = e.target.value; } })),
      h("label", { class: "ct-field" }, h("span", {}, "The winning way"), h("input", { type: "text", maxlength: 22, value: draft.right, oninput: (e) => { draft.right = e.target.value; } })),
      h("label", { class: "ct-field" }, h("span", {}, "The picture"),
        h("select", { onchange: (e) => { draft.template = e.target.value; } }, templates.map((t) => h("option", { value: t, selected: t === draft.template }, t)))),
      h("label", { class: "ct-field" }, h("span", {}, "Caption for the post"), h("textarea", { rows: 3, maxlength: 180, oninput: (e) => { draft.caption = e.target.value; } }, draft.caption)),
      h("div", { class: "ct-actions" },
        h("button", { class: "btn primary small", type: "submit" }, "Save and draw"),
        h("button", { class: "btn ghost small", type: "button", onclick: () => { CT.editing = null; ctDrawBatch(); } }, "Cancel")));
  }
  const on = CT.picked.has(s.n);
  const pic = s.made
    ? h("button", { class: "ct-pic", type: "button", "aria-label": `Play ${s.left} vs ${s.right}`, onclick: () => ctPlayer(b, s) },
        h("video", { src: `${s.video}#t=0.4`, muted: true, playsinline: true, preload: "metadata", tabindex: "-1" }),
        h("span", { class: "ct-play" }, icon("play", 16)))
    : h("div", { class: "ct-pic waiting" }, busy ? h("span", { class: "spin" }) : h("span", { class: "muted" }, "not drawn"));
  if (s.made) {
    const v = pic.querySelector("video");
    pic.addEventListener("mouseenter", () => { v.currentTime = 0; v.loop = true; v.play().catch(() => {}); });
    pic.addEventListener("mouseleave", () => { v.pause(); v.currentTime = 0.4; });
  }
  const copy = !s.caption ? h("span", {}) : h("button", { class: "link-btn quiet", type: "button",
    onclick: async () => { try { await navigator.clipboard.writeText(s.caption); toast("Caption copied", "ok"); } catch { toast("Could not copy from this page", "bad"); } } }, "Copy caption");
  return h("div", { class: `ct-tile${on ? " on" : ""}` },
    h("div", { class: "ct-pic-wrap" }, pic,
      h("label", { class: "ct-pick", title: "Tick the ones that did well, then make more like them" },
        h("input", { type: "checkbox", checked: on, "aria-label": `Scene ${num} did well`,
          onchange: (e) => { if (e.target.checked) CT.picked.add(s.n); else CT.picked.delete(s.n); ctDrawBatch(); } }),
        h("span", {}, num))),
    h("div", { class: "ct-words" }, h("span", { class: "ct-left" }, s.left), h("span", { class: "muted" }, " vs "), h("span", { class: "ct-right" }, s.right)),
    s.from ? h("div", { class: "ct-from muted" }, `like ${s.from}`) : null,
    h("div", { class: "ct-caption" }, s.caption || h("span", { class: "muted" }, "No caption")),
    (s.problems || []).length ? h("div", { class: "field-note warn" }, s.problems.join(" ")) : null,
    h("div", { class: "ct-tile-foot" }, copy,
      h("span", { class: "ct-tile-btns" },
        h("button", { class: "link-btn quiet", type: "button", disabled: busy, onclick: () => { CT.editing = s.n; ctDrawBatch(); } }, "Edit"),
        h("button", { class: "link-btn quiet", type: "button", disabled: busy || b.scenes.length < 2, "aria-label": `Remove scene ${num}`,
          onclick: async () => {
            if (!await confirmDialog({ title: `Remove scene ${num}?`, text: `${s.left} vs ${s.right}. Its video is deleted and the later ones move up one number.`, ok: "Remove", danger: true })) return;
            CT.picked.clear();
            ctDo(() => api("DELETE", `/api/contrast/${encodeURIComponent(b.id)}/scenes/${s.n}`));
          } }, "Remove"))));
}

function ctDrawBatch() {
  ctStop();
  const b = CT.batch;
  if (!b) return;
  const id = encodeURIComponent(b.id);
  const busy = !!b.job;
  const writing = busy && b.job.action === "contrast_write";
  const made = b.scenes.filter((s) => s.made).length;
  const left = b.scenes.length - made;
  const picked = b.scenes.filter((s) => CT.picked.has(s.n));
  const tag = h("input", { type: "text", maxlength: 28, value: b.end_tag || "", placeholder: "None", disabled: busy, "aria-label": "Words at the end" });
  const status = busy
    ? h("div", { class: "notice info ct-status", role: "status" }, h("span", { class: "spin" }),
        writing && !b.scenes.length ? " Claude is writing the scenes. This takes about a minute."
          : writing && left === 0 ? " Claude is writing more scenes like the ones you ticked."
          : ` Drawing the videos: ${made} of ${b.scenes.length} done. You can leave this page; it carries on.`)
    : b.error ? h("div", { class: "notice bad", role: "alert" }, h("b", {}, "The scenes could not be written. "), b.error)
    : left ? h("div", { class: "notice" }, `${plural(left, "video")} of this batch ${left === 1 ? "is" : "are"} not drawn yet. `,
        h("button", { class: "link-btn", type: "button", onclick: () => ctDo(() => api("POST", `/api/contrast/${id}/render`, {})) }, "Draw them"))
    : null;
  const vary = picked.length ? h("div", { class: "ct-vary" },
    h("span", {}, h("b", {}, plural(picked.length, "scene")), " ticked. Make more like ", picked.length === 1 ? "it" : "them", ":"),
    chips([[5, "5 each"], [10, "10 each"], [20, "20 each"]], CT.each, (v) => { CT.each = v; ctDrawBatch(); }, "How many of each"),
    h("button", { class: "btn primary small", type: "button", disabled: busy || picked.length * CT.each > 60,
      onclick: async () => {
        const n = picked.length * CT.each;
        if (!await confirmDialog({ title: `Make ${n} more scenes?`,
          text: `Claude writes ${CT.each} new scenes in the spirit of each one you ticked (one request, a few cents), and VidGen draws them. They are added to the end of this batch.`, ok: "Make them" })) return;
        const of = picked.map((s) => s.n);
        CT.picked.clear();
        ctDo(() => api("POST", `/api/contrast/${id}/vary`, { of, each: CT.each }));
      } }, `Make ${picked.length * CT.each} more`),
    picked.length * CT.each > 60 ? h("span", { class: "field-note warn" }, "At most 60 new scenes at a time.") : null,
    h("button", { class: "link-btn quiet", type: "button", onclick: () => { CT.picked.clear(); ctDrawBatch(); } }, "Untick all")) : null;
  // A tile keeps its element while nothing about it changed, so its video does not load again
  // every time the page is drawn (it is drawn every two seconds while a batch is being made).
  const seen = new Set();
  const tiles = b.scenes.map((s) => {
    const key = JSON.stringify([s.video, s.template, s.left, s.right, s.caption, s.from, s.problems, busy, b.scenes.length < 2, CT.editing === s.n]);
    seen.add(s.n);
    let t = CT.tiles.get(s.n);
    if (!t || t.key !== key) { t = { key, el: ctTile(b, s, busy) }; CT.tiles.set(s.n, t); }
    const on = CT.picked.has(s.n), box = t.el.querySelector(".ct-pick input");
    t.el.classList.toggle("on", on);
    if (box) box.checked = on;
    return t.el;
  });
  for (const n of [...CT.tiles.keys()]) if (!seen.has(n)) CT.tiles.delete(n);
  const keepScroll = $("#main").scrollTop;
  $("#main").replaceChildren(h("div", { class: "view studio ct" },
    h("a", { class: "ct-back muted", href: "#/contrast" }, "‹ Contrast videos"),
    h("div", { class: "studio-head" },
      h("div", {}, h("h1", {}, b.name),
        h("p", { class: "lede" }, `${plural(b.scenes.length, "scene")}, ${made} drawn. Tick the ones that do well once they are posted, then make more like them.`)),
      h("div", { class: "ct-head-btns" },
        made ? h("a", { class: "btn", href: `/api/contrast/${id}/zip`, download: "" }, icon("download", 14), "Download all") : null,
        h("button", { class: "btn ghost", type: "button", disabled: busy,
          onclick: async () => {
            if (!await confirmDialog({ title: "Delete this batch?", text: `${b.name}: its ${plural(made, "video")} and its captions are deleted from this computer.`, ok: "Delete", danger: true })) return;
            try { await api("DELETE", `/api/contrast/${id}`); CT.batch = null; CT.home = null; location.hash = "#/contrast"; }
            catch (e) { CT.error = e.message; ctDrawBatch(); }
          } }, icon("trash", 14), "Delete"))),
    CT.error ? h("div", { class: "notice bad", role: "alert" }, CT.error) : null,
    status,
    (b.skipped || []).length ? h("details", { class: "notice ct-skipped" }, h("summary", {}, `${plural(b.skipped.length, "scene")} left out`),
      h("ul", {}, b.skipped.map((t) => h("li", {}, t)))) : null,
    vary,
    b.scenes.length ? h("div", { class: "ct-grid" }, tiles) : null,
    h("section", { class: "card-sec ct-set" },
      h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Words at the end")),
      h("div", { class: "ct-row" }, tag,
        h("button", { class: "btn small", type: "button", disabled: busy,
          onclick: () => ctDo(async () => {
            const out = await api("PUT", `/api/contrast/${id}/tag`, { end_tag: tag.value.trim() || null });
            if (out.scenes.some((s) => !s.made)) await api("POST", `/api/contrast/${id}/render`, {});
            return null;
          }) }, "Save and draw again")),
      h("p", { class: "field-note" }, "They fade in under the winner at the end of every video. Changing them draws the whole batch again, which costs nothing.")),
    b.sheet ? h("details", { class: "card-sec ct-sheet" },
      h("summary", {}, h("span", { class: "sec-label" }, "The first second of every video"), h("span", { class: "muted" }, "show")),
      h("p", { class: "field-note" }, "What someone scrolling sees before they decide to stay. Both sides and both labels should be readable here."),
      h("img", { src: b.sheet, alt: "One frame from the first second of each video in the batch", loading: "lazy" })) : null,
    made ? h("p", { class: "field-note ct-where" }, "The files and a captions.csv are in ", h("code", {}, b.folder.replace(/[\\/]videos$/, ""))) : null));
  $("#main").scrollTop = keepScroll;
  if (busy) CT.timer = setTimeout(async () => {
    if (!ctOnBatch(b.id) || CT.editing !== null) { if (ctOnBatch(b.id)) ctDrawBatch(); return; }
    try { await ctLoad(b.id); } catch { /* shown on the next press */ }
    if (ctOnBatch(b.id)) ctDrawBatch();
  }, 2000);
}

// ------------------------------------------------------------ choice stories
// A narrated serial drawn by VidGen: the viewer is the hero, every episode ends on a choice, and
// the next episode starts from what the comments chose.
const ST = { home: null, series: null, timer: null, form: null, error: "", editing: null, cards: new Map() };

function stStop() { if (ST.timer) { clearTimeout(ST.timer); ST.timer = null; } }
function stOn(id) { return location.hash === `#/stories/${encodeURIComponent(id)}`; }

async function renderStories() {
  stStop();
  const main = $("#main");
  if (!ST.home) main.replaceChildren(h("div", { class: "empty" }, h("span", { class: "spin" }), "  Loading…"));
  try { ST.home = await api("GET", "/api/stories"); }
  catch (e) { if (location.hash === "#/stories") main.replaceChildren(h("div", { class: "empty" }, e.message)); return; }
  if (location.hash !== "#/stories") return;
  const d = ST.home;
  if (!ST.form) ST.form = { starter: (d.starters[0] || {}).id || "", premise: "", name: "", iro: true, tag: d.default_tag };
  const f = ST.form;
  const note = h("div", { class: "field-note warn", role: "alert" });
  const cost = h("span", { class: "muted ct-cost" });
  const go = h("button", { class: "btn primary", type: "button" }, "Start the series");
  const own = h("textarea", { rows: 3, maxlength: 600, placeholder: "Your own premise: where you are, what is wrong, and what it wants. Two or three sentences.",
    "aria-label": "Your own premise", oninput: (e) => { f.premise = e.target.value; if (f.premise.trim()) { f.starter = ""; } drawPick(); } }, f.premise);
  const picks = h("div", { class: "st-starters", role: "radiogroup", "aria-label": "A story to start from" });
  const drawPick = () => {
    picks.replaceChildren(...d.starters.map((s) => h("button", { type: "button", role: "radio", "aria-checked": String(f.starter === s.id && !f.premise.trim()),
      class: `st-starter${f.starter === s.id && !f.premise.trim() ? " on" : ""}`,
      onclick: () => { f.starter = s.id; f.premise = ""; own.value = ""; drawPick(); } },
      h("span", { class: "st-starter-name" }, s.name, s.ready ? h("span", { class: "st-ready" }, "episode 1 written") : null),
      h("span", { class: "st-starter-premise" }, s.premise))));
    const s = d.starters.find((x) => x.id === f.starter);
    const written = s && s.ready && !f.premise.trim();
    cost.textContent = `${written ? "No Claude request: episode 1 is written." : "One Claude request for the script (a few cents)."} ${d.has_voice_key ? "The narrator is about 500 characters of ElevenLabs." : "No ElevenLabs key, so no narrator."} Drawing is free.`;
  };
  go.onclick = async () => {
    note.textContent = "";
    const body = { name: f.name.trim(), iro: f.iro, end_tag: f.tag.trim() || null };
    if (f.premise.trim()) body.premise = f.premise.trim(); else if (f.starter) body.starter = f.starter;
    else { note.textContent = "Pick a story or write a premise."; return; }
    go.disabled = true;
    try {
      const made = await api("POST", "/api/stories", body);
      ST.form = null; ST.home = null;
      refreshJobs();
      location.hash = `#/stories/${encodeURIComponent(made.id)}`;
    } catch (e) { note.textContent = e.message; go.disabled = false; }
  };
  drawPick();
  const list = d.series || [];
  main.replaceChildren(h("div", { class: "view studio ct st" },
    h("div", { class: "studio-head" },
      h("div", {}, h("h1", {}, "Choice stories"),
        h("p", { class: "lede" }, "A narrated serial where the viewer is the hero. Every episode ends on a choice, the comments vote, and the next episode starts from what they chose. Stick figures in dark rooms, drawn by VidGen itself: no picture or clip model."))),
    h("section", { class: "card-sec ct-new" },
      h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "New series")),
      picks,
      h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Or your own"), own),
      h("div", { class: "ct-row" },
        h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Name"),
          h("input", { type: "text", maxlength: 60, placeholder: "For you to tell series apart", value: f.name, oninput: (e) => { f.name = e.target.value; } })),
        h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Words at the end"),
          h("input", { type: "text", maxlength: 28, placeholder: "None", value: f.tag, oninput: (e) => { f.tag = e.target.value; } }))),
      h("label", { class: "st-check" }, h("input", { type: "checkbox", checked: f.iro, onchange: (e) => { f.iro = e.target.checked; } }),
        h("span", {}, "Iro is in the story, at the hero's side"), h("span", { class: "muted" }, "the glowing penguin; it notices things, it never solves them")),
      note,
      h("div", { class: "ct-actions" }, go, cost)),
    h("div", { class: "ct-list-head" }, h("span", { class: "sec-label" }, "Your series"), h("span", { class: "muted" }, list.length ? `${list.length} series` : "")),
    list.length ? h("div", { class: "ct-batches" }, list.map((s) =>
      h("a", { class: "ct-batch", href: `#/stories/${encodeURIComponent(s.id)}` },
        h("span", { class: "ct-batch-name" }, s.name),
        h("span", { class: "muted" }, s.busy ? h("span", {}, h("span", { class: "spin" }), s.writing ? " writing an episode" : " making a video")
          : s.error ? "stopped with a problem"
          : s.next_choice ? `${plural(s.episodes, "episode")} · the vote: ${s.next_choice.a} or ${s.next_choice.b}` : "no episode yet"),
        h("span", { class: "muted ct-batch-when" }, when(s.created_at)))))
      : h("div", { class: "empty ct-none" }, "No series yet. The knock has its first episode written: start there.")));
  if (list.some((s) => s.busy)) ST.timer = setTimeout(() => { if (location.hash === "#/stories") renderStories(); }, 3000);
}

async function stLoad(id) {
  ST.series = await api("GET", `/api/stories/${encodeURIComponent(id)}`);
  return ST.series;
}

async function renderStorySeries(id) {
  stStop();
  const main = $("#main");
  if (!ST.series || ST.series.id !== id) {
    ST.series = null; ST.error = ""; ST.editing = null; ST.cards.clear();
    main.replaceChildren(h("div", { class: "empty" }, h("span", { class: "spin" }), "  Loading…"));
  }
  try { await stLoad(id); }
  catch (e) {
    if (stOn(id)) main.replaceChildren(h("div", { class: "empty" }, `${e.message}. `, h("a", { href: "#/stories", class: "muted" }, "Back to Choice stories")));
    return;
  }
  if (stOn(id)) stDraw();
}

async function stDo(fn) {
  const id = ST.series.id;
  ST.error = "";
  try {
    const out = await fn();
    if (out && out.episode_list) ST.series = out; else await stLoad(id);
    refreshJobs();
  } catch (e) { ST.error = e.message; }
  if (stOn(id)) stDraw();
}

function stEpisodeCard(s, e, busy, isLast) {
  const id = encodeURIComponent(s.id);
  const ep = e.episode;
  const num = String(e.n).padStart(2, "0");
  const copy = h("button", { class: "link-btn quiet", type: "button",
    onclick: async () => { try { await navigator.clipboard.writeText(ep.caption || ""); toast("Caption copied", "ok"); } catch { toast("Could not copy from this page", "bad"); } } }, "Copy caption");
  const pic = e.video
    ? h("video", { class: "st-video", src: e.video, poster: e.cover || undefined, controls: true, playsinline: true, preload: "none" })
    : h("div", { class: "st-video waiting" }, busy ? h("span", { class: "spin" }) : h("span", { class: "muted" }, "not made yet"));
  let body;
  if (ST.editing === e.n) {
    const lines = ep.shots.map((sh) => sh.say);
    const all = h("textarea", { class: "ct-list st-json", rows: 14, spellcheck: "false", "aria-label": "The whole script as JSON" }, JSON.stringify(ep, null, 1));
    let useJson = false;
    const adv = h("details", { class: "st-adv", ontoggle: (ev) => { useJson = ev.target.open; } },
      h("summary", {}, "Sets, lights, poses and everything else (JSON)"),
      h("p", { class: "field-note" }, "While this is open, saving uses what is written here and ignores the lines above."), all);
    body = h("form", { class: "st-edit", onsubmit: (ev) => { ev.preventDefault(); stDo(async () => {
        let script;
        if (useJson) { try { script = JSON.parse(all.value); } catch (err) { throw new Error(`The JSON does not parse: ${err.message}`); } }
        else script = { ...ep, shots: ep.shots.map((sh, k) => ({ ...sh, say: lines[k] })), question: lines[lines.length - 1] };
        const out = await api("PUT", `/api/stories/${id}/episodes/${e.n}`, { script });
        ST.editing = null;
        return out;
      }); } },
      ep.shots.map((sh, k) => h("label", { class: "st-line-edit" }, h("span", { class: "st-line-n" }, String(k + 1)),
        h("textarea", { rows: 2, "aria-label": `Line ${k + 1}`, oninput: (ev) => { lines[k] = ev.target.value; } }, sh.say))),
      adv,
      h("div", { class: "ct-actions" },
        h("button", { class: "btn primary small", type: "submit" }, "Save the script"),
        h("button", { class: "btn ghost small", type: "button", onclick: () => { ST.editing = null; stDraw(); } }, "Cancel"),
        h("span", { class: "muted ct-cost" }, "Changed lines are read again by the narrator when you make the video.")));
  } else {
    body = h("div", { class: "st-script" },
      h("ol", { class: "st-lines" }, ep.shots.map((sh) => h("li", {}, h("span", { class: "st-say" }, sh.say),
        h("span", { class: "st-where" }, `${sh.set.replace("_", " ")} · ${sh.light}${sh.event !== "none" ? ` · ${sh.event.replace("_", " ")}` : ""}`)))),
      h("div", { class: "st-ends" }, h("span", { class: "sec-label" }, "Ends on"), h("span", { class: "st-opt" }, ep.a), h("span", { class: "muted" }, "or"), h("span", { class: "st-opt" }, ep.b)),
      ep.shots.filter((sh) => sh.fact).map((sh) => h("div", { class: "st-caption" }, h("span", { class: "sec-label" }, "Fact card"), h("span", {}, sh.fact),
        h("span", { class: "muted" }, "shown on screen as a real fact: check it before you post"))),
      ep.hud ? h("div", { class: "st-caption" }, h("span", { class: "sec-label" }, "Corner"), h("span", { class: "muted" },
        [ep.hud.day, ep.hud.time, ep.hud.battery !== undefined ? `battery ${ep.hud.battery}%` : null].filter(Boolean).join(" · "))) : null,
      ep.caption ? h("div", { class: "st-caption" }, h("span", { class: "sec-label" }, "Caption"), h("span", {}, ep.caption)) : null,
      h("div", { class: "st-foot" },
        ep.caption ? copy : null,
        e.video ? h("a", { class: "link-btn quiet", href: e.video, download: `${s.id}-part-${num}.mp4` }, "Download") : null,
        h("button", { class: "link-btn quiet", type: "button", disabled: busy, onclick: () => { ST.editing = e.n; stDraw(); } }, "Edit script"),
        h("button", { class: "link-btn quiet", type: "button", disabled: busy,
          onclick: () => stDo(() => api("POST", `/api/stories/${id}/render`, { episode: e.n, again: e.made })) }, e.made ? "Make the video again" : "Make the video"),
        isLast ? h("button", { class: "link-btn quiet", type: "button", disabled: busy,
          onclick: async () => {
            if (!await confirmDialog({ title: `Remove part ${e.n}?`, text: "Its script and its video are deleted. The series goes back to waiting on the vote before it.", ok: "Remove", danger: true })) return;
            stDo(() => api("DELETE", `/api/stories/${id}/episodes/last`));
          } }, "Remove") : null));
  }
  return h("article", { class: "st-ep" },
    h("div", { class: "st-ep-pic" }, pic),
    h("div", { class: "st-ep-body" },
      h("div", { class: "st-ep-head" }, h("span", { class: "st-part" }, `Part ${e.n}`), h("h2", {}, ep.title || `Part ${e.n}`),
        ep.voted ? h("span", { class: "st-voted", title: "The choice that won the vote before this episode" }, `the vote: ${ep.voted}`) : null),
      h("div", { class: "st-meta muted" }, [e.seconds ? `${Math.round(e.seconds)} seconds` : null, `${e.words} words`,
        e.video ? (e.voiced ? "with the narrator" : "no narrator") : null, e.stale ? "the script changed since this video was made" : null].filter(Boolean).join(" · ")),
      body));
}

function stDraw() {
  stStop();
  const s = ST.series;
  if (!s) return;
  const id = encodeURIComponent(s.id);
  const busy = !!s.job;
  const writing = busy && s.job.action === "story_write";
  const eps = s.episode_list || [];
  const last = eps[eps.length - 1];
  const status = busy
    ? h("div", { class: "notice info ct-status", role: "status" }, h("span", { class: "spin" }),
        writing ? " Claude is writing the episode. This takes about a minute." : " Making the video: the narrator reads it, then VidGen draws it. About two minutes. You can leave this page.")
    : s.error ? h("div", { class: "notice bad", role: "alert" }, h("b", {}, "The episode could not be written. "), s.error,
        " ", !eps.length ? h("button", { class: "link-btn", type: "button", onclick: () => stRemoveSeries(s) }, "Delete this series") : null)
    : null;
  const vote = last && !busy && ST.editing === null ? h("section", { class: "st-vote" },
    h("div", { class: "st-vote-q" }, h("span", { class: "sec-label" }, `Part ${last.n + 1}`), h("span", {}, "What did the comments choose?"),
      h("span", { class: "muted" }, last.episode.question)),
    h("div", { class: "st-vote-btns" }, [["a", last.episode.a], ["b", last.episode.b]].map(([key, words]) =>
      h("button", { class: "btn st-vote-btn", type: "button",
        onclick: async () => {
          if (!await confirmDialog({ title: `Write part ${last.n + 1} from "${words}"?`,
            text: "Claude writes the next episode from the story so far and this choice (one request, a few cents). Then the narrator reads it and VidGen draws it.", ok: "Write it" })) return;
          stDo(() => api("POST", `/api/stories/${id}/next`, { choice: key }));
        } }, words)))) : null;
  const seen = new Set();
  const cards = [...eps].reverse().map((e) => {
    const key = JSON.stringify([e.episode, e.made, e.stale, e.video, e.voiced, busy, e === last, ST.editing === e.n]);
    seen.add(e.n);
    let c = ST.cards.get(e.n);
    if (!c || c.key !== key) { c = { key, el: stEpisodeCard(s, e, busy, e === last) }; ST.cards.set(e.n, c); }
    return c.el;
  });
  for (const n of [...ST.cards.keys()]) if (!seen.has(n)) ST.cards.delete(n);
  const tag = h("input", { type: "text", maxlength: 28, value: s.end_tag || "", placeholder: "None", disabled: busy, "aria-label": "Words at the end" });
  const voice = h("input", { type: "text", maxlength: 40, value: s.voice_id || "", placeholder: "The narrator in your settings", disabled: busy, "aria-label": "Narrator voice id", spellcheck: "false" });
  const iro = h("input", { type: "checkbox", checked: s.iro, disabled: busy });
  const keep = $("#main").scrollTop;
  $("#main").replaceChildren(h("div", { class: "view studio ct st" },
    h("a", { class: "ct-back muted", href: "#/stories" }, "‹ Choice stories"),
    h("div", { class: "studio-head" },
      h("div", {}, h("h1", {}, s.name), h("p", { class: "lede" }, s.premise || "A story from your own script.")),
      h("div", { class: "ct-head-btns" },
        h("button", { class: "btn ghost", type: "button", disabled: busy, onclick: () => stRemoveSeries(s) }, icon("trash", 14), "Delete"))),
    ST.error ? h("div", { class: "notice bad", role: "alert" }, ST.error) : null,
    status, vote,
    cards.length ? h("div", { class: "st-eps" }, cards) : (!busy && !s.error ? h("div", { class: "empty ct-none" }, "No episode yet.") : null),
    h("details", { class: "card-sec st-set" },
      h("summary", {}, h("span", { class: "sec-label" }, "Series settings"), h("span", { class: "muted" }, "show")),
      h("div", { class: "ct-row" },
        h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Words at the end"), tag),
        h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Narrator (ElevenLabs voice id)"), voice)),
      h("label", { class: "st-check" }, iro, h("span", {}, "Iro is in the story"), h("span", { class: "muted" }, "applies to episodes written from now on")),
      h("div", { class: "ct-actions" },
        h("button", { class: "btn small", type: "button", disabled: busy,
          onclick: () => stDo(() => api("PUT", `/api/stories/${id}`, { end_tag: tag.value.trim(), voice_id: voice.value.trim(), iro: iro.checked })) }, "Save"),
        h("span", { class: "muted ct-cost" }, "New end words or a new narrator show after you make a video again."))),
    eps.length ? h("p", { class: "field-note ct-where" }, "The files are in ", h("code", {}, s.folder)) : null));
  $("#main").scrollTop = keep;
  if (busy) ST.timer = setTimeout(async () => {
    if (!stOn(s.id)) return;
    try { await stLoad(s.id); } catch { /* shown on the next press */ }
    if (stOn(s.id)) stDraw();
  }, 2000);
}

async function stRemoveSeries(s) {
  if (!await confirmDialog({ title: "Delete this series?", text: `${s.name}: every episode's script and video is deleted from this computer.`, ok: "Delete", danger: true })) return;
  try { await api("DELETE", `/api/stories/${encodeURIComponent(s.id)}`); ST.series = null; ST.home = null; location.hash = "#/stories"; }
  catch (e) { ST.error = e.message; stDraw(); }
}

// --------------------------------------------------------------- Iro explains
// A short lesson video: Iro says every word, a title and one card per point build above him.
const EX = { home: null, lesson: null, timer: null, form: null, error: "", editing: false, card: null };

function exStop() { if (EX.timer) { clearTimeout(EX.timer); EX.timer = null; } }
function exOn(id) { return location.hash === `#/lessons/${encodeURIComponent(id)}`; }
function exState(l) {
  return l.job ? h("span", {}, h("span", { class: "spin" }), l.job.action === "lesson_write" ? " being written" : " making the video")
    : l.error && !l.lesson ? "could not be written"
    : !l.lesson ? "no script yet"
    : l.made ? `video made · ${Math.round(l.seconds || 0)} seconds`
    : l.stale ? "the script changed since the video" : "no video yet";
}
function exCardText(card) {
  if (!card) return "";
  if (card.type === "compare") return `${card.bad_label}: ${card.bad}  →  ${card.good_label}: ${card.good}`;
  if (card.type === "list" || card.type === "steps") return (card.items || []).join(" · ");
  if (card.type === "number") return `${card.value}${card.suffix || ""} ${card.label || ""}`.trim();
  return card.text || "";
}
const EX_CARD_NAMES = { compare: "weak and strong", list: "checklist", type: "typed prompt", rule: "rule", number: "number", steps: "steps" };

async function renderLessons() {
  exStop();
  const main = $("#main");
  if (!EX.home) main.replaceChildren(h("div", { class: "empty" }, h("span", { class: "spin" }), "  Loading…"));
  try { EX.home = await api("GET", "/api/lessons"); }
  catch (e) { if (location.hash === "#/lessons") main.replaceChildren(h("div", { class: "empty" }, e.message)); return; }
  if (location.hash !== "#/lessons") return;
  const d = EX.home;
  if (!EX.form) EX.form = { starter: (d.starters[0] || {}).id || "", topic: "", must: "", name: "", tag: d.default_tag };
  const f = EX.form;
  const note = h("div", { class: "field-note warn", role: "alert" });
  const cost = h("span", { class: "muted ct-cost" });
  const go = h("button", { class: "btn primary", type: "button" }, "Make the lesson");
  const own = h("textarea", { rows: 2, maxlength: 300, placeholder: "Your own topic: one thing about working with AI that people get wrong, and the fix.",
    "aria-label": "Your own topic", oninput: (e) => { f.topic = e.target.value; if (f.topic.trim()) f.starter = ""; drawPick(); } }, f.topic);
  const picks = h("div", { class: "st-starters", role: "radiogroup", "aria-label": "A lesson to start from" });
  const drawPick = () => {
    const typed = !!f.topic.trim();
    picks.replaceChildren(...d.starters.map((s) => h("button", { type: "button", role: "radio", "aria-checked": String(f.starter === s.id && !typed),
      class: `st-starter${f.starter === s.id && !typed ? " on" : ""}`,
      onclick: () => { f.starter = s.id; f.topic = ""; own.value = ""; drawPick(); } },
      h("span", { class: "st-starter-name" }, s.name, h("span", { class: "st-ready" }, "written")),
      h("span", { class: "st-starter-premise" }, s.topic))));
    cost.textContent = `${typed ? "One Claude request for the lesson (a few cents)." : "No Claude request: this lesson is written."} ${d.has_voice_key ? "The voice is about 550 characters of ElevenLabs." : "No ElevenLabs key, so no voice."} Drawing is free.`;
  };
  go.onclick = async () => {
    note.textContent = "";
    const body = { name: f.name.trim(), end_tag: f.tag.trim() || null };
    if (f.topic.trim()) { body.topic = f.topic.trim(); body.must = f.must.trim(); }
    else if (f.starter) body.starter = f.starter;
    else { note.textContent = "Pick a lesson or write a topic."; return; }
    go.disabled = true;
    try {
      const made = await api("POST", "/api/lessons", body);
      EX.form = null; EX.home = null;
      refreshJobs();
      location.hash = `#/lessons/${encodeURIComponent(made.id)}`;
    } catch (e) { note.textContent = e.message; go.disabled = false; }
  };
  drawPick();
  const list = d.lessons || [];
  main.replaceChildren(h("div", { class: "view studio ct st" },
    h("div", { class: "studio-head" },
      h("div", {}, h("h1", {}, "Iro explains"),
        h("p", { class: "lede" }, "A 40 second lesson. Iro stands at the bottom and says every word; above him a giant title, then one card per point: a weak prompt beside a strong one, a checklist, a rule. Drawn by VidGen itself: no picture or clip model."))),
    h("section", { class: "card-sec ct-new" },
      h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "New lesson")),
      picks,
      h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Or your own topic"), own),
      h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "It must mention"),
        h("input", { type: "text", maxlength: 400, placeholder: "Optional. Used with your own topic", value: f.must, oninput: (e) => { f.must = e.target.value; } })),
      h("div", { class: "ct-row" },
        h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Name"),
          h("input", { type: "text", maxlength: 60, placeholder: "For you to tell lessons apart", value: f.name, oninput: (e) => { f.name = e.target.value; } })),
        h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Words at the end"),
          h("input", { type: "text", maxlength: 28, placeholder: "None", value: f.tag, oninput: (e) => { f.tag = e.target.value; } }))),
      note,
      h("div", { class: "ct-actions" }, go, cost)),
    h("div", { class: "ct-list-head" }, h("span", { class: "sec-label" }, "Your lessons"), h("span", { class: "muted" }, list.length ? plural(list.length, "lesson") : "")),
    list.length ? h("div", { class: "ct-batches" }, list.map((l) =>
      h("a", { class: "ct-batch", href: `#/lessons/${encodeURIComponent(l.id)}` },
        h("span", { class: "ct-batch-name" }, l.name),
        h("span", { class: "muted" }, exState(l)),
        h("span", { class: "muted ct-batch-when" }, when(l.created_at)))))
      : h("div", { class: "empty ct-none" }, "No lessons yet. Three are written and ready to draw: start with one of them.")));
  if (list.some((l) => l.job)) EX.timer = setTimeout(() => { if (location.hash === "#/lessons") renderLessons(); }, 3000);
}

async function exLoad(id) {
  EX.lesson = await api("GET", `/api/lessons/${encodeURIComponent(id)}`);
  return EX.lesson;
}

async function renderLesson(id) {
  exStop();
  const main = $("#main");
  if (!EX.lesson || EX.lesson.id !== id) {
    EX.lesson = null; EX.error = ""; EX.editing = false; EX.card = null;
    main.replaceChildren(h("div", { class: "empty" }, h("span", { class: "spin" }), "  Loading…"));
  }
  try { await exLoad(id); }
  catch (e) {
    if (exOn(id)) main.replaceChildren(h("div", { class: "empty" }, `${e.message}. `, h("a", { href: "#/lessons", class: "muted" }, "Back to Iro explains")));
    return;
  }
  if (exOn(id)) exDraw();
}

async function exDo(fn) {
  const id = EX.lesson.id;
  EX.error = "";
  try {
    const out = await fn();
    if (out && out.id === id) EX.lesson = out; else await exLoad(id);
    refreshJobs();
  } catch (e) { EX.error = e.message; }
  if (exOn(id)) exDraw();
}

function exParts(lesson) {
  return [{ kind: "hook", where: "Hook", ...lesson.hook },
    ...lesson.points.map((p, k) => ({ kind: "point", where: p.label || `Point ${k + 1}`, k, ...p })),
    { kind: "close", where: "Close", ...lesson.close }];
}

function exLessonCard(l, busy) {
  const id = encodeURIComponent(l.id);
  const lesson = l.lesson;
  const pic = l.video
    ? h("video", { class: "st-video", src: l.video, poster: l.cover || undefined, controls: true, playsinline: true, preload: "none" })
    : h("div", { class: "st-video waiting" }, busy ? h("span", { class: "spin" }) : h("span", { class: "muted" }, "not made yet"));
  const parts = exParts(lesson);
  let body;
  if (EX.editing) {
    const edit = parts.map((p) => ({ title: p.title, say: p.say }));
    const all = h("textarea", { class: "ct-list st-json", rows: 16, spellcheck: "false", "aria-label": "The whole lesson as JSON" }, JSON.stringify(lesson, null, 1));
    let useJson = false;
    const adv = h("details", { class: "st-adv", ontoggle: (ev) => { useJson = ev.target.open; } },
      h("summary", {}, "Cards, notes, the stamp and the caption (JSON)"),
      h("p", { class: "field-note" }, "While this is open, saving uses what is written here and ignores the fields above."), all);
    body = h("form", { class: "st-edit", onsubmit: (ev) => { ev.preventDefault(); exDo(async () => {
        let script;
        if (useJson) { try { script = JSON.parse(all.value); } catch (err) { throw new Error(`The JSON does not parse: ${err.message}`); } }
        else {
          script = JSON.parse(JSON.stringify(lesson));
          parts.forEach((p, k) => {
            const into = p.kind === "hook" ? script.hook : p.kind === "close" ? script.close : script.points[p.k];
            if (p.kind === "point" && into.accent && !edit[k].title.toUpperCase().includes(into.accent)) into.accent = "";
            into.title = edit[k].title; into.say = edit[k].say;
          });
        }
        const out = await api("PUT", `/api/lessons/${id}/script`, { script });
        EX.editing = false;
        return out;
      }); } },
      parts.map((p, k) => h("div", { class: "ex-part-edit" },
        h("span", { class: "st-part" }, p.where),
        h("input", { type: "text", maxlength: 40, "aria-label": `${p.where}: the title on screen`, value: p.title, oninput: (ev) => { edit[k].title = ev.target.value; } }),
        h("textarea", { rows: 2, "aria-label": `${p.where}: what Iro says`, oninput: (ev) => { edit[k].say = ev.target.value; } }, p.say))),
      adv,
      h("div", { class: "ct-actions" },
        h("button", { class: "btn primary small", type: "submit" }, "Save the lesson"),
        h("button", { class: "btn ghost small", type: "button", onclick: () => { EX.editing = false; exDraw(); } }, "Cancel"),
        h("span", { class: "muted ct-cost" }, "Changed words are read again when you make the video.")));
  } else {
    const copy = h("button", { class: "link-btn quiet", type: "button",
      onclick: async () => { try { await navigator.clipboard.writeText(lesson.caption || ""); toast("Caption copied", "ok"); } catch { toast("Could not copy from this page", "bad"); } } }, "Copy caption");
    body = h("div", { class: "st-script" },
      h("ol", { class: "ex-parts" }, parts.map((p) => h("li", { class: "ex-part" },
        h("div", { class: "ex-part-head" }, h("span", { class: "st-part" }, p.where), h("span", { class: "ex-title" }, p.title),
          p.stamp ? h("span", { class: "st-voted" }, p.stamp) : null),
        h("span", { class: "st-say" }, p.say),
        p.card ? h("span", { class: "st-where" }, `${EX_CARD_NAMES[p.card.type] || p.card.type}: ${exCardText(p.card)}`) : null))),
      lesson.caption ? h("div", { class: "st-caption" }, h("span", { class: "sec-label" }, "Caption"), h("span", {}, lesson.caption)) : null,
      h("div", { class: "st-foot" },
        lesson.caption ? copy : null,
        l.video ? h("a", { class: "link-btn quiet", href: l.video, download: `${l.id}.mp4` }, "Download") : null,
        l.cover ? h("a", { class: "link-btn quiet", href: l.cover, download: `${l.id}-cover.jpg` }, "Download cover") : null,
        h("button", { class: "link-btn quiet", type: "button", disabled: busy, onclick: () => { EX.editing = true; exDraw(); } }, "Edit lesson"),
        h("button", { class: "link-btn quiet", type: "button", disabled: busy,
          onclick: () => exDo(() => api("POST", `/api/lessons/${id}/render`, { again: l.made })) }, l.made ? "Make the video again" : "Make the video"),
        l.topic ? h("button", { class: "link-btn quiet", type: "button", disabled: busy, onclick: () => exRewrite(l) }, "Write it again") : null));
  }
  return h("article", { class: "st-ep" },
    h("div", { class: "st-ep-pic" }, pic),
    h("div", { class: "st-ep-body" },
      h("div", { class: "st-ep-head" }, h("h2", {}, lesson.title || l.name)),
      h("div", { class: "st-meta muted" }, [l.seconds ? `${Math.round(l.seconds)} seconds` : null, `${l.words} words`,
        l.video ? (l.voiced ? "with the voice" : "no voice") : null, l.stale ? "the lesson changed since this video was made" : null].filter(Boolean).join(" · ")),
      body));
}

async function exRewrite(l) {
  if (!await confirmDialog({ title: "Write this lesson again?",
    text: "Claude writes a new lesson about the same topic (one request, a few cents). The lesson here now is replaced, then the video is made again.", ok: "Write it again" })) return;
  exDo(() => api("POST", `/api/lessons/${encodeURIComponent(l.id)}/write`, {}));
}

function exDraw() {
  exStop();
  const l = EX.lesson;
  if (!l) return;
  const id = encodeURIComponent(l.id);
  const busy = !!l.job;
  const writing = busy && l.job.action === "lesson_write";
  const status = busy
    ? h("div", { class: "notice info ct-status", role: "status" }, h("span", { class: "spin" }),
        writing ? " Claude is writing the lesson. This takes about a minute." : " Making the video: the voice reads it, then VidGen draws it. About a minute. You can leave this page.")
    : l.error ? h("div", { class: "notice bad", role: "alert" }, h("b", {}, "The lesson could not be written. "), l.error, " ",
        l.topic ? h("button", { class: "link-btn", type: "button", onclick: () => exDo(() => api("POST", `/api/lessons/${id}/write`, {})) }, "Try again") : null)
    : null;
  let card = null;
  if (l.lesson) {
    const key = JSON.stringify([l.lesson, l.made, l.stale, l.video, l.voiced, busy, EX.editing]);
    if (!EX.card || EX.card.key !== key) EX.card = { key, el: exLessonCard(l, busy) };
    card = EX.card.el;
  }
  const tag = h("input", { type: "text", maxlength: 28, value: l.end_tag || "", placeholder: "None", disabled: busy, "aria-label": "Words at the end" });
  const voice = h("input", { type: "text", maxlength: 40, value: l.voice_id || "", placeholder: "The narrator in your settings", disabled: busy, "aria-label": "Voice id", spellcheck: "false" });
  const keep = $("#main").scrollTop;
  $("#main").replaceChildren(h("div", { class: "view studio ct st" },
    h("a", { class: "ct-back muted", href: "#/lessons" }, "‹ Iro explains"),
    h("div", { class: "studio-head" },
      h("div", {}, h("h1", {}, l.name), h("p", { class: "lede" }, l.topic || "A lesson from your own script.")),
      h("div", { class: "ct-head-btns" },
        h("button", { class: "btn ghost", type: "button", disabled: busy, onclick: () => exRemove(l) }, icon("trash", 14), "Delete"))),
    EX.error ? h("div", { class: "notice bad", role: "alert" }, EX.error) : null,
    status,
    card ? h("div", { class: "st-eps" }, card) : (!busy && !l.error ? h("div", { class: "empty ct-none" }, "No script yet.") : null),
    h("details", { class: "card-sec st-set" },
      h("summary", {}, h("span", { class: "sec-label" }, "Lesson settings"), h("span", { class: "muted" }, "show")),
      h("div", { class: "ct-row" },
        h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Words at the end"), tag),
        h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Voice (ElevenLabs voice id)"), voice)),
      h("div", { class: "ct-actions" },
        h("button", { class: "btn small", type: "button", disabled: busy,
          onclick: () => exDo(() => api("PUT", `/api/lessons/${id}`, { end_tag: tag.value.trim(), voice_id: voice.value.trim() })) }, "Save"),
        h("span", { class: "muted ct-cost" }, "New end words or a new voice show after you make the video again."))),
    l.lesson ? h("p", { class: "field-note ct-where" }, "The files are in ", h("code", {}, l.folder)) : null));
  $("#main").scrollTop = keep;
  if (busy) EX.timer = setTimeout(async () => {
    if (!exOn(l.id)) return;
    try { await exLoad(l.id); } catch { /* shown on the next press */ }
    if (exOn(l.id)) exDraw();
  }, 2000);
}

async function exRemove(l) {
  if (!await confirmDialog({ title: "Delete this lesson?", text: `${l.name}: its script and its video are deleted from this computer.`, ok: "Delete", danger: true })) return;
  try { await api("DELETE", `/api/lessons/${encodeURIComponent(l.id)}`); EX.lesson = null; EX.home = null; location.hash = "#/lessons"; }
  catch (e) { EX.error = e.message; exDraw(); }
}

// The ElevenLabs voice list (free, cached on the server). Loaded once; "refresh" asks again.
async function loadVoices(refresh) {
  try {
    const r = await api("GET", `/api/voices${refresh ? "?refresh=true" : ""}`);
    S.voices = r.voices || []; S.voicesError = r.error;
  } catch (e) { S.voices = []; S.voicesError = e.message; }
  return S.voices;
}
function voiceLabel(v) {
  return [v.name, [v.gender, (v.age || "").replace("_", " "), v.accent].filter(Boolean).join(", ")].filter(Boolean).join(" · ");
}
function playPreview(voiceId, btn) {
  const v = (S.voices || []).find((x) => x.voice_id === voiceId);
  if (S.preview) { S.preview.pause(); S.preview = null; }
  if (!v || !v.preview_url) { toast("No preview for this voice.", "bad"); return; }
  const a = new Audio(v.preview_url); S.preview = a;
  btn.textContent = "■"; a.onended = a.onpause = () => { btn.textContent = "▶"; };
  a.play().catch(() => { btn.textContent = "▶"; toast("Could not play the preview.", "bad"); });
}
function voiceSelect(current, onChange, { emptyLabel, label }) {
  const known = (S.voices || []).some((v) => v.voice_id === current);
  return h("select", { "aria-label": label, onchange: (e) => onChange(e.target.value) },
    emptyLabel ? h("option", { value: "", selected: !current }, emptyLabel) : null,
    current && !known ? h("option", { value: current, selected: true }, `${current.slice(0, 10)}… (not in your list)`) : null,
    (S.voices || []).map((v) => h("option", { value: v.voice_id, selected: v.voice_id === current }, voiceLabel(v))));
}

async function loadChars() {
  try { S.chars = await api("GET", "/api/characters"); S.charsLoaded = true; } catch { S.chars = S.chars || []; }
  const c = $("#char-count"); if (c) c.textContent = S.chars.length ? S.chars.length : "";
}

async function refreshRuns() {
  try { S.runs = await api("GET", "/api/runs"); } catch (e) { toast(`runs: ${e.message}`, "bad"); }
  renderSidebar();
}

async function loadRun(runId, { keepDraft = true } = {}) {
  try {
    const run = await api("GET", `/api/runs/${encodeURIComponent(runId)}`);
    if (S.runId !== runId) return;
    S.run = run;
    const dirty = S.draft && S.draftFor === runId && draftChanged().size;
    if (!keepDraft || !dirty || S.draftFor !== runId) {
      S.draft = run.script ? structuredClone(run.script) : null;
      S.draftFor = runId;
    }
    if (!keepDraft || S.storyFor !== runId || !storyChanged()) {
      S.storyDraft = run.story ? structuredClone(run.story) : null;
      S.storyFor = runId;
    }
    renderMain();
  } catch (e) {
    if (S.runId !== runId) return;
    S.run = null;
    $("#main").replaceChildren(h("div", { class: "empty" }, e.status === 404 ? "This run no longer exists." : e.message));
  }
}

async function refreshJobs() {
  let jobs;
  try { jobs = await api("GET", "/api/jobs"); } catch { return; }
  const finished = [];
  for (const j of jobs) {
    const prev = S.jobStatus.get(j.id);
    // A job that was active, or one that started and finished between two polls (after the
    // first load), has just finished.
    if (!ACTIVE.has(j.status) && (prev ? ACTIVE.has(prev) : S.jobsLoaded)) finished.push(j);
    S.jobStatus.set(j.id, j.status);
  }
  S.jobsLoaded = true;
  const busyBefore = S.runId && runBusy(S.runId);
  S.jobs = jobs;
  const busyAfter = S.runId && runBusy(S.runId);
  for (const j of finished) onJobFinished(j);
  if (!S.viewPinned || !S.viewJob) {
    const running = jobs.find((j) => j.status === "running");
    if (running && running.id !== S.viewJob) watchJob(running.id, false);
    else if (!S.viewJob && jobs.length) watchJob(jobs[0].id, false);
  }
  renderDrawer();
  if (busyBefore !== busyAfter && !finished.some((j) => j.run_id === S.runId)) renderMain();
  paintProgress();
  if (finished.length || jobs.some((j) => ACTIVE.has(j.status) && !S.runs.some((r) => r.run_id === j.run_id))) refreshRuns();
}

function onJobFinished(job) {
  if (job.run_id) S.stamps[job.run_id] = Date.now();
  toast(`${job.action.startsWith("contrast") || job.action.startsWith("story") || job.action.startsWith("lesson") ? jobLabel(job) : job.action}${job.params && job.params.step ? ` ${job.params.step}` : ""} ${job.status === "done" ? "finished" : "failed"}${job.error ? `: ${job.error}` : ""}`,
    job.status === "done" ? "ok" : "bad");
  if (job.run_id && job.run_id === S.runId) loadRun(S.runId);
  if (job.action === "draw_character") {
    loadChars().then(() => { if (location.hash.startsWith("#/characters")) route(); });
  }
  if (job.action.startsWith("contrast") && location.hash.startsWith("#/contrast")) { CT.home = null; route(); }
  if (job.action.startsWith("story") && location.hash.startsWith("#/stories")) { ST.home = null; route(); }
  if (job.action.startsWith("lesson") && location.hash.startsWith("#/lessons")) { EX.home = null; route(); }
  if (job.action.startsWith("ugc") && location.hash.startsWith("#/ugc")) { UG.home = null; route(); }
  if (job.action === "ugc_post") toast(job.status === "done" ? "Sent to Post Bridge" : "Posting failed: see the video's page", job.status === "done" ? "ok" : "bad");
}

let pollTimer = null;
function schedulePoll() {
  clearTimeout(pollTimer);
  const busy = S.jobs.some((j) => ACTIVE.has(j.status));
  pollTimer = setTimeout(async () => { await refreshJobs(); await refreshOpenRun(); schedulePoll(); }, busy ? 1500 : 5000);
}

// While a job works on the open run, show new thumbnails / clips / lines as they land. Only
// re-render when the step counts move, so scrolling, hovering and typing are not disturbed.
let lastProgressCheck = 0;
let lastProgressMark = "";
async function refreshOpenRun() {
  if (!S.runId || !S.run || !S.jobs.some((j) => j.run_id === S.runId && j.status === "running")) return;
  // Look again as soon as the job reports another finished piece, else every few seconds.
  const job = S.jobs.find((j) => j.run_id === S.runId && j.status === "running");
  const mark = job && job.progress ? `${job.id}:${job.progress.step}:${job.progress.done}` : "";
  if (mark === lastProgressMark && Date.now() - lastProgressCheck < 3000) return;
  lastProgressMark = mark;
  lastProgressCheck = Date.now();
  const key = (steps) => JSON.stringify(Object.values(steps).map((s) => s.done));
  try {
    const runs = await api("GET", "/api/runs");
    const fresh = runs.find((r) => r.run_id === S.runId);
    S.runs = runs; renderSidebar();
    if (fresh && (key(fresh.steps) !== key(S.run.steps) || (fresh.review_mark || 0) !== (S.run.review_mark || 0))) {
      S.stamps[S.runId] = Date.now();
      await loadRun(S.runId);
    }
  } catch { /* next poll */ }
}

// ------------------------------------------------------------ progress bar
const STEP_DOING = { script: "Writing the script", images: "Drawing images", video: "Animating clips",
  voice: "Recording voices", assemble: "Putting the video together", story: "Writing the story",
  scenes: "Coding the scenes", render: "Rendering the video" };

function elapsed(iso) {
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (!iso || isNaN(s)) return "";
  return s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`
    : `${Math.floor(s / 3600)}h ${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}m`;
}

// What to show for a run's active job. size: "full" (run page), "line" (job bar), "mini" (sidebar).
function progressKids(job, size) {
  if (!job) return [];
  const bar = (pct, moving) => h("div", { class: `pbar${moving ? " moving" : ""}`, role: "progressbar",
    "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(pct) },
    h("div", { class: "pbar-fill", style: `width:${Math.max(pct, moving ? 100 : 2)}%` }));
  if (job.status === "queued") {
    return size === "mini" ? [] : [h("div", { class: "p-line" }, h("span", { class: "p-what" }, "Waiting for the job ahead to finish"))];
  }
  const p = job.progress;
  if (!p) return size === "mini" ? [bar(0, true)] : [h("div", { class: "p-line" }, h("span", { class: "p-what" }, "Starting…")), bar(0, true)];
  const counted = p.total > 0;
  if (size === "mini") return [bar(p.percent, !counted && p.count === 1)];
  const what = STEP_DOING[p.step] || p.step;
  // A long single piece of work says where it is itself ("final mix 40%").
  const detail = p.note ? p.note : counted ? (p.unit ? `${p.done} of ${p.total} ${p.unit}` : "") : "";
  const stepOf = p.count > 1 ? `Step ${p.index} of ${p.count}` : "";
  // A one-step job with nothing to count (the script) has no meaningful percentage.
  const pct = p.count === 1 && !counted ? "" : `${p.percent}%`;
  const line = h("div", { class: "p-line" },
    h("span", { class: "p-what" }, what, detail ? h("span", { class: "p-detail" }, ` · ${detail}`) : null),
    h("span", { class: "p-meta" }, [stepOf, pct, job.started_at ? elapsed(job.started_at) : ""].filter(Boolean).join(" · ")));
  return [line, bar(p.percent, !counted)];
}

function activeJobFor(runId) {
  return S.jobs.find((j) => j.run_id === runId && j.status === "running")
    || S.jobs.find((j) => j.run_id === runId && j.status === "queued");
}

// Fill every progress slot on the page from the latest job list (called on each poll, so the
// bars move without re-rendering the page around them).
function paintProgress() {
  document.querySelectorAll("[data-progress-run]").forEach((el) => {
    const kids = progressKids(activeJobFor(el.dataset.progressRun), el.dataset.size || "full");
    el.replaceChildren(...kids);
    el.classList.toggle("empty", !kids.length);
  });
  const slot = $("#drawer-progress");
  if (slot) {
    const running = S.jobs.find((j) => j.status === "running");
    const p = running && running.progress;
    slot.replaceChildren(...(running ? [h("div", { class: `pbar${!p || !p.total ? " moving" : ""}` },
      h("div", { class: "pbar-fill", style: `width:${p && p.total ? Math.max(p.percent, 2) : 100}%` })),
      p && (p.total || p.count > 1) ? h("span", { class: "p-pct" }, `${p.percent}%`) : null].filter(Boolean) : []));
  }
}
function progressSlot(runId, size) {
  const el = h("div", { class: `progress ${size}`, "data-progress-run": runId, "data-size": size });
  const kids = progressKids(activeJobFor(runId), size);
  el.replaceChildren(...kids);
  el.classList.toggle("empty", !kids.length);
  return el;
}

// ---------------------------------------------------------- caption styles
function captionStyles() { return (S.config && S.config.caption_styles) || []; }
function captionTitle(id) { const c = captionStyles().find((x) => x.id === id); return c ? c.title : id; }
function captionPreview(formatName, id) {
  if (id === "off") return h("div", { class: "cap-img off" }, "No captions");
  const img = h("img", { class: "cap-img", loading: "lazy", alt: "", src: `/caption-preview/${encodeURIComponent(formatName)}/${encodeURIComponent(id)}` });
  img.addEventListener("error", () => img.replaceWith(h("div", { class: "cap-img off" }, "Aa")));
  return img;
}
// The picker on the create screen: one tile per style, drawn the way this format will show it.
function captionPicker(formatName, value, onChange) {
  const box = h("div", { class: "cap-grid", role: "radiogroup", "aria-label": "Caption style" });
  const draw = (current) => box.replaceChildren(...captionStyles().map((c) =>
    h("button", { type: "button", class: `cap-tile${c.id === current ? " on" : ""}`, role: "radio", "aria-checked": String(c.id === current),
      title: c.note, onclick: () => { draw(c.id); onChange(c.id); } },
      captionPreview(formatName, c.id), h("span", { class: "cap-name" }, c.title))));
  draw(value);
  return box;
}

function captionsPanel(run, busy) {
  const code = run.engine === "claude_code";
  const box = h("section", { class: "captions-panel", "aria-label": "Captions" });
  const draw = () => {
    const current = run.caption_style || "format";
    const sel = h("select", { "aria-label": "Caption style", disabled: busy, onchange: async (e) => {
      try {
        const r = await api("PUT", `/api/runs/${encodeURIComponent(run.run_id)}/captions`, { style: e.target.value });
        run.caption_style = r.caption_style;
        S.captionRedo = r.assembled ? run.run_id : null;
      } catch (err) { toast(err.message, "bad"); }
      draw();
    } }, captionStyles().map((c) => h("option", { value: c.id, selected: c.id === current }, c.title)));
    const redo = S.captionRedo === run.run_id;
    const setWords = async (n) => {
      if (n === run.caption_words) return;
      try {
        const r = await api("PUT", `/api/runs/${encodeURIComponent(run.run_id)}/caption-words`, { words: n });
        run.caption_words = r.caption_words;
        S.captionRedo = r.assembled ? run.run_id : null;
      } catch (err) { toast(err.message, "bad"); }
      draw();
    };
    const setSize = async (v) => {
      if (v === (run.caption_size || 1)) return;
      try {
        const r = await api("PUT", `/api/runs/${encodeURIComponent(run.run_id)}/caption-size`, { size: v });
        run.caption_size = r.caption_size;
        S.captionRedo = r.assembled ? run.run_id : null;
      } catch (err) { toast(err.message, "bad"); }
      draw();
    };
    box.replaceChildren(...[
      h("div", { class: "panel-title" }, "Captions"),
      h("div", { class: "cap-row" }, captionPreview(run.format, current), sel),
      current !== "off" ? h("div", { class: "mix-row" }, h("label", {}, "Size"),
        chips([[0.85, "Small"], [1, "Normal"], [1.2, "Large"], [1.45, "Extra large"]], run.caption_size || 1, setSize, "Caption size")) : null,
      current !== "off" ? h("div", { class: "mix-row" }, h("label", {}, "Words at a time"),
        chips([[1, "1"], [2, "2"], [3, "3"]], run.caption_words || 1, setWords, "Words shown at a time"),
        h("div", { class: "field-note" }, "One word pops with the voice. Two or three read like a sentence, split evenly so no word is left on its own.")) : null,
      redo ? h("div", { class: "notice" }, `The finished video still has the old captions. `,
        h("button", { class: "btn small", disabled: busy, onclick: () => { S.captionRedo = null; code ? runCodeStep(run, "render") : runStep(run, "assemble"); } }, code ? "Render again" : "Assemble again"),
        h("div", { class: "field-note" }, code ? "The picture is kept as it is and only the captions are redone, so it takes seconds and costs nothing."
          : "Assembling makes no API calls, so it costs nothing.")) : null,
      !redo ? h("div", { class: "field-note" }, code ? "Change the look any time. Only the captions are redone, which is free."
        : "Change the look any time. Only the assemble step runs again, which is free.") : null,
    ].filter(Boolean));
  };
  draw();
  return box;
}

// ------------------------------------------------------------ music panel
// This video's track and how loud everything is (music.py on the server). The music sits low
// under the talking and comes up when the montage starts; "Mix the sound again" puts the new
// sound on the picture the video already has, in seconds.
function clock(seconds) {
  const t = Math.max(0, Math.round(Number(seconds) || 0));
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
}

function musicPanel(run, busy) {
  const box = h("section", { class: "captions-panel music-panel", "aria-label": "Music" });
  const rid = encodeURIComponent(run.run_id);
  const keys = ["track", "level", "loud", "voices", "speed", "start"];
  const now = () => Object.fromEntries(keys.map((k) => [k, run.music[k]]));
  const sameAs = (d) => !!d && keys.every((k) => d[k] === run.music[k]);
  if (!S.musicLib) {
    api("GET", "/api/music").then((r) => { S.musicLib = r; draw(); }).catch(() => { S.musicLib = { tracks: [], default: null, limits: {}, max_mb: 40 }; draw(); });
  }
  // One save at a time, the latest values last: a slider moved with the arrow keys reports
  // every step, and saves racing each other could land out of order.
  let sending = null, again = false;
  const send = async () => {
    if (sending) { again = true; return sending; }
    sending = (async () => {
      do {
        again = false;
        try {
          const r = await api("PUT", `/api/runs/${rid}/music`, now());
          if (!again) run.music = { ...r.music, loud_shot: run.music.loud_shot };
          S.musicLib = { ...S.musicLib, tracks: r.tracks, default: r.default };
          S.musicRedo = r.assembled ? run.run_id : null;
        } catch (e) { toast(e.message, "bad"); again = false; }
      } while (again);
      sending = null;
      draw();
    })();
    return sending;
  };
  const save = (change) => {
    // A first track on a video that had no music of its own starts at the usual levels
    // (quiet under the talking, up for the montage), not at the config's one level.
    const fresh = !run.music.own && change.track ? Object.fromEntries(["level", "loud"].map((k) => [k, ((S.musicLib.limits || {})[k] || [run.music[k]])[0]])) : {};
    run.music = { ...run.music, ...fresh, ...change };
    return send();
  };
  const upload = async (file) => {
    if (!file) return;
    const max = (S.musicLib && S.musicLib.max_mb) || 40;
    if (file.size > max * 1024 * 1024) { toast(`That file is larger than ${max} MB.`, "bad"); return; }
    S.musicBusy = true; draw();
    try {
      const title = file.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim();
      const r = await api("POST", "/api/music", { title, filename: file.name, file: await readFile(file) });
      S.musicLib = { ...S.musicLib, tracks: r.tracks, default: r.default };
      S.musicBusy = false;
      await save({ track: r.added.name });
      toast(`Added \u201c${r.added.title}\u201d`, "ok");
    } catch (e) { S.musicBusy = false; toast(e.message, "bad"); draw(); }
  };
  // One player for the panel, kept through redraws so the track keeps playing while a speed is
  // picked. It plays the way the video will: at the chosen speed, lower with it (the browser
  // is told not to hold the pitch), and from the chosen start.
  // (One element for the whole page, S.musicPlayer: the run page is drawn again whenever a job
  // reports, and a player made afresh each time would stop, or keep playing with no controls.)
  const player = S.musicPlayer || (S.musicPlayer = h("audio", { class: "voice-player", controls: true, preload: "none" }));
  const tryOut = (track, m) => {
    if (player.getAttribute("src") !== track.url) player.src = track.url;
    for (const k of ["preservesPitch", "mozPreservesPitch", "webkitPreservesPitch"]) { try { player[k] = false; } catch { /* not in this browser */ } }
    player.defaultPlaybackRate = m.speed; player.playbackRate = m.speed;
    const from = Number(m.start) || 0;
    player.onplay = () => { if (player.currentTime < from - 0.05) player.currentTime = from; };
    player.onloadedmetadata = () => { player.playbackRate = m.speed; if (from > 0 && player.currentTime < from) player.currentTime = from; };
    return player;
  };
  const slider = (key, label, note) => {
    const [, low, high] = (S.musicLib.limits || {})[key] || [0, 0, 1];
    const out = h("span", { class: "mix-val" }, `${Math.round(run.music[key] * 100)}%`);
    const id = `mix-${key}`;
    return h("div", { class: "mix-row" },
      h("label", { for: id }, label), out,
      h("input", { id, type: "range", min: String(low * 100), max: String(high * 100), step: "1", value: String(Math.round(run.music[key] * 100)), disabled: busy,
        oninput: (e) => { out.textContent = `${e.target.value}%`; },
        onchange: (e) => save({ [key]: Number(e.target.value) / 100 }) }),
      note ? h("div", { class: "field-note" }, note) : null);
  };
  const draw = () => {
    const lib = S.musicLib;
    if (!lib) { box.replaceChildren(h("div", { class: "panel-title" }, "Music"), h("div", { class: "field-note" }, "Loading your tracks\u2026")); return; }
    const m = run.music;
    const picked = lib.tracks.find((t) => t.name === m.track);
    const pick = h("input", { type: "file", accept: "audio/*,video/mp4,video/quicktime,video/webm,.mp3,.wav,.m4a,.aac,.ogg,.flac,.mp4,.mov", hidden: true,
      onchange: (e) => upload(e.target.files[0]) });
    const sel = h("select", { "aria-label": "Track", disabled: busy || S.musicBusy, onchange: (e) => save({ track: e.target.value }) },
      h("option", { value: "", selected: !m.track }, m.playing && !m.own ? `The track set in the config (${m.title})` : "No music"),
      lib.tracks.map((t) => h("option", { value: t.name, selected: t.name === m.track }, `${t.title}${t.seconds ? ` \u00b7 ${clock(t.seconds)}` : ""}`)));
    const redo = S.musicRedo === run.run_id && run.final_video;
    const isDefault = sameAs(lib.default);
    const hasMusic = !!m.playing;
    const focused = box.contains(document.activeElement) ? document.activeElement.id : "";
    box.replaceChildren(...[
      h("div", { class: "panel-title" }, "Music"),
      h("div", { class: "music-pick" }, sel,
        h("button", { class: "btn small", type: "button", disabled: busy || S.musicBusy, onclick: () => pick.click() }, S.musicBusy ? "Adding\u2026" : "Add a track"), pick),
      !lib.tracks.length ? h("div", { class: "field-note" }, `Add an mp3, wav or m4a you have (or a video file, and its sound is used). Up to ${lib.max_mb} MB. It stays on this computer.`) : null,
      picked ? tryOut(picked, m) : null,
      picked && m.own ? h("div", { class: "field-note" }, Math.abs(m.speed - 1) > 0.001 || m.start > 0
        ? `Plays as the video will: at ${Math.round(m.speed * 100)}% speed${m.start > 0 ? `, from ${clock(m.start)} in` : ""}. Change the speed while it plays to compare.`
        : "Press play, then try the speeds below: the track changes as you pick.") : null,
      hasMusic ? slider(run.engine === "claude_code" ? "loud" : "level", run.engine === "claude_code" ? "Music" : "Music under the talking") : null,
      hasMusic && run.engine !== "claude_code" ? slider("loud", "Music in the montage",
        m.loud_shot ? `Comes up at shot ${m.loud_shot}, where the montage starts, and stays up to the end.` : "This script has no montage, so the music stays at the first level all the way.") : null,
      slider("voices", "Voices and clip sound"),
      hasMusic && m.own ? h("div", { class: "mix-row" }, h("label", {}, "Speed"),
        chips([[1, "Normal"], [0.85, "Slowed"], [0.8, "Slower"], [0.75, "Very slow"], [1.15, "Sped up"]], [1, 0.85, 0.8, 0.75, 1.15].includes(m.speed) ? m.speed : null, (v) => save({ speed: v }), "Track speed"),
        h("div", { class: "field-note" }, "Slowed plays the track slower and lower, like the slowed versions of a song.")) : null,
      hasMusic && m.own ? h("div", { class: "mix-row start" }, h("label", { for: "mix-start" }, "Start the track at"),
        h("input", { id: "mix-start", type: "number", min: "0", step: "1", value: String(m.start), disabled: busy, inputmode: "numeric",
          onchange: (e) => save({ start: Math.max(0, Number(e.target.value) || 0) }) }), h("span", { class: "dim" }, "seconds in")) : null,
      redo && run.engine === "claude_code" ? h("div", { class: "notice" }, "The finished video still has the old sound. ",
        h("button", { class: "btn small", disabled: busy, onclick: () => { S.musicRedo = null; runCodeStep(run, "render"); } }, "Render again"),
        h("div", { class: "field-note" }, "HyperFrames renders the video again with the new music, on this computer. It takes a minute or two and costs nothing.")) : null,
      redo && run.engine !== "claude_code" ? h("div", { class: "notice" }, "The finished video still has the old sound. ",
        run.can_remix
          ? h("button", { class: "btn small", disabled: busy, onclick: () => { S.musicRedo = null; releaseMedia(); submit(api("POST", `/api/runs/${rid}/remix`, {}), "sound mix"); } }, "Mix the sound again")
          : h("button", { class: "btn small", disabled: busy, onclick: () => { S.musicRedo = null; runStep(run, "assemble"); } }, "Assemble again"),
        h("div", { class: "field-note" }, run.can_remix ? "Only the sound is made again, on the same picture. It takes seconds and costs nothing." : "Assembling makes no API calls, so it costs nothing.")) : null,
      !redo && run.final_video && run.can_remix ? h("div", { class: "field-note" }, "Change a level, then mix the sound again: the picture is kept, so it takes seconds.") : null,
      m.own ? h("div", { class: "music-default" }, isDefault
        ? ["New videos start with this music. ", h("button", { class: "link-btn", type: "button", onclick: async () => {
            try { const r = await api("PUT", "/api/music/default", { music: null }); S.musicLib = { ...S.musicLib, default: r.default }; } catch (e) { toast(e.message, "bad"); } draw(); } }, "Stop")]
        : h("button", { class: "link-btn", type: "button", onclick: async () => {
            try { const r = await api("PUT", "/api/music/default", { music: now() }); S.musicLib = { ...S.musicLib, default: r.default }; toast("New videos will start with this music", "ok"); } catch (e) { toast(e.message, "bad"); } draw(); } },
            "Use this music and these levels for new videos")) : null,
      picked ? h("div", { class: "music-default" }, h("button", { class: "link-btn quiet", type: "button", disabled: busy, onclick: async () => {
        const ok = await confirmDialog({ title: `Remove \u201c${picked.title}\u201d from your tracks?`, ok: "Remove", danger: true,
          text: "The file is deleted from this computer's VidGen folder. Videos already made keep their sound." });
        if (!ok) return;
        try { const r = await api("DELETE", `/api/music/${encodeURIComponent(picked.name)}`); S.musicLib = { ...S.musicLib, tracks: r.tracks, default: r.default }; await save({ track: "" }); }
        catch (e) { toast(e.message, "bad"); draw(); } } }, "Remove this track")) : null,
    ].flat().filter(Boolean));
    if (focused) { const el = box.querySelector(`#${focused}`); if (el) el.focus(); }
  };
  draw();
  return box;
}

// ------------------------------------------------------------ sound panel
// Clip quality for this video: 480p or 720p clips from now on (clip_quality.py on the server).
function qualityPanel(run, busy) {
  const box = h("section", { class: "captions-panel quality-panel", "aria-label": "Clip quality" });
  const draw = () => {
    const now = run.clip_quality || "480p";
    const set = async (v) => {
      if (v === now) return;
      try {
        const r = await api("PUT", `/api/runs/${encodeURIComponent(run.run_id)}/clip-quality`, { quality: v });
        run.clip_quality = r.clip_quality; S.quality = r.clip_quality; S.qualityChanged = run.run_id;
      } catch (e) { toast(e.message, "bad"); }
      draw();
    };
    const clips = run.shots.filter((s) => s.clip).map((s) => s.n);
    const changed = S.qualityChanged === run.run_id && clips.length;
    box.replaceChildren(...[
      h("div", { class: "panel-title" }, "Clip quality"),
      chips(QUALITY.map(([v, t]) => [v, `${t} · ${v}`]), now, set, "Clip quality for this video"),
      changed ? h("div", { class: "notice" },
        `The ${clips.length} clips made so far stay as they are. New and redone clips are made at ${now}. `,
        h("button", { class: "btn small", disabled: busy, onclick: () => { S.qualityChanged = null; runStep(run, "video", clips); } }, `Redo all ${clips.length} clips at ${now}`))
        : h("div", { class: "field-note" }, now === "720p"
          ? "Clips are made at 720p: sharper, a little over twice the cost of 480p."
          : "Clips are made at 480p. Switch to Sharp for 720p clips: crisper faces and edges, a little over twice the cost per clip."),
    ].filter(Boolean));
  };
  draw();
  return box;
}

// The video model for this video's clips from now on (video_model.py on the server).
function modelPanel(run, busy) {
  const box = h("section", { class: "captions-panel model-panel", "aria-label": "Video model" });
  const models = (S.config && S.config.video.models) || [];
  const draw = () => {
    const now = run.video_model;
    const set = async (v) => {
      if (v === now) return;
      try {
        const r = await api("PUT", `/api/runs/${encodeURIComponent(run.run_id)}/video-model`, { model: v });
        run.video_model = r.video_model; S.videoModel = r.video_model; S.modelChanged = run.run_id;
      } catch (e) { toast(e.message, "bad"); }
      draw();
    };
    const clips = run.shots.filter((s) => s.clip).map((s) => s.n);
    const changed = S.modelChanged === run.run_id && clips.length;
    const m = models.find((x) => x.id === now);
    box.replaceChildren(...[
      h("div", { class: "panel-title" }, "Video model"),
      chips(models.map((x) => [x.id, x.title]), now, set, "Video model for this video"),
      changed ? h("div", { class: "notice" },
        `The ${clips.length} clips made so far stay as they are. New and redone clips are made with ${modelTitle(now)}. Try a few shots first: select them in Shots and press Reroll, or `,
        h("button", { class: "btn small", disabled: busy, onclick: () => { S.modelChanged = null; runStep(run, "video", clips); } }, `Redo all ${clips.length} clips`))
        : h("div", { class: "field-note" }, m ? `${m.title}: ${m.note}.` : "Clips are made with the model in your config."),
    ].filter(Boolean));
  };
  draw();
  return box;
}

// Clip sound for this video: the clips speak their own lines (clip_sound.py on the server).
function soundPanel(run, busy) {
  const box = h("section", { class: "captions-panel sound-panel", "aria-label": "Sound" });
  const draw = () => {
    const on = !!run.clip_sound;
    const set = async (v) => {
      if (v === on) return;
      try {
        const r = await api("PUT", `/api/runs/${encodeURIComponent(run.run_id)}/clip-sound`, { on: v });
        run.clip_sound = r.clip_sound;
        S.soundChanged = run.run_id;
      } catch (e) { toast(e.message, "bad"); }
      draw();
    };
    const clips = run.shots.filter((s) => s.clip).map((s) => s.n);
    const spoken = run.shots.filter((s) => (s.shot.vo_line || "").trim() && s.kind === "shot");
    const own = spoken.filter((s) => s.own_voice).length;
    const talking = spoken.filter((s) => s.clip).map((s) => s.n);      // the clips a line is said in
    const tripped = spoken.filter((s) => s.stumble).map((s) => s.n);
    const changed = S.soundChanged === run.run_id && clips.length;
    box.replaceChildren(...[
      h("div", { class: "panel-title" }, "Sound"),
      chips([[false, "Voices added after"], [true, "Clips speak for themselves"]], on, set, "Sound for this video"),
      on && spoken.length && run.steps.voice && run.steps.voice.done ? h("div", { class: "field-note" },
        `${own} of ${spoken.length} spoken shots use their clip's own voice.${own < spoken.length ? " The rest use the ElevenLabs voice: their clip is silent or said the line wrong. Reroll one to try again." : ""}`) : null,
      on && tripped.length ? h("div", { class: "notice" },
        `${tripped.length === 1 ? "Shot" : "Shots"} ${tripped.join(", ")} did not say ${tripped.length === 1 ? "its" : "their"} line cleanly (a word twice, or extra words). `,
        h("button", { class: "btn small", disabled: busy, onclick: () => runStep(run, "video", tripped) },
          tripped.length === 1 ? "Redo its clip" : `Redo those ${tripped.length} clips`)) : null,
      changed ? h("div", { class: "notice" }, on
        ? `The clips made so far have the sound they were made with. To hear people speak, redo the ${talking.length} clips someone talks in (their lines are read from the new clips by themselves), then assemble. Redoing all ${clips.length} also gives the shots where nobody talks their footsteps and doors. `
        : "Lines taken from clips stay until the voices are redone. Redo the voices, then assemble. ",
        on && talking.length && talking.length < clips.length
          ? h("button", { class: "btn small", disabled: busy, onclick: () => { S.soundChanged = null; runStep(run, "video", talking); } }, `Redo the ${talking.length} talking clips`) : null,
        on ? h("button", { class: "btn small", disabled: busy, onclick: () => { S.soundChanged = null; runStep(run, "video", clips); } }, `Redo all ${clips.length} clips`)
           : h("button", { class: "btn small", disabled: busy, onclick: () => { S.soundChanged = null; runStep(run, "voice", spoken.map((s) => s.n)); } }, "Redo the voices")) : null,
      !changed ? h("div", { class: "field-note" }, on
        ? "The video model makes each clip with its own sound: lines are said with matching lips, and silent shots keep their footsteps and doors. The voices are the model's own."
        : "Clips are silent and the ElevenLabs voices are laid over them. Switch to hear the clips speak for themselves, with lips that match.") : null,
    ].filter(Boolean));
  };
  draw();
  return box;
}

// --------------------------------------------------------------- sidebar
function runState(r) {
  if (r.job && ACTIVE.has(r.job.status)) return r.job.status;
  if (r.job && r.job.status === "failed") return "failed";
  const last = r.engine === "claude_code" ? "render" : "assemble";
  const first = r.engine === "claude_code" ? "story" : "script";
  if (r.steps[last].status === "done") return "done";
  if (r.steps[first].status === "done" && Object.entries(r.steps).every(([k, v]) => k === first || v.status !== "done" && v.status !== "partial")) return "script";
  if (Object.values(r.steps).some((v) => v.status === "done" || v.status === "partial")) return "partial";
  return "pending";
}
const STATE_LABEL = { running: "running", queued: "queued", failed: "last job failed", done: "video ready",
  script: "script only", partial: "in progress", pending: "not started" };

function renderSidebar() {
  const nav = $("#runs");
  $("#run-count").textContent = S.runs.length ? S.runs.length : "";
  const pick = $("#runs-select");
  pick.replaceChildren(h("option", { value: "", selected: !S.runId }, S.runs.length ? "Open a run…" : "No runs yet"),
    ...S.runs.map((r) => h("option", { value: r.run_id, selected: r.run_id === S.runId }, `${r.premise.slice(0, 60)} · ${STATE_LABEL[runState(r)]}`)));
  const cl = $("#chars-link"); if (cl) cl.classList.toggle("active", location.hash.startsWith("#/characters"));
  if (!S.runs.length) { nav.replaceChildren(h("div", { class: "empty-side" }, "No runs yet. Make your first video.")); return; }
  nav.replaceChildren(...S.runs.map((r) => {
    const st = runState(r);
    const working = st === "running" || st === "queued";
    return h("div", { class: "run-row" },
      h("a", { class: `run-item${r.run_id === S.runId ? " active" : ""}`, href: `#/run/${encodeURIComponent(r.run_id)}`,
        title: `${r.premise}\n${STATE_LABEL[st]}` },
        h("div", { class: "premise" }, h("span", { class: `dot ${st}`, "aria-label": STATE_LABEL[st] }), h("span", {}, r.premise || r.run_id)),
        h("div", { class: "meta" }, h("span", {}, formatName(r.format)), r.engine === "claude_code" ? h("span", { class: "eng" }, "Claude Code") : null,
          h("span", {}, "·"), h("span", {}, st === "done" ? when(r.created_at) : STATE_LABEL[st])),
        progressSlot(r.run_id, "mini")),
      h("button", { class: "icon-btn run-del", disabled: working, "aria-label": `Delete the video: ${(r.premise || r.run_id).slice(0, 60)}`,
        title: working ? "A job is working on this video" : "Delete this video", onclick: () => deleteRun(r) }, icon("trash", 15)));
  }));
}

// ---------------------------------------------------------- studio views
function formatTitle(f) { return f.title || f.name.replace(/_/g, " "); }
// A format's display name from its id ("pixar_mirror" -> "Pixar Mirror").
function formatName(id) {
  const f = S.formats.find((x) => x.name === id);
  return f && !f.error ? formatTitle(f) : String(id || "").replace(/_/g, " ");
}

// A format with no cover yet gets a quiet stand-in: a dark tint keyed to its name, its initial.
function coverArt(f, big) {
  const hue = [...f.name].reduce((a, c) => (a * 31 + c.charCodeAt(0)) % 360, 7);
  return h("div", { class: `cover-art${big ? " big" : ""}`,
    style: `background: radial-gradient(110% 70% at 50% 30%, hsl(${hue} 38% 24%), hsl(${hue} 30% 11%) 72%, #0a0c13)` },
    h("span", { class: "cover-initial" }, formatTitle(f).slice(0, 1)));
}

function coverImg(f) {
  if (!f.cover) return coverArt(f);
  return h("img", { src: f.cover, alt: "", loading: "lazy" });
}

// The gallery is grouped by what kind of video a format makes.
const FAMILIES = [
  ["pixar", "Pixar stories", "3D animated character stories. One cast, five story shapes."],
  ["people", "People talking", "Someone to camera, an interview, a podcast clip."],
  ["looks", "Animated looks", "A short narrated story ad in one visual style."],
  ["other", "Letters and songs", "The words are the picture."],
];
function formatFamily(f) {
  const L = f.limits || {};
  if (f.name.startsWith("pixar_")) return "pixar";
  if (L.talking) return "people";
  if (L.song || L.letter) return "other";
  return "looks";
}
function formatCard(f) {
  const est = estimateNew(f.name, "");
  const len = (f.duration_target || "").replace(/^about\s+/i, "");
  return h("a", { class: `fcard${f.default ? " default" : ""}${f.cover ? "" : " nocover"}`, href: `#/new/${encodeURIComponent(f.name)}`,
    title: f.description },
    h("div", { class: "fcard-img" }, coverImg(f), f.default ? h("span", { class: "fcard-tag" }, "Default") : null),
    h("div", { class: "fcard-body" },
      h("div", { class: "fcard-title" }, formatTitle(f)),
      h("div", { class: "fcard-desc" }, f.description)),
    h("div", { class: "fcard-cost" }, h("span", {}, len), h("span", { class: "fcard-price", title: "A rough cost for one video" }, `about ${usd(est.total)}`)));
}
function studioSections() {
  const q = S.studioQuery.trim().toLowerCase();
  const formats = S.formats.filter((f) => !f.error
    && (!q || `${formatTitle(f)} ${f.description} ${f.name}`.toLowerCase().includes(q)));
  if (!formats.length) {
    return [h("div", { class: "empty" }, `No format matches \u201c${S.studioQuery.trim()}\u201d. Try a look ("comic") or a kind of story ("interview").`)];
  }
  return FAMILIES.map(([key, title, sub]) => {
    const list = formats.filter((f) => formatFamily(f) === key)
      .sort((x, y) => (y.default ? 1 : 0) - (x.default ? 1 : 0) || formatTitle(x).localeCompare(formatTitle(y)));
    if (!list.length) return null;
    return h("section", { class: "fsec", "aria-label": title },
      h("div", { class: "fsec-head" }, h("h2", {}, title), h("span", { class: "fsec-sub" }, sub)),
      h("div", { class: "fgrid" }, list.map(formatCard)));
  });
}
function renderStudio() {
  const broken = S.formats.filter((f) => f.error);
  const total = S.formats.length - broken.length;
  const sections = h("div", { id: "fsections" }, studioSections());
  const search = h("label", { class: "search" }, icon("search"),
    h("input", { type: "search", placeholder: `Search ${total} formats`, value: S.studioQuery, "aria-label": "Search formats",
      oninput: (e) => { S.studioQuery = e.target.value; sections.replaceChildren(...studioSections().filter(Boolean)); } }));
  $("#main").replaceChildren(h("div", { class: "view studio" },
    doctorNotice(),
    h("div", { class: "studio-head" },
      h("div", {}, h("h1", {}, "What are we making?"),
        h("p", { class: "lede" }, "Pick a format: a look and a story shape. You write a sentence or two, VidGen makes the video.")),
      search),
    sections,
    broken.length ? h("div", { class: "notice bad", style: "margin-top:18px" },
      h("b", {}, "Formats that did not load"), h("ul", {}, broken.map((f) => h("li", {}, h("b", {}, f.name), ": ", f.error)))) : null));
  if (!S.doctor) loadDoctor();
}

function chips(options, value, onChange, label) {
  const wrap = h("div", { class: "chips", role: "radiogroup", "aria-label": label });
  const draw = (v) => wrap.replaceChildren(...options.map(([val, text, sub]) =>
    h("button", { type: "button", class: `chip${val === v ? " on" : ""}`, role: "radio", "aria-checked": String(val === v),
      onclick: () => { draw(val); onChange(val); } }, text, sub ? h("span", { class: "chip-sub" }, sub) : null)));
  draw(value);
  return wrap;
}

function renderCreate(formatName) {
  const f = S.formats.find((x) => x.name === formatName && !x.error);
  if (!f) { $("#main").replaceChildren(h("div", { class: "empty" }, `No format called "${formatName}". `, h("a", { href: "#/new", class: "muted" }, "Back to Studio"))); return; }
  const codeOnly = (f.engines || []).length === 1 && f.engines[0] === "claude_code";
  const lengths = f.lengths || [];
  const ownLength = (lengths.find((l) => l.default) || lengths[0] || {}).id || null;
  const st = { provider: "", dry: false, engine: codeOnly ? "claude_code" : "ai", cast: [], captions: S.config.caption_style || "format", screens: [], ready: null, length: ownLength };
  const hasCode = (f.engines || []).includes("claude_code");
  const blender = f.code_kind === "blender";
  const hyper = f.code_kind === "hyperframes";
  const d = S.config.providers.default;
  const premise = h("textarea", { class: "premise-box", id: "f-premise", rows: "6", maxlength: String(PREMISE_MAX),
    placeholder: f.limits && f.limits.narrator ? "A baker's oven dies the day her cake goes viral…"
      : "A laid-off line cook buys a beat-up food truck and nobody shows up on day one…" });
  const count = h("span", { class: "count-note" });
  const costLine = h("div", { class: "cost-big" }); const costSub = h("div", { class: "cost-sub" });
  const keyWarn = h("div", { class: "field-note warn" });
  const go = h("button", { class: "btn primary go", type: "submit" }, "Generate video");
  const codeWarn = h("div", { class: "field-note warn" });
  let ownPremise = "";
  const update = () => {
    const readyOn = st.engine === "ai" ? (f.ready_scripts || []).find((e) => e.id === st.ready) : null;
    if (readyOn && !premise.readOnly) ownPremise = premise.value;
    if (readyOn) { premise.value = readyOn.premise; premise.readOnly = true; } else if (premise.readOnly) { premise.value = ownPremise; premise.readOnly = false; }
    premise.classList.toggle("locked", !!readyOn);
    if (readySec) readySec.classList.toggle("hidden", st.engine === "claude_code");
    const words = premise.value.trim() ? premise.value.trim().split(/\s+/).length : 0;
    const left = PREMISE_MAX - premise.value.length;
    count.textContent = !words ? "One or two sentences is plenty"
      : left <= 0 ? `${words} words. That is the limit, nothing more will fit`
      : left < 200 ? `${words} words, room for ${left} more characters` : `${words} words`;
    const kinds = new Set([providerFor("images", st.provider), providerFor("video", st.provider)]);
    const missing = [...kinds].filter((p) => !S.config.keys_present[p === "fal" ? "FAL_KEY" : "SUME_API_KEY"]);
    keyWarn.textContent = missing.length ? `No API key set for ${missing.join(", ")}.` : "";
    provSec.classList.toggle("hidden", st.engine === "claude_code");
    sndSec.classList.toggle("hidden", st.engine === "claude_code");
    revSec.classList.toggle("hidden", st.engine === "claude_code");
    qualSec.classList.toggle("hidden", st.engine === "claude_code");
    if (modelSec) modelSec.classList.toggle("hidden", st.engine === "claude_code");
    if (scrSec) scrSec.classList.toggle("hidden", st.engine === "claude_code" || !!readyOn);
    if (lenSec) {
      lenSec.classList.toggle("hidden", !!readyOn);
      const l = lengths.find((x) => x.id === st.length);
      lenNote.textContent = !l ? "" : l.default
        ? `The length ${formatTitle(f)} is written for: ${l.limits.story_shots ? `${l.limits.story_shots[0]}-${l.limits.story_shots[1]} shots` : l.seconds}.`
        : `${l.limits.story_shots ? `${l.limits.story_shots[0]}-${l.limits.story_shots[1]} shots` : l.seconds}${l.limits.vo_words && l.limits.vo_words[1] > 0 ? `, up to ${l.limits.vo_words[1]} spoken words` : ""}. The story keeps every beat and gets more room in the middle; the cost grows with it.`;
    }
    codeWarn.textContent = st.engine === "claude_code" ? codeEngineProblem(f.code_kind) : "";
    if (st.engine === "claude_code") {
      const est = estimateCode(f.name, st.length);
      costLine.textContent = st.dry ? "free" : `about ${usd(est.total)}`;
      costSub.textContent = st.dry ? "Claude Code writes the story on your Claude plan. Nothing else runs."
        : "Claude Code writes and codes it on your Claude plan · voice by ElevenLabs · renders on this computer";
      go.textContent = st.dry ? "Write the story" : "Make video";
      return;
    }
    if (readyOn) count.textContent = "Ready-made script";
    if (st.dry && readyOn) {
      costLine.textContent = "free"; costSub.textContent = "Makes the run with the ready-made script so you can read and edit it. Nothing is generated.";
      go.textContent = "Open the script";
    } else if (st.dry) {
      costLine.textContent = "a few cents"; costSub.textContent = "Script only. Nothing goes to the image, video or voice providers.";
      go.textContent = "Write the script";
    } else {
      const est = readyOn ? estimateReady(f.name, st.provider, readyOn) : estimateNew(f.name, st.provider, st.length);
      costLine.textContent = readyOn ? `about ${usd(est.total)}` : `up to ${usd(est.total)}`;
      costSub.textContent = est.rows.slice(1).map(([k]) => k).join(" · ");
      go.textContent = "Generate video";
    }
  };
  premise.addEventListener("input", update);

  const L = f.limits || {};
  const details = h("details", { class: "card-sec" },
    h("summary", {}, h("span", { class: "sec-label" }, "Format details"), h("span", { class: "muted" }, "Show")),
    h("dl", { class: "facts" },
      f.duration_target ? [h("dt", {}, "Length"), h("dd", {}, f.duration_target)] : null,
      L.story_shots ? [h("dt", {}, "Shots"), h("dd", {}, `${L.story_shots[0]}-${L.story_shots[1]}${L.montage ? ` + ${L.montage[0]}-${L.montage[1]} montage` : ""}${L.flashes ? ` + ${L.flashes[0]}-${L.flashes[1]} flashes` : ""}`)] : null,
      L.vo_words ? [h("dt", {}, "Spoken words"), h("dd", {}, `${L.vo_words[0]}-${L.vo_words[1]}${L.narrator ? ", narrated" : ", dialogue only"}`)] : null,
      codeOnly ? [h("dt", {}, "Scenes"), h("dd", {}, blender ? "one Blender scene per line, every frame rendered" : hyper ? "one animated HTML scene per beat, cut to the music" : "one coded scene per line")]
      : h("dt", {}, "Clips"), codeOnly ? null : h("dd", {}, L.animate_all ? `${L.flashes && !L.flashes_move ? "every shot but the flashes" : "every shot"} is a clip × ${f.clip_seconds || 4}s` : `up to ${L.max_animated_shots ?? "?"} × ${f.clip_seconds || 4}s`),
      f.locked_cast.length ? [h("dt", {}, "Cast"), h("dd", {}, f.locked_cast.join(", "))] : null,
      L.cta_caption ? [h("dt", {}, "Ends on"), h("dd", {}, L.cta_caption)]
        : L.closing_shot === false ? [h("dt", {}, "Ends on"), h("dd", {}, "its last story shot, with no call to action")] : null),
    f.beats.length ? h("ol", { class: "beat-list" }, f.beats.map((b) => h("li", {}, b))) : null,
    (f.references || []).length ? h("div", { class: "refs" },
      h("div", { class: "refs-title" }, "Modelled on"),
      f.references.map((r) => h("a", { class: "ref", href: r.url, target: "_blank", rel: "noopener noreferrer" },
        icon("external", 14), h("span", {}, r.note || r.url)))) : null);
  if ((f.references || []).length) details.open = true;

  const outputBox = h("div");
  const drawOutput = () => outputBox.replaceChildren(chips(
    [[false, "Full video"], [true, st.engine === "claude_code" ? "Story only" : "Script only", st.engine === "claude_code" || st.ready ? "free" : "a few cents"]],
    st.dry, (v) => { st.dry = v; update(); }, "Output"));
  drawOutput();
  const provSec = h("section", { class: "card-sec" }, h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Provider")),
    chips([["", "Default", `${d.images} / ${d.video}`], ["fal", "fal"], ["sume", "Sume"]], st.provider, (v) => { st.provider = v; update(); }, "Provider"),
    keyWarn);
  const capSec = h("section", { class: "card-sec" },
    h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Captions")),
    captionPicker(f.name, st.captions, (v) => { st.captions = v; }),
    h("div", { class: "field-note" }, "You can change this after the video is made, for free."));
  // Clip quality, remembered in this browser like the Sound choice below.
  if (st.quality === undefined) {
    let lastQ = null;
    try { lastQ = localStorage.getItem("vidgen.clipQuality"); } catch { /* private mode */ }
    st.quality = lastQ === "480p" || lastQ === "720p" ? lastQ : ((S.config && S.config.video.resolution) || "480p");
  }
  S.quality = st.quality;
  // The video model, remembered in this browser like Clip quality.
  const models = (S.config && S.config.video.models) || [];
  if (st.model === undefined) {
    let lastM = null;
    try { lastM = localStorage.getItem("vidgen.videoModel"); } catch { /* private mode */ }
    st.model = models.some((m) => m.id === lastM) ? lastM : ((S.config && S.config.video.model) || null);
  }
  S.videoModel = st.model;
  const modelNote = h("div", { class: "field-note" });
  const drawModelNote = () => {
    const m = models.find((x) => x.id === st.model);
    modelNote.textContent = m ? `${m.title}: ${m.note}. A video can be switched later; clips already made stay as they are.` : "";
  };
  drawModelNote();
  const modelSec = models.length ? h("section", { class: "card-sec" }, h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Video model")),
    chips(models.map((m) => [m.id, m.title]), st.model,
      (v) => { st.model = v; S.videoModel = v; try { localStorage.setItem("vidgen.videoModel", v); } catch { /* private mode */ } drawModelNote(); update(); }, "Video model"),
    modelNote) : null;
  const qualSec = h("section", { class: "card-sec" }, h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Clip quality")),
    chips(QUALITY, st.quality, (v) => { st.quality = v; S.quality = v; try { localStorage.setItem("vidgen.clipQuality", v); } catch { /* private mode */ } update(); }, "Clip quality"),
    h("div", { class: "field-note" }, "How sharp each clip is made. The finished video is 1080 by 1920 either way; 480p clips are stretched further to fill it and look softer. Sharp costs a little over twice as much per clip. Your choice is remembered, and a video can be switched later."));
  // The form is built again every time you come back to this screen, so the Sound choice is
  // kept in this browser: what you chose last is what the next video starts with.
  if (st.clipSound === undefined) {
    let last = null;
    try { last = localStorage.getItem("vidgen.clipSound"); } catch { /* private mode */ }
    st.clipSound = last === "1" ? true : last === "0" ? false : !!(S.config && S.config.clip_sound);
  }
  const sndSec = h("section", { class: "card-sec" }, h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Sound")),
    chips([[false, "Voices added after", "ElevenLabs voices you pick"], [true, "Clips speak for themselves", "lips match, real scene sound"]],
      st.clipSound, (v) => { st.clipSound = v; try { localStorage.setItem("vidgen.clipSound", v ? "1" : "0"); } catch { /* private mode */ } }, "Sound"),
    h("div", { class: "field-note" }, "With clips speaking for themselves the video model makes each clip with its own sound: people say their lines with matching lips, doors slam, feet walk. The voices are then the model's own. Your choice is remembered for the next video, and you can switch it per video later."));
  // Self-review (review.py): Claude checks every picture, clip and the cut as they are made.
  if (st.review === undefined) {
    let last = null;
    try { last = localStorage.getItem("vidgen.review"); } catch { /* private mode */ }
    const rv = (S.config && S.config.review) || {};
    st.review = ["off", "check", "fix"].includes(last) ? last : rv.enabled ? (rv.auto_fix ? "fix" : "check") : "off";
  }
  const revSec = h("section", { class: "card-sec" }, h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Self-review")),
    chips([["off", "Off"], ["check", "Check every shot", "flags what looks wrong"], ["fix", "Check and redo", "makes flagged shots again"]],
      st.review, (v) => { st.review = v; try { localStorage.setItem("vidgen.review", v); } catch { /* private mode */ } }, "Self-review"),
    h("div", { class: "field-note" }, "Claude looks at each picture before its clip is made, at each clip as it lands and at the finished cut, and flags what a viewer would notice: missing or extra people, a face that is not the character, people on the wrong side, fading, melting, a car that rolls away. About 2 cents a check (your Anthropic key). Check and redo also makes a flagged shot again with the fix (a picture at most twice, a clip once), at the price of the picture or clip. If it flags more than a third of the shots it redoes none of them and leaves the choice to you."));
  const scrSec = screensSection(f, st);
  // Short, Standard or Long (video_length.py): the format's own length first, then longer ones.
  const lenNote = h("div", { class: "field-note" });
  const lenSec = lengths.length > 1 ? h("section", { class: "card-sec" },
    h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Length")),
    chips(lengths.map((l) => [l.id, l.title, l.seconds]), st.length, (v) => { st.length = v; update(); }, "Length"),
    lenNote) : null;
  const readySec = readySection(f, st, () => { drawOutput(); update(); });
  S.onDoctor = update;
  const form = h("form", { class: "create-left", onsubmit: async (e) => {
    e.preventDefault();
    const text = premise.value.trim();
    const ready = st.engine === "ai" ? st.ready : null;
    if (!text && !ready) { premise.focus(); toast("Write a premise first.", "bad"); return; }
    if (st.engine === "claude_code" && !st.dry) {
      const est = estimateCode(f.name, st.length);
      const lenPick = lengths.find((l) => l.id === st.length);
      if (lenPick && lengths.length > 1) est.rows = [...est.rows, ["Length", `${lenPick.title} (${lenPick.seconds})`]];
      const ok = await confirmDialog({ title: `Make a ${formatTitle(f)} video with Claude Code?`, rows: est.rows, total: est.total,
        text: "Claude Code writes the story, codes every scene and checks stills; then VidGen adds the voice and renders.",
        ok: "Make video",
        note: "Claude Code runs on your Claude plan and counts toward its usage limits. Rendering happens on this computer and can take several minutes. Choose Story only to read the story first." });
      if (!ok) return;
    } else if (!st.dry) {
      const picked = ready ? (f.ready_scripts || []).find((e) => e.id === ready) : null;
      const est = picked ? estimateReady(f.name, st.provider, picked) : estimateNew(f.name, st.provider, st.length);
      // Said before any money is spent: redoing every clip to change this costs as much as the clips did.
      const lenPick = !picked ? lengths.find((l) => l.id === st.length) : null;
      if (lenPick && lengths.length > 1) est.rows = [...est.rows, ["Length", `${lenPick.title} (${lenPick.seconds})`]];
      est.rows = [...est.rows, ["Sound", st.clipSound ? "clips speak for themselves" : "voices added after (ElevenLabs)"],
        ["Clip quality", st.quality === "720p" ? "sharp (720p)" : "standard (480p)"],
        ...(st.review !== "off" ? [["Self-review", st.review === "fix" ? "check and redo flagged shots (about 2¢ a check, plus any redo)" : "check every shot (about 2¢ a check)"]] : []),
        ...(st.model ? [["Video model", modelTitle(st.model)]] : [])];
      const ok = await confirmDialog({ title: picked ? `Generate "${picked.title}"?` : `Generate a ${formatTitle(f)} video?`, rows: est.rows, total: est.total,
        text: picked ? `${formatTitle(f)}, from the ready-made script. Runs images, video, voice and assemble.` : "Runs script, images, video, voice and assemble.", ok: "Generate",
        note: picked ? "Counted from the script's own shot list. Character sheets you already have are reused and cost nothing; shots you redo afterwards cost extra. Choose Script only to read it first for free."
          : "An upper bound from the format's limits; the real cost depends on the shot list. Choose Script only to check it first for a few cents." });
      if (!ok) return;
    }
    go.disabled = true;
    const r = await submit(api("POST", "/api/runs", { premise: text, format: f.name, provider: st.engine === "ai" ? (st.provider || null) : null,
      dry_run: st.dry, engine: st.engine, cast: st.cast, captions: st.engine === "ai" ? st.captions : null,
      screens: st.engine === "ai" && !ready ? st.screens : [], ready,
      clip_sound: st.engine === "ai" ? !!st.clipSound : null, quality: st.engine === "ai" ? st.quality : null,
      video_model: st.engine === "ai" && st.model ? st.model : null,
      review: st.engine === "ai" ? st.review !== "off" : null, auto_fix: st.engine === "ai" ? st.review === "fix" : null,
      length: !ready && st.length && st.length !== ownLength ? st.length : null }),
      st.dry ? (st.engine === "claude_code" ? "story" : "script") : `${formatTitle(f)} video`);
    go.disabled = false;
    if (r) { await refreshRuns(); location.hash = `#/run/${encodeURIComponent(r.run_id)}`; }
  } },
    readySec,
    h("section", { class: "card-sec" }, h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Premise"), count), premise),
    codeOnly ? h("section", { class: "card-sec" }, h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Engine")),
      h("div", { class: "field-note" }, hyper
        ? "Claude Code writes every beat as an animated HTML scene, timed to the voice and cut to the music, and HyperFrames records it on this computer. No image or video model, so no per-video charge besides the voice."
        : blender
        ? "Claude Code builds every scene in Blender, in four passes (shape, edges, materials, light), checking a preview after each. Blender renders every frame on this computer's graphics card. No image or video model, so no per-video charge besides the voice."
        : "Claude Code codes every scene and renders it here, with no image or video model."),
      codeWarn)
    : hasCode ? h("section", { class: "card-sec" }, h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Engine")),
      chips([["ai", "Image models", "fal / Sume"], ["claude_code", "Claude Code", "your Claude plan"]], st.engine,
        (v) => { st.engine = v; drawOutput(); update(); }, "Engine"),
      h("div", { class: "field-note" }, "Claude Code codes every scene in this style and renders it here, with no image or video model."),
      codeWarn) : null,
    lenSec,
    h("section", { class: "card-sec" }, h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Output")), outputBox),
    scrSec,
    provSec,
    sndSec,
    modelSec,
    qualSec,
    revSec,
    capSec,
    castSection(f, st, update),
    h("section", { class: "card-sec cost-card" }, h("div", {}, costLine, costSub), go));
  premise.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) form.requestSubmit(); });

  // The example: the format's example video, else its cover, else the stand-in art.
  const frame = h("div", { class: "example-frame" });
  let video = null;
  if (f.example_video) {
    video = h("video", { src: f.example_video, muted: true, loop: true, playsinline: true, autoplay: true, preload: "auto" });
    video.muted = true;
    frame.append(video);
  } else if (f.cover) {
    frame.append(h("img", { src: f.cover, alt: `${formatTitle(f)} example` }));
  } else {
    frame.append(coverArt(f, true));
  }
  if (f.example_video || f.cover) frame.append(h("span", { class: "example-tag" }, "Example"));
  const soundBtn = video ? h("button", { class: "btn small", type: "button", onclick: () => {
    video.muted = !video.muted; if (!video.muted) { video.currentTime = 0; video.play(); }
    soundBtn.textContent = video.muted ? "Play with sound" : "Mute";
  } }, "Play with sound") : null;
  // Beside the form: what this format makes. An example when there is one, and always how the
  // story goes and which videos it is modelled on.
  const hasExample = !!(f.example_video || f.cover);
  details.open = true;
  details.querySelector("summary").replaceChildren(h("span", { class: "sec-label" }, "How this video goes"));
  const right = h("div", { class: "create-side" },
    hasExample ? h("section", { class: "create-right" },
      h("div", { class: "sec-label" }, "An example"),
      h("div", { class: "example-wrap" }, frame,
        soundBtn ? h("div", { class: "example-actions" }, soundBtn) : null,
        h("p", { class: "example-note" }, `A finished ${formatTitle(f)}. Yours follows the same shape.`))) : null,
    details,
    hasExample ? null : h("p", { class: "example-note left" },
      "No example video for this format yet. After you make one, \u201cUse as example\u201d on the finished video puts it here."));

  $("#main").replaceChildren(h("div", { class: "view create" },
    h("a", { class: "back-link", href: "#/new" }, icon("chevron-left", 14), "All formats"),
    h("h1", {}, formatTitle(f)),
    h("p", { class: "lede" }, f.description),
    doctorNotice(),
    h("div", { class: "create-grid" }, form, right)));
  update();
  premise.focus();
  if (!S.doctor) loadDoctor();
}

async function setFormatMedia(run, kind, shotN) {
  const f = S.formats.find((x) => x.name === run.format);
  const title = f ? formatTitle(f) : run.format;
  const ok = await confirmDialog({ title: kind === "cover" ? `Use shot ${shotN} as the ${title} cover?` : `Use this video as the ${title} example?`,
    ok: kind === "cover" ? "Use as cover" : "Use as example",
    text: kind === "cover" ? "It shows on this format's card in the Studio. It replaces the current cover, if any."
      : "It plays on this format's create screen. It replaces the current example, if any." });
  if (!ok) return;
  try {
    await api("POST", `/api/formats/${encodeURIComponent(run.format)}/${kind}`,
      kind === "cover" ? { run_id: run.run_id, shot: shotN } : { run_id: run.run_id });
    S.formats = await api("GET", "/api/formats");
    toast(kind === "cover" ? `Cover set for ${title}` : `Example set for ${title}`, "ok");
  } catch (e) { toast(e.message, "bad"); }
}

function doctorNotice() {
  const box = h("div", { id: "doctor-box" });
  fillDoctor(box);
  return box;
}
function fillDoctor(box) {
  if (!box) return;
  if (!S.doctor) { box.replaceChildren(h("div", { class: "notice info" }, h("span", { class: "spin" }), "  Checking setup…")); return; }
  if (S.doctor.error) { box.replaceChildren(h("div", { class: "notice" }, `Could not run the setup check: ${S.doctor.error}`)); return; }
  const fails = S.doctor.checks.filter((c) => c.status === "FAIL");
  if (!fails.length) { box.replaceChildren(); return; }
  box.replaceChildren(h("details", { class: "setup" },
    h("summary", {}, icon("alert"),
      // A failure that only concerns the Claude Code engine does not stop a normal video.
      h("span", { class: "setup-title" }, fails.every((c) => CODE_CHECKS.includes(c.item))
        ? "Setup: the Claude Code engine is not ready. Normal videos are not affected"
        : `Setup: ${plural(fails.length, "thing")} to fix before a video can be made`),
      h("span", { class: "setup-items" }, fails.map((c) => c.item).join(" · ")),
      h("span", { class: "setup-more" }, "Details")),
    h("ul", {}, fails.map((c) => h("li", {}, h("b", {}, c.item), ": ", c.detail))),
    h("p", { class: "field-note" }, "To check again from a terminal: python main.py doctor")));
}
async function loadDoctor() {
  try { S.doctor = await api("GET", "/api/doctor"); } catch (e) { S.doctor = { error: e.message }; }
  fillDoctor($("#doctor-box"));
  if (S.onDoctor) S.onDoctor();
}

// Why the Claude Code engine cannot run on this computer, from the setup check ("" if it can).
const CODE_CHECKS = ["node", "npm", "claude (Claude Code)", "Claude Code login"];
function codeEngineProblem(kind) {
  if (!S.doctor || !S.doctor.checks) return "";
  // A Blender format needs Blender instead of node; a missing graphics card is a note, not a problem.
  // A HyperFrames format needs Node 22; the CLI itself installs on the first video.
  const items = kind === "blender" ? [...CODE_CHECKS.filter((x) => x !== "node" && x !== "npm"), "blender"]
    : kind === "hyperframes" ? [...CODE_CHECKS, "node for HyperFrames"] : CODE_CHECKS;
  const bad = S.doctor.checks.filter((c) => items.includes(c.item) && c.status !== "PASS");
  return bad.length ? `Not ready on this computer: ${bad.map((c) => `${c.item}: ${c.detail}`).join(" · ")}` : "";
}

function estimateCode(formatName, length) {
  const f = S.formats.find((x) => x.name === formatName);
  const L = lengthLimits(f, length);
  const chars = L && L.vo_words ? L.vo_words[1] * 6 : 400;
  const rows = [["Story + scenes (Claude Code)", "your Claude plan"],
    [`up to ~${chars} characters of voice`, voiceCost(chars)], ["Rendering", "on this computer"]];
  return { rows, total: voiceCost(chars) };
}

// ------------------------------------------------------------- cast picker
function charFace(src, name, size = "") {
  return src ? h("img", { class: `face-img ${size}`, src, alt: "" })
    : h("span", { class: `face-img ${size} none` }, (name || "?").slice(0, 1).toUpperCase());
}

function castSection(f, st, onChange) {
  const box = h("section", { class: "card-sec cast-sec" });
  const swaps = {};        // format character id -> library id
  const adds = [];         // [{character, role}]
  const sync = () => {
    st.cast = [...Object.entries(swaps).filter(([, v]) => v).map(([rep, c]) => ({ character: c, replaces: rep, role: "" })),
      ...adds.filter((a) => a.character).map((a) => ({ character: a.character, replaces: null, role: a.role }))];
    onChange();
  };
  const used = () => new Set([...Object.values(swaps), ...adds.map((a) => a.character)].filter(Boolean));
  const libOptions = (current) => S.chars.map((c) => h("option", { value: c.id, selected: c.id === current,
    disabled: c.id !== current && used().has(c.id) }, c.name));
  const draw = () => {
    const chars = f.characters || [];
    const rows = chars.map((c) => {
      const lib = swaps[c.id] && S.chars.find((x) => x.id === swaps[c.id]);
      return h("div", { class: `cast-row${lib ? " swapped" : ""}`, title: lib ? lib.description || "" : c.description || "" },
        charFace(lib ? lib.image : c.image, lib ? lib.name : c.id),
        h("div", { class: "cast-who" }, h("b", {}, lib ? lib.name : c.id), h("span", {}, lib ? `as ${c.role || c.id}` : c.role),
          !lib && c.redraw ? h("span", { class: "cast-new" }, "New look. Drawn on your next video.") : null),
        S.chars.length ? h("select", { "aria-label": `Who plays ${c.id}`, onchange: (e) => { swaps[c.id] = e.target.value; sync(); draw(); } },
          h("option", { value: "", selected: !swaps[c.id] }, `${c.id} (format)`), libOptions(swaps[c.id])) : null);
    });
    const added = adds.map((a, i) => {
      const lib = S.chars.find((x) => x.id === a.character);
      return h("div", { class: "cast-row added" },
        charFace(lib && lib.image, lib && lib.name),
        h("div", { class: "cast-who" },
          h("select", { "aria-label": "Character to add", onchange: (e) => { a.character = e.target.value; sync(); draw(); } }, libOptions(a.character)),
          h("input", { type: "text", value: a.role, placeholder: lib && lib.role ? lib.role : "role in the story (optional)", "aria-label": "Role",
            oninput: (e) => { a.role = e.target.value; sync(); } })),
        h("button", { type: "button", class: "icon-btn", title: "Remove", "aria-label": "Remove", onclick: () => { adds.splice(i, 1); sync(); draw(); } }, "✕"));
    });
    const free = S.chars.filter((c) => !used().has(c.id));
    box.replaceChildren(...[
      h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Cast"),
        h("a", { class: "muted small-link", href: "#/characters" }, S.chars.length ? "Your characters ›" : "")),
      rows.length ? h("div", { class: "cast-list" }, rows) : h("div", { class: "field-note" }, "This format invents its cast for each story."),
      added.length ? h("div", { class: "cast-list" }, added) : null,
      S.chars.length
        ? (free.length ? h("button", { type: "button", class: "btn small", onclick: () => { adds.push({ character: free[0].id, role: "" }); sync(); draw(); } },
            "+ Add one of your characters") : null)
        : h("div", { class: "field-note" }, "Put yourself or your own characters in the story: ",
            h("a", { href: "#/characters/new", class: "link" }, "make a character"), "."),
    ].filter(Boolean));
  };
  draw();
  return box;
}

// -------------------------------------------------------------- run view
const STEP_NAME = { script: "Script", images: "Images", video: "Clips", voice: "Voices", assemble: "Final cut" };
const STEP_GO = { script: "Write the script", images: "Make the images", video: "Make the clips", voice: "Record the voices",
  assemble: "Assemble the video" };
// What a step's button says for this video. With clips speaking for themselves no voice is
// recorded: the lines are read out of the clips.
const stepGo = (run, step) => (step === "voice" && run.clip_sound && !run.song ? "Read the lines from the clips" : STEP_GO[step]);
function renderRun() {
  if (S.run.engine === "claude_code") { renderCodeRun(); return; }
  const run = S.run;
  S.quality = run.clip_quality || null;       // cost estimates on this page are for this video's clip quality
  S.videoModel = run.video_model || null;     // ... and its video model
  const busy = runBusy(run.run_id);
  const active = S.jobs.find((j) => j.run_id === run.run_id && ACTIVE.has(j.status));
  const d = S.config.providers.default;
  const provSel = h("select", { "aria-label": "Provider for actions", disabled: busy, onchange: (e) => { S.provider = e.target.value; } },
    h("option", { value: "", selected: !S.provider }, `default (${d.images}/${d.video})`),
    h("option", { value: "fal", selected: S.provider === "fal" }, "fal"),
    h("option", { value: "sume", selected: S.provider === "sume" }, "Sume"));
  const lastProv = lastProvider(run.run_id);

  // The next step that still has work to do gets the one bright button on the page.
  const next = STEPS.find((s) => !["done", "n/a"].includes(run.steps[s].status));
  const stepBtns = [];
  STEPS.forEach((step, i) => {
    const st = run.steps[step];
    if (i) stepBtns.push(h("span", { class: `step-arrow${st.status === "done" ? " done" : ""}` }));
    stepBtns.push(h("button", { class: `step-btn ${st.status === "n/a" ? "na" : st.status}${step === next ? " next" : ""}`,
      disabled: busy || (step !== "script" && !run.script),
      title: st.status === "n/a" ? (step === "voice" ? "Nobody speaks in this video, so there is nothing to do here" : "Nothing to do in this step for this video")
        : `${stepGo(run, step)}${st.status === "done" ? " again" : ""}`, onclick: () => runStep(run, step) },
      h("span", { class: `dot ${st.status}` }),
      h("span", { class: "step-num" }, st.status === "done" ? icon("check", 12) : st.status === "n/a" ? "–" : String(i + 1)),
      h("span", { class: "step-name" }, STEP_NAME[step]),
      st.total > 1 ? h("span", { class: "count" }, `${st.done}/${st.total}`) : null));
  });
  const finalSrc = run.final_video ? bust(run.final_video, run.run_id) : null;
  // More than one step left (a clip failed and stopped the job, or only the script was written):
  // one button does the rest. The numbered step buttons still run a single step.
  const left = STEPS.filter((s) => s !== "script" && !["done", "n/a"].includes(run.steps[s].status));
  const cta = next && next !== "script" && run.script && left.length > 1
    ? h("button", { class: "btn primary cta", disabled: busy, title: `Still to do: ${left.map((s) => STEP_NAME[s].toLowerCase()).join(", ")}`,
      onclick: () => finishRun(run) }, h("span", {}, "Finish the video"), icon("arrow-right"))
    : next
    ? h("button", { class: "btn primary cta", disabled: busy || (next !== "script" && !run.script), onclick: () => runStep(run, next) },
      h("span", {}, stepGo(run, next)), icon("arrow-right"))
    : finalSrc ? h("a", { class: "btn primary cta", href: finalSrc, download: `${run.run_id}.mp4` }, icon("download"), h("span", {}, "Download video")) : null;
  const tab = S.runTab[run.run_id] || (run.script && !run.steps.images.done ? "script" : "shots");
  const unsaved = draftChanged().size;
  const tabBtn = (id, label, extra) => h("button", { class: `tab${tab === id ? " on" : ""}`, role: "tab", "aria-selected": tab === id ? "true" : "false",
    onclick: () => { S.runTab[run.run_id] = id; renderMain(); } }, icon(id === "shots" ? "grid" : "text", 15), h("span", {}, label), extra);

  const head = h("header", { class: "run-head" },
    h("div", { class: "run-top" },
      h("h1", { class: "run-title", title: run.premise || "" }, run.premise || run.run_id),
      cta),
    h("div", { class: "run-sub" },
      h("span", { class: "pill" }, formatName(run.format)),
      h("span", { class: "run-prov" }, "Made with ", provSel),
      lastProv ? h("span", { class: "dim" }, `last run with ${lastProv}`) : null,
      h("span", { class: "cost", title: run.cost.rows.map((r) => `${r.item}: ${usd(r.usd)}`).join("\n") }, `est. ${usd(run.cost.total)}`),
      h("span", { class: "dim" }, when(run.created_at)),
      busy ? h("span", { class: "busy-note" }, h("span", { class: `dot ${active.status}` }),
        `${active.action}${active.params.step ? ` ${active.params.step}` : ""} ${active.status}…`) : null),
    progressSlot(run.run_id, "full"),
    scriptUpdateNotice(run, busy),
    continuityNotice(run),
    shapeNotice(run, busy),
    h("div", { class: "steps" }, stepBtns,
      h("span", { style: "flex:1" }),
      h("button", { class: "btn small ghost", disabled: busy || !run.script, onclick: () => recast(run),
        title: "Apply the format's locked character descriptions to this run" }, "Recast"),
      h("button", { class: "btn small ghost danger-text", disabled: busy, onclick: () => deleteRun(run),
        title: busy ? "Wait for the running job to finish" : "Delete this video and everything made for it" }, icon("trash", 14), "Delete")),
    run.script ? h("div", { class: "tabs", role: "tablist", "aria-label": "What to look at" },
      tabBtn("shots", "Shots", h("span", { class: "tab-count" }, String(run.shots.length))),
      tabBtn("script", "Script and editing", unsaved ? h("span", { class: "tab-dot", title: "Unsaved changes" }) : null)) : null);

  const mainCol = tab === "script" && run.script
    ? h("section", { class: "shots-col script-col", "aria-label": "Script" }, scriptPanel(run, busy))
    : shotsColumn(run, busy);
  const body = h("div", { class: "run-body" }, mainCol, sideColumn(run, busy));
  const main = $("#main");
  const scroll = main.scrollTop;
  main.replaceChildren(head, body);
  main.scrollTop = scroll;
}

function lastProvider(runId) {
  const j = S.jobs.find((x) => x.run_id === runId && x.params && x.params.provider);
  if (!j) return null;
  const p = j.params.provider;
  return p.images && p.video && p.images !== p.video ? `${p.images}/${p.video}` : (p.images || p.video);
}

function shotsColumn(run, busy) {
  const col = h("section", { class: "shots-col", "aria-label": "Shots" });
  if (!run.script) {
    col.append(h("div", { class: "empty" }, busy ? "Writing the script…" : "No script yet. Run the script step to write the shot list."));
    return col;
  }
  if (run.characters.length) {
    col.append(h("div", { class: "panel-title" }, "Cast"),
      h("div", { class: "chars" }, run.characters.map((c) => h("div", { class: "char", title: c.description },
        h("div", { class: "face", style: c.sheet ? `background-image:url("${bust(c.sheet, run.run_id)}")` : "" },
          c.sheet ? null : c.id.slice(0, 1).toUpperCase()), c.id))));
  }
  col.append(selectionBar(run, busy), h("div", { class: "grid" }, run.shots.map((s) => shotCard(run, s, busy))));
  return col;
}

function selectionBar(run, busy) {
  const sel = [...S.selected].sort((a, b) => a - b);
  return h("div", { class: "sel-bar", id: "sel-bar" },
    h("div", { class: "panel-title", style: "margin:0" }, `Shots · ${run.shots.length}`),
    h("span", { style: "flex:1" }),
    sel.length ? [
      h("span", { class: "count" }, `${sel.length} selected`),
      h("button", { class: "btn small primary", disabled: busy, title: "New pictures, then new clips, for every selected shot in one go",
        onclick: () => rerollMany(run, sel) }, "Reroll"),
      ["images", "video", "voice"].map((step) => h("button", { class: "btn small", disabled: busy,
        onclick: () => runStep(run, step, sel) }, `Redo ${step}`)),
      h("button", { class: "btn small ghost", onclick: () => { S.selected.clear(); renderMain(); } }, "Clear"),
    ] : h("span", { class: "dim", style: "font-size:12px" }, "Select shots to redo them together"));
}

function shotCard(run, s, busy) {
  const shot = s.shot;
  const drawable = drawsImage(s);
  const spoken = (s.kind === "shot" || s.kind === "letter") && (shot.vo_line || "").trim();
  const selected = S.selected.has(s.n);
  const thumb = h("div", { class: "thumb" });
  if (s.kind === "card") {
    thumb.append(h("div", { class: "card-text" }, shot.card));
  } else if (s.kind === "app_screen") {
    const scr = screenFor(shot.app_screen);
    // Once the hand picture is drawn the card shows the shot as it is in the video: the
    // screenshot on the phone in the hero's hand. Before that, the screenshot on its own.
    if (s.image) thumb.append(h("img", { src: bust(s.image, run.run_id), alt: `App screen: ${scr ? scr.title : "app"}, ${scr && scr.wide ? "on the laptop the hero is watching" : "on the phone in the hero's hand"}`, loading: "lazy" }));
    else if (scr && scr.url) {
      thumb.append(h("img", { class: "app-pic" + (scr.wide ? " wide" : ""), src: scr.url, alt: `App screen: ${scr.title}`, loading: "lazy" }));
      if (scr.clip_url && !shot.app_still) hoverPlay(thumb, scr.clip_url);
    }
    else thumb.append(h("div", { class: "placeholder" }, "App screen", h("br"), (shot.app_screen || "").split("/").pop()));
  } else if (s.kind === "texts") {
    // Text messages on the phone: the screen is drawn by the tool, so the card shows it right away.
    const t = shot.texts || { from: "", messages: [] };
    if (s.image) thumb.append(h("img", { class: /preview_/.test(s.image) ? "" : "texts-pic", src: bust(s.image, run.run_id), alt: `Text messages from ${t.from}: ${t.messages.join(". ")}`, loading: "lazy" }));
    else thumb.append(h("div", { class: "placeholder" }, `Texts from ${t.from}`));
  } else if (s.image) {
    thumb.append(h("img", { src: bust(s.image, run.run_id), alt: `Shot ${s.n}`, loading: "lazy" }));
    if (!spoken && shot.caption) thumb.append(h("div", { class: "cap" }, shot.caption));
  } else if (s.kind === "letter" && !drawable) {
    thumb.append(h("div", { class: "placeholder low" }, "Same background", h("br"), "as the shot before"));
  } else {
    thumb.append(h("div", { class: "placeholder" }, "No image yet"));
  }
  if (shot.letter) thumb.append(h("div", { class: "letter-peek" }, shot.letter));
  // The clip plays silently while the pointer is over the card. The play button plays it once
  // with its sound, as it will be heard in the video; the speaker button plays the line alone.
  let video = null, voice = null, sounding = false;
  let playBtn = null, voiceBtn = null;
  const theVideo = () => {
    if (!video || !video.getAttribute("src")) {            // made on first use; made again after releaseMedia() let it go
      if (video) video.remove();
      video = h("video", { muted: true, loop: true, playsinline: true, preload: "auto", src: bust(s.clip, run.run_id) });
      video.muted = true; thumb.append(video);
    }
    return video;
  };
  const theVoice = () => {
    if (!voice || !voice.getAttribute("src")) { voice = new Audio(bust(s.audio, run.run_id)); LOOSE_AUDIO.add(voice); }
    return voice;
  };
  const setIcon = (btn, name) => { if (btn) btn.replaceChildren(icon(name, 13)); };
  const stopAll = () => {
    sounding = false;
    if (video) { video.pause(); video.muted = true; video.loop = true; video.onended = null; }
    if (voice) { voice.pause(); voice.onended = null; }
    thumb.classList.remove("playing");
    setIcon(playBtn, "play"); setIcon(voiceBtn, "volume");
  };
  if (s.clip) {
    thumb.addEventListener("mouseenter", () => {
      if (sounding) return;
      thumb.classList.add("playing");
      theVideo().play().catch(() => {});
    });
    thumb.addEventListener("mouseleave", () => { if (sounding) return; thumb.classList.remove("playing"); if (video) video.pause(); });
  }
  thumb.append(h("div", { class: "badges" },
    h("span", { class: "badge n" }, `#${s.n}`),
    s.kind !== "shot" ? h("span", { class: "badge kind" }, s.kind === "app_screen" ? "APP" : s.kind.toUpperCase()) : null,
    shot.animate ? h("span", { class: "badge anim", title: s.clip ? "Animated clip (hover to play)" : "Animated: no clip yet" }, s.clip ? "▶ clip" : "▶ —") : null,
    shot.label ? h("span", { class: "badge kind", title: "On-screen label for this shot" }, shot.label) : null,
    shot.stat ? h("span", { class: "badge stat", title: "Progress overlay: the rank and the number drawn over this shot" }, `${shot.stat.rank} · ${Number(shot.stat.value).toLocaleString("en-US")} ${shot.stat.unit}`) : null,
    s.shape ? h("span", { class: "badge stat", title: `This picture came back ${s.shape}, not 9:16. The video crops its sides to fill the screen. Reroll the shot for a new one.` }, "not 9:16") : null,
    shot.same_scene ? h("span", { class: "badge scene", title: "Same scene as the shot before: drawn with that scene's first shot as a reference, so the place and clothes match" }, "↳ scene") : null,
    shot.talk ? h("span", { class: "badge anim", title: s.clip ? "Lip-synced talking clip (hover to play)" : "Talking shot: no clip yet (video step)" }, s.clip ? "talk" : "talk —") : null,
    reviewBadge(s)));
  if (drawable) {
    thumb.append(h("input", { type: "checkbox", class: "sel", checked: selected, "aria-label": `Select shot ${s.n}`,
      onchange: (e) => {
        e.target.checked ? S.selected.add(s.n) : S.selected.delete(s.n);
        e.target.closest(".shot").classList.toggle("selected", e.target.checked);
        const bar = $("#sel-bar");
        if (bar) bar.replaceWith(selectionBar(run, runBusy(run.run_id)));
      } }));
  }
  if (s.image) {
    thumb.append(h("button", { class: "set-cover", title: "Use as this format's cover in the Studio",
      "aria-label": `Use shot ${s.n} as the format cover`, onclick: (e) => { e.stopPropagation(); setFormatMedia(run, "cover", s.n); } }, icon("star", 12)));
  }
  const hasVoice = !!(s.audio && !run.song);
  // In the video, a line taken from its clip and a silent shot of a clip-sound video are heard
  // from the clip itself; any other line is the voice file laid over a silent clip.
  // A talking clip of a clip-sound video whose line has not been read from it yet (the job
  // stopped before the voices) has its own voice in it and no voice file: play the clip's sound.
  // It used to play muted, which looked as if the clips had been made without voices.
  const unread = !!(run.clip_sound && spoken && s.clip && !s.audio && s.kind === "shot" && !shot.talk);
  const clipHasTheSound = !!(s.own_voice || (run.clip_sound && !spoken) || unread);
  if (s.clip) {
    playBtn = h("button", { class: "play-audio", type: "button", title: hasVoice || clipHasTheSound ? "Play the clip with its sound" : "Play the clip",
      "aria-label": `Play shot ${s.n}'s clip with its sound`,
      onclick: (e) => {
        e.stopPropagation();
        if (sounding) { stopAll(); return; }
        stopAll();
        const v = theVideo();
        sounding = true; v.loop = false; v.muted = !clipHasTheSound; v.currentTime = 0;
        thumb.classList.add("playing"); setIcon(playBtn, "stop");
        v.onended = stopAll;
        v.play().catch(() => stopAll());
        if (!clipHasTheSound && hasVoice) { const a = theVoice(); a.currentTime = 0; a.play().catch(() => {}); }
      } }, icon("play", 13));
  }
  if (hasVoice) {
    voiceBtn = h("button", { class: "play-audio", type: "button", title: "Play the line only", "aria-label": `Play shot ${s.n}'s line only`,
      onclick: (e) => {
        e.stopPropagation();
        const a = theVoice();
        const wasPlaying = !sounding && !a.paused;
        stopAll();
        if (wasPlaying) return;
        a.currentTime = 0; setIcon(voiceBtn, "stop");
        a.onended = () => setIcon(voiceBtn, "volume");
        a.play().catch(() => setIcon(voiceBtn, "volume"));
      } }, icon("volume", 13));
  }
  if (playBtn || voiceBtn) thumb.append(h("div", { class: "play-row" }, voiceBtn, playBtn));
  const covered = !!(run.clip_sound && spoken && s.kind === "shot" && !shot.talk && s.clip && s.audio && !s.own_voice);
  const redoClipBtn = () => h("button", { class: "btn small", type: "button", disabled: busy,
    title: "Make this shot's clip again from the same picture. Its line is then read from the new clip.",
    onclick: () => runStep(run, "video", [s.n]) }, "Redo clip");
  const trustBtn = () => h("button", { class: "btn small primary", type: "button", disabled: busy,
    title: "You played the clip and it says the line: take the voice from the clip anyway. No new clip is made.",
    onclick: () => useClipVoice(run, s.n) }, "Use the clip’s voice");
  const againBtn = (label, cls = "btn small") => h("button", { class: cls, type: "button", disabled: busy,
    title: "Listen to the clip again and take the line from it if it is there. No new clip is made.",
    onclick: () => runStep(run, "voice", [s.n]) }, label);
  const info = h("div", { class: "shot-info" },
    spoken ? [h("div", { class: "speaker" }, shot.speaker), h("div", { class: "line" }, shot.vo_line)]
      : s.kind === "texts" ? [h("div", { class: "speaker" }, `texts from ${(shot.texts || {}).from || "?"}`), h("div", { class: "line" }, ((shot.texts || {}).messages || []).join(" / "))]
      : h("div", { class: "line silent" }, s.kind === "card" ? "time card" : s.kind === "app_screen" ? `App screen: ${screenTitle(shot.app_screen)}${(screenFor(shot.app_screen) || {}).clip_url && !shot.app_still ? " (recording)" : ""}` :
        (shot.captions || []).length ? `on screen: ${shot.captions.map((c) => (c.text || "").replace(/\n/g, " ")).join(" / ")}` :
        shot.caption ? `caption: ${shot.caption}` : "silent"),
    s.kind === "app_screen" && (screenFor(shot.app_screen) || {}).wide
      ? h("div", { class: "line-note" }, s.image ? "On the laptop the hero is watching, as in the video."
        : run.app_hand ? "A wide screen: in the video it plays on a laptop the hero is watching. The desk is drawn with the images."
        : "A wide screen: in the video it plays on a laptop, not on the phone.")
      : s.kind === "app_screen" && run.app_hand
      ? h("div", { class: "line-note" }, s.image ? "On the phone in the hero's hand, as in the video." : "In the video this sits on a phone in the hero's hand. The hand is drawn with the images.")
      : s.kind === "texts"
      ? h("div", { class: "line-note" }, "The messages arrive one at a time, each with a soft pop. Edit them under Script and editing; it costs nothing.")
      : null,
    unread ? h("div", { class: "line-note" }, "The clip has its own voice (press play). Its line is read from the clip when the voices are recorded.") : null,
    // The clip said the line, but tripped over it (clip_sound.stumble): show what it said.
    spoken && s.stumble ? h("div", { class: "line-note trip" },
      h("div", {}, `Not a clean take. The clip says “${s.stumble.said}”`),
      h("div", { class: "trip-btns" }, redoClipBtn())) : null,
    // Clip sound is on, but this line is the added voice laid over the clip: the clip said
    // something else (or nothing), so the lips and the voice do not go together.
    covered ? (typeof s.clip_said === "string"
      ? h("div", { class: "line-note trip" },
          h("div", {}, s.clip_said ? `The clip says “${s.clip_said}” instead, so the added voice is laid over it.`
            : "Nobody speaks in the clip, so the added voice is laid over it."),
          h("div", { class: "trip-btns" }, trustBtn(), againBtn("Check again"), redoClipBtn()))
      : h("div", { class: "line-note trip" },
          h("div", {}, "Added voice, not the clip’s own, so the lips may not match."),
          h("div", { class: "trip-btns" }, trustBtn(), againBtn("Check again"), redoClipBtn()))) : null,
    reviewNotes(run, s, busy),
    spoken && s.trusted ? h("div", { class: "line-note" }, "The clip’s own voice, on your say-so. ",
      h("button", { class: "link-btn", type: "button", disabled: busy, onclick: () => useClipVoice(run, s.n, false) }, "Undo")) : null);
  // Your own picture or clip, made somewhere else: the file goes straight in, nothing is generated.
  const fileInputs = [];
  const ownFile = (kind) => {
    const input = h("input", { type: "file", accept: kind === "picture" ? "image/png,image/jpeg,image/webp" : "video/mp4,video/quicktime,video/*", class: "hidden-file",
      onchange: async () => {
        const f = input.files && input.files[0];
        input.value = "";
        if (!f) return;
        try {
          if (kind === "picture" && s.clip && !await confirmDialog({ title: `Use your picture for shot ${s.n}?`,
            text: "Its clip was made from the old picture, so it is taken out. Make the clip again (Clip), or bring your own clip too.", ok: "Use my picture" })) return;
          const out = await api("PUT", `/api/runs/${encodeURIComponent(run.run_id)}/shots/${s.n}/${kind}`, kind === "picture" ? { image: await readFile(f) } : { video: await readFile(f) });
          toast(kind === "picture" ? `Shot ${s.n}: your picture is in${out.shape !== "9:16" ? ` (it is ${out.shape}, so the video crops it to fill the screen)` : ""}`
            : `Shot ${s.n}: your clip is in (${out.seconds} s)`, "ok");
          await loadRun(run.run_id);
        } catch (e) { toast(e.message, "bad"); }
      } });
    fileInputs.push(input);            // outside the button: a click on it would bubble back to the button
    return h("button", { disabled: busy || !drawable, title: kind === "picture"
      ? "Use a picture you made somewhere else (ChatGPT, Midjourney, Grok...). Nothing is generated."
      : "Use a clip you made somewhere else (Grok, Kling, Sora...). Nothing is generated.",
      onclick: () => input.click() }, kind === "picture" ? "My picture" : "My clip");
  };
  const copyPrompt = () => h("button", { disabled: !drawable || !(shot.image_prompt || "").trim(),
    title: "Copy what this shot's picture should show, to paste into ChatGPT, Midjourney or Grok. Ask for a tall 9:16 picture.",
    onclick: async () => { try { await navigator.clipboard.writeText(fullPicturePrompt(run, shot)); toast("Picture prompt copied", "ok"); } catch { toast("Could not copy from this page", "bad"); } } }, "Copy prompt");
  const actions = h("div", { class: "shot-actions" },
    h("button", { disabled: busy || !drawable, title: shot.talk ? "New keyframe and talking clip" : shot.animate ? "New keyframe and clip" : "New keyframe", onclick: () => reroll(run, s) }, "Reroll"),
    h("button", { disabled: busy || !drawable, title: "Redo the keyframe only", onclick: () => runStep(run, "images", [s.n]) }, "Image"),
    h("button", { disabled: busy || !spoken, title: run.song ? "Make the whole song again" : shot.talk ? "Redo the voice line (then redo its talking clip)" : "Redo the voice line",
      onclick: () => runStep(run, "voice", run.song ? null : [s.n]) }, run.song ? "Song" : "Voice"),
    copyPrompt(), ownFile("picture"), ownFile("clip"), ...fileInputs);
  return h("article", { class: `shot${selected ? " selected" : ""}` }, thumb, info, actions);
}

// ------------------------------------------------------------ self-review
// review.py on the server: Claude checks each picture, each clip and the cut. A shot's current
// verdicts come with the run (s.review.picture / s.review.clip); a verdict about a picture or
// clip that has been made again since is not sent.
const reviewOpen = (e) => e && e.verdict === "redo" && !e.ignored;
function reviewBadge(s) {
  const r = s.review;
  if (!r) return null;
  const flagged = ["picture", "clip"].filter((k) => reviewOpen(r[k]));
  if (flagged.length) return h("span", { class: "badge review-bad", title: `The review flagged this shot's ${flagged.join(" and ")}. See the note under it.` }, "⚠ review");
  const checked = ["picture", "clip"].filter((k) => r[k]);
  return checked.length ? h("span", { class: "badge review-ok", title: `Checked by the review: ${checked.join(" and ")} look right` }, "✓") : null;
}

async function reviewFix(run, n, what) {
  run = await saveFirst(run);
  if (!run) return;
  const s = run.shots.find((x) => x.n === n);
  const est = what === "picture" ? estimateReroll(run, s) : estimateStep(run, "video", [n]);
  const ok = await confirmDialog({ title: what === "picture" ? `Draw shot ${n} again with the fix?` : `Make shot ${n}'s clip again with the fix?`,
    rows: est.rows, total: est.total,
    text: what === "picture" ? "A new picture, with the reviewer's fix added to its description, then a new clip from it if the shot moves. Both are checked again."
      : "A new clip from the same picture, with the reviewer's fix added to what happens in it. It is checked again." });
  if (!ok) return;
  releaseMedia();
  await submit(api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/review/fix`,
    { shots: [n], what, provider: providerBody() }), `fix shot ${n}`);
}

async function reviewIgnore(run, n, what, ignored = true) {
  try {
    await api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/review/ignore`, { n, what, ignored });
  } catch (e) { toast(e.message, "bad"); return; }
  await loadRun(run.run_id);
}

async function useClipFrom(run, n, start) {
  try {
    await api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/clip-start`, { n, start });
  } catch (e) { toast(e.message, "bad"); return; }
  toast(`Shot ${n} now starts at ${start.toFixed(1)}s of its clip. Put the video together again to see it.`, "ok");
  await loadRun(run.run_id);
}

function reviewNotes(run, s, busy) {
  const r = s.review;
  if (!r) return null;
  const out = [];
  for (const what of ["picture", "clip"]) {
    const e = r[what];
    if (!e || !e.problems || !e.problems.length) continue;
    const label = what === "picture" ? "Picture" : "Clip";
    const big = e.problems.filter((p) => p.severity === "redo");
    const small = e.problems.filter((p) => p.severity !== "redo");
    const starts = what === "clip" ? e.problems.filter((p) => typeof p.start === "number") : [];
    const startBtns = starts.map((p) => h("button", { class: "btn small", type: "button", disabled: busy,
      title: "Use the clip from this moment, where the reviewer saw the action happen (no new clip is made)",
      onclick: () => useClipFrom(run, s.n, p.start) }, `Use from ${p.start.toFixed(1)}s`));
    if (big.length && !e.ignored) {
      out.push(h("div", { class: "line-note trip review-note" },
        h("div", { class: "review-head" }, `${label} check`),
        ...big.map((p) => h("div", {}, p.what)),
        ...small.map((p) => h("div", { class: "review-minor" }, p.what)),
        h("div", { class: "trip-btns" },
          h("button", { class: "btn small primary", type: "button", disabled: busy || !s.image,
            onclick: () => reviewFix(run, s.n, what) }, what === "picture" ? "Redraw with fix" : "Redo with fix"),
          ...startBtns,
          h("button", { class: "btn small", type: "button", disabled: busy, title: "It is fine as it is: set the flag aside",
            onclick: () => reviewIgnore(run, s.n, what) }, "Leave it")),
        e.fixes ? h("div", { class: "review-minor" }, `Made again ${e.fixes === 1 ? "once" : `${e.fixes} times`} by the review so far.`) : null));
    } else {
      const notes = e.ignored ? big.concat(small) : small;
      if (!notes.length) continue;
      out.push(h("details", { class: "review-details" },
        h("summary", {}, `${label} notes (${notes.length})${e.ignored ? ", set aside" : ""}`),
        ...notes.map((p) => h("div", { class: "review-minor" }, p.what)),
        startBtns.length || e.ignored ? h("div", { class: "trip-btns" }, ...startBtns,
          e.ignored ? h("button", { class: "btn small", type: "button", disabled: busy, onclick: () => reviewIgnore(run, s.n, what, false) }, "Flag it again") : null) : null));
    }
  }
  return out.length ? out : null;
}

function fmtSec(t) { return typeof t === "number" ? `${t.toFixed(1)}s` : ""; }

function reviewPanel(run, busy) {
  const box = h("section", { class: "captions-panel review-panel", "aria-label": "Self-review" });
  const rv = run.review || {};
  const draw = () => {
    const mode = rv.on ? (rv.auto_fix ? "fix" : "check") : "off";
    const set = async (v) => {
      if (v === mode) return;
      try {
        const r = await api("PUT", `/api/runs/${encodeURIComponent(run.run_id)}/review-settings`, { on: v !== "off", auto_fix: v === "fix" });
        rv.on = r.on; rv.auto_fix = r.auto_fix;
      } catch (e) { toast(e.message, "bad"); }
      draw();
    };
    const pics = run.shots.filter((s) => s.review && reviewOpen(s.review.picture)).map((s) => s.n);
    const clips = run.shots.filter((s) => s.review && reviewOpen(s.review.clip)).map((s) => s.n);
    const checked = run.shots.filter((s) => s.review && (s.review.picture || s.review.clip)).length;
    const canCheck = run.shots.some((s) => s.image || s.clip);
    const fin = rv.final;
    const finIssues = fin ? fin.issues || [] : [];
    const eyes = fin && fin.eyes;
    const startCheck = async (what, again = false) => {
      run = await saveFirst(run);
      if (!run) return;
      const n = run.shots.filter((s) => s.image || s.clip).length;
      const ok = await confirmDialog({ title: what === "final" ? "Check the finished video?" : "Check this video with Claude?",
        rows: what === "final" ? [["Checks", "black, frozen and silent stretches, slow shots (free)"], ["Look", "one look at a strip of the cut"]]
          : [["Pictures and clips", `${n} shots`], ["Price", "about 2¢ a check"]],
        total: what === "final" ? 0.03 : Math.round(n * 2 * 0.02 * 100) / 100,
        text: "Claude looks at each picture next to its character sheets and the earlier shot of its scene, at each clip as a strip of frames, and at the finished cut, and flags what a viewer would notice. Nothing is made again unless you ask.",
        ok: "Check" });
      if (!ok) return;
      await submit(api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/review`, { what, again, provider: providerBody() }), "review");
    };
    box.replaceChildren(...[
      h("div", { class: "panel-title" }, "Self-review"),
      chips([["off", "Off"], ["check", "Check as it is made"], ["fix", "Check and redo"]], mode, set, "Self-review for this video"),
      checked ? h("div", { class: "field-note" },
        `${checked} ${checked === 1 ? "shot" : "shots"} checked.` + (pics.length || clips.length ? "" : " Nothing flagged.")
        + (rv.cost ? ` Review cost so far $${rv.cost.toFixed(2)}.` : "")) : null,
      pics.length || clips.length ? h("div", { class: "notice" },
        [pics.length ? `Pictures flagged: ${pics.join(", ")}.` : "", clips.length ? `Clips flagged: ${clips.join(", ")}.` : ""].filter(Boolean).join(" ")
        + " Each card says what is wrong. ",
        pics.length > 1 ? h("button", { class: "btn small", disabled: busy, onclick: () => fixAll(run, pics, "picture") }, `Redraw all ${pics.length} with their fixes`) : null,
        clips.length > 1 ? h("button", { class: "btn small", disabled: busy, onclick: () => fixAll(run, clips, "clip") }, `Redo all ${clips.length} clips with their fixes`) : null) : null,
      fin ? h("div", { class: "review-final" },
        h("div", { class: "review-head" }, finIssues.length ? `The finished video: ${plural(finIssues.length, "note")}` : "The finished video: nothing found"),
        ...finIssues.slice(0, 8).map((i) => h("div", { class: i.severity === "redo" ? "review-bad-line" : "review-minor" },
          (typeof i.at === "number" ? `${fmtSec(i.at)} ` : "") + i.what)),
        eyes || fin.speech ? ((m) => h("div", { class: "review-minor" }, (eyes ? "Measured by Claude Eyes: " : "Measured: ") + [
          m.cuts_per_min != null ? `${m.cuts_per_min} cuts a minute` : "",
          m.median_shot != null ? `median shot ${m.median_shot}s` : "",
          m.words_per_minute != null ? `${m.words_per_minute} words a minute` : "",
          m.lufs != null ? `${m.lufs} LUFS` : ""].filter(Boolean).join(", ") + "."))({ ...(fin.speech || {}), ...(eyes || {}) }) : null) : null,
      h("div", { class: "trip-btns" },
        h("button", { class: "btn small", disabled: busy || !canCheck, onclick: () => startCheck("all") }, checked ? "Check what is new" : "Check the shots now"),
        checked ? h("button", { class: "btn small ghost", disabled: busy, onclick: () => startCheck("all", true) }, "Check everything again") : null,
        run.final_video ? h("button", { class: "btn small ghost", disabled: busy, onclick: () => startCheck("final", !!fin) }, "Check the cut") : null),
      run.qa_report ? h("a", { class: "field-note", href: bust(run.qa_report, run.run_id), target: "_blank", rel: "noopener" }, "Open the report (qa_report.json)") : null,
      !checked && !fin ? h("div", { class: "field-note" },
        "Claude checks each picture before its clip is made, each clip as it lands and the finished cut, and flags what a viewer would notice. About 2¢ a check." + (rv.eyes ? " Claude Eyes is installed: the cut's pacing is measured too." : "")) : null,
    ].filter(Boolean));
  };
  draw();
  return box;
}

async function fixAll(run, shots, what) {
  run = await saveFirst(run);
  if (!run) return;
  const est = what === "picture" ? estimateStep(run, "images", shots) : estimateStep(run, "video", shots);
  const ok = await confirmDialog({ title: `Make ${shots.length} ${what === "picture" ? "pictures" : "clips"} again with the reviewer's fixes?`,
    rows: est.rows, total: est.total,
    text: what === "picture" ? "New pictures with the fixes in their descriptions, then new clips from them where the shots move. All are checked again."
      : "New clips from the same pictures, with the fixes in what happens. All are checked again." });
  if (!ok) return;
  releaseMedia();
  await submit(api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/review/fix`, { shots, what, provider: providerBody() }), "fixes");
}

function sideColumn(run, busy) {
  const col = h("aside", { class: "side-col" });
  const final = h("section", { class: "side-card", "aria-label": "Final video" }, h("div", { class: "panel-title" }, "Final video"));
  if (run.final_video) {
    const src = bust(run.final_video, run.run_id);
    final.append(h("video", { class: "player", controls: true, playsinline: true, preload: "metadata", src }),
      h("div", { class: "final-actions" },
        h("a", { class: "btn small", href: src, download: `${run.run_id}.mp4` }, icon("download", 14), "Download"),
        h("a", { class: "btn small ghost", href: src, target: "_blank", rel: "noopener" }, "Open"),
        h("button", { class: "btn small ghost", onclick: () => setFormatMedia(run, "example"),
          title: "Show this video on the format's page as its example" }, "Use as example")));
  } else {
    final.append(h("div", { class: "player-empty" }, run.script ? "Not assembled yet. It appears here once the images, clips and voices are in." : "No video yet."));
  }
  col.append(final);
  if (run.script) col.append(soundPanel(run, busy));
  if (run.script) col.append(reviewPanel(run, busy));
  if (run.script) col.append(modelPanel(run, busy), qualityPanel(run, busy));
  if (run.script && run.music) col.append(musicPanel(run, busy));
  if (run.script && captionStyles().length) col.append(captionsPanel(run, busy));
  if (run.voices && run.voices.length) col.append(voicesPanel(run, busy));
  if (run.song) {
    col.append(h("section", { class: "side-card", "aria-label": "Song" }, h("div", { class: "panel-title" }, "Song"),
      h("div", { class: "song-style" }, run.song.style),
      run.song.audio ? h("audio", { class: "voice-player", controls: true, preload: "none", src: bust(run.song.audio, run.run_id) })
        : h("div", { class: "field-note" }, "Not made yet: run the voice step.")));
  }
  if (run.cost.rows.length) {
    col.append(h("section", { class: "side-card", "aria-label": "Cost" }, h("div", { class: "panel-title" }, "Cost so far"),
      h("div", { class: "cost-rows" },
        run.cost.rows.map((r) => h("div", {}, h("span", {}, r.item), h("span", {}, usd(r.usd)))),
        h("div", { class: "total" }, h("span", {}, "Estimated total"), h("span", {}, usd(run.cost.total))))));
  }
  return col;
}

// ------------------------------------------------------------ voice finder
// Search the public ElevenLabs voice library, hear a voice, and give it to a speaker. Adding a
// voice puts it in the ElevenLabs account (a voice slot on the plan; it costs nothing by itself).
const VF_AGES = [["", "Any age"], ["young", "Young"], ["middle_aged", "Middle aged"], ["old", "Older"]];
const VF_GENDERS = [["", "Any"], ["male", "Male"], ["female", "Female"], ["neutral", "Neutral"]];
function voiceFinder(run, startWith, onUse) {
  const root = $("#modal-root");
  const st = { speaker: "", gender: "", age: "", search: "", page: 0, list: [], more: false, loading: false, error: "", busy: "", given: {}, playing: null, audio: null, asked: 0 };
  const forSpeaker = (who) => {
    const v = run.voices.find((x) => x.speaker === who) || {};
    st.speaker = who; st.gender = v.gender || ""; st.age = v.age || "";
  };
  forSpeaker(startWith || (run.voices[0] || {}).speaker || "");
  const stop = () => { if (st.audio) { st.audio.pause(); st.audio = null; } st.playing = null; };
  const close = () => { stop(); document.removeEventListener("keydown", key); root.replaceChildren(); };
  const key = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", key);

  const load = async (more) => {
    const asked = ++st.asked;
    st.loading = true; st.error = ""; if (!more) { st.page = 0; st.list = []; stop(); }
    draw();
    try {
      const q = new URLSearchParams({ gender: st.gender, age: st.age, search: st.search, page: String(st.page) });
      const r = await api("GET", `/api/voices/library?${q}`);
      if (asked !== st.asked) return;                       // a newer search was started meanwhile
      st.error = r.error || ""; st.more = !!r.has_more;
      st.list = more ? st.list.concat(r.voices || []) : (r.voices || []);
    } catch (e) { if (asked !== st.asked) return; st.error = e.message; }
    st.loading = false; draw();
  };
  const play = (v) => {
    const was = st.playing; stop();
    if (was === v.voice_id) { draw(); return; }
    if (!v.preview_url) { toast("This voice has no sample to play.", "bad"); return; }
    const a = new Audio(v.preview_url); st.audio = a; st.playing = v.voice_id;
    a.onended = () => { if (st.playing === v.voice_id) { st.playing = null; draw(); } };
    a.play().catch(() => { st.playing = null; draw(); toast("Could not play the sample.", "bad"); });
    draw();
  };
  const use = async (v) => {
    if (st.busy) return;
    st.busy = v.voice_id; draw();
    try {
      let id = v.voice_id, name = v.name;
      const mine = (S.voices || []).some((x) => x.voice_id === v.voice_id);
      if (!mine) {
        const r = await api("POST", "/api/voices/library/add", { public_owner_id: v.public_owner_id, voice_id: v.voice_id, name: v.name });
        id = r.voice_id; name = r.name || v.name;
        if (r.voices && r.voices.length) S.voices = r.voices; else await loadVoices(true);
      }
      await onUse(st.speaker, id);
      st.given[v.voice_id] = st.speaker; v.in_account = true;
      toast(`${name} is now ${st.speaker}'s voice.`, "ok");
    } catch (e) { toast(e.message, "bad"); }
    st.busy = ""; draw();
  };

  // The dialog is built once; only the results are drawn again. (Rebuilding the whole dialog on
  // every change replayed its fade-in, which made it blink, and dropped the cursor from the search box.)
  const speakers = run.voices.map((v) => v.speaker);
  const sel = (id, label, value, options, onchange) => {
    const box = h("select", { id, onchange: (e) => onchange(e.target.value) }, options.map(([val, text]) => h("option", { value: val, selected: val === value }, text)));
    return [h("label", { class: "vf-field", for: id }, h("span", {}, label), box), box];
  };
  const [genderField, genderSel] = sel("vf-gender", "Gender", st.gender, VF_GENDERS, (v) => { st.gender = v; load(false); });
  const [ageField, ageSel] = sel("vf-age", "Age", st.age, VF_AGES, (v) => { st.age = v; load(false); });
  const [forField] = sel("vf-for", "Voice for", st.speaker, speakers.map((x) => [x, x]),
    (v) => { forSpeaker(v); genderSel.value = st.gender; ageSel.value = st.age; load(false); });
  const searchBox = h("input", { id: "vf-search", type: "search", value: st.search, placeholder: "energetic, American, casual…", autocomplete: "off" });
  const searchBtn = h("button", { type: "submit", class: "btn primary small" }, "Search");
  const results = h("div", { class: "vf-results", "aria-live": "polite" });
  root.replaceChildren(h("div", { class: "modal-back", onclick: (e) => e.target === e.currentTarget && close() },
    h("div", { class: "modal wide", role: "dialog", "aria-modal": "true", "aria-label": "Find more voices" },
      h("div", { class: "vf-head" }, h("h2", {}, "Find more voices"),
        h("button", { type: "button", class: "icon-btn", "aria-label": "Close", onclick: close }, icon("x", 16))),
      h("p", {}, "From the ElevenLabs voice library. Using one adds it to your ElevenLabs voices: it takes a voice slot on your plan and costs nothing by itself."),
      h("form", { class: "vf-controls", onsubmit: (e) => { e.preventDefault(); st.search = searchBox.value.trim(); load(false); } },
        forField, genderField, ageField,
        h("label", { class: "vf-field grow", for: "vf-search" }, h("span", {}, "Words to look for"), searchBox),
        searchBtn),
      results)));

  const draw = () => {
    searchBtn.disabled = st.loading;
    const rows = st.list.map((v) => {
      const tags = [v.gender, (v.age || "").replace("_", " "), v.accent, v.style, v.use_case].filter(Boolean).join(" · ");
      const given = st.given[v.voice_id];
      return h("li", { class: `vf-row${given ? " given" : ""}` },
        h("button", { type: "button", class: "vf-play", "aria-label": `${st.playing === v.voice_id ? "Stop" : "Hear"} ${v.name}`, onclick: () => play(v) },
          st.playing === v.voice_id ? "■" : "▶"),
        h("div", { class: "vf-what" },
          h("div", { class: "vf-name" }, v.name, v.in_account && !given ? h("span", { class: "vf-mine" }, "in your voices") : null),
          tags ? h("div", { class: "vf-tags" }, tags) : null,
          v.description ? h("div", { class: "vf-desc" }, v.description) : null),
        given ? h("span", { class: "vf-done" }, icon("check", 14), `${given}'s voice`)
          : h("button", { type: "button", class: "btn small", disabled: !!st.busy || !st.speaker, onclick: () => use(v) },
              st.busy === v.voice_id ? "Adding…" : `Use for ${st.speaker || "…"}`));
    });
    const list = results.querySelector(".vf-list");
    const scroll = list ? list.scrollTop : 0;
    results.replaceChildren(...[
      st.error ? h("div", { class: "field-note warn vf-state", role: "alert" }, st.error)
        : st.loading && !st.list.length ? h("div", { class: "vf-state" }, "Searching the ElevenLabs library…")
        : !st.list.length ? h("div", { class: "vf-state" }, "No voices match. Try another word, or set age and gender to Any.")
        : h("ul", { class: "vf-list" }, rows),
      st.list.length && st.more && !st.error ? h("div", { class: "vf-more" },
        h("button", { type: "button", class: "btn ghost small", disabled: st.loading, onclick: () => { st.page += 1; load(true); } }, st.loading ? "Loading…" : "Show more")) : null,
    ].filter(Boolean));
    const now = results.querySelector(".vf-list");
    if (now) now.scrollTop = scroll;
  };
  searchBox.focus();
  load(false);
}

// ------------------------------------------------------------ voices panel
const VOICE_SOURCE = { auto: "cast for this video", manual: "your pick", config: "from your config", default: "default voice" };
function voicesPanel(run, busy) {
  const box = h("section", { class: "voices-panel", "aria-label": "Voices" });
  // Give a speaker a voice. Lines already spoken in the old voice are offered for a redo.
  const give = async (speaker, voiceId) => {
    const r = await api("PUT", `/api/runs/${encodeURIComponent(run.run_id)}/voices`, { speaker, voice_id: voiceId || null });
    run.voices = r.voices;
    const mine = (run.voices.find((x) => x.speaker === speaker) || {}).shots || [];
    const lines = run.shots.filter((s) => mine.includes(s.n) && s.audio).map((s) => s.n);
    S.voiceRedo = lines.length ? { run: run.run_id, speaker, shots: lines } : null;
    draw();
  };
  const draw = () => {
    const rows = run.voices.map((v) => {
      const play = h("button", { class: "icon-btn", type: "button", title: "Hear this voice", "aria-label": `Hear ${v.speaker}'s voice`,
        onclick: (e) => playPreview(v.voice_id, e.currentTarget) }, "▶");
      const pick = async (voiceId) => {
        try { await give(v.speaker, voiceId); } catch (e) { toast(e.message, "bad"); draw(); }
      };
      return h("div", { class: "voice-row" },
        h("div", { class: "voice-who" }, h("b", {}, v.speaker),
          h("span", { class: `voice-src ${v.source}` }, VOICE_SOURCE[v.source] || v.source,
            v.gender || v.age ? ` · ${[v.gender, (v.age || "").replace("_", " ")].filter(Boolean).join(", ")}` : "")),
        S.voices && S.voices.length
          ? voiceSelect(v.voice_id, pick, { label: `Voice for ${v.speaker}`, emptyLabel: v.source === "auto" || v.source === "manual" ? "Back to the default" : null })
          : h("span", { class: "dim voice-id" }, v.name || v.voice_id),
        play);
    });
    const redo = S.voiceRedo && S.voiceRedo.run === run.run_id ? S.voiceRedo : null;
    box.replaceChildren(...[
      h("div", { class: "panel-title" }, h("span", {}, "Voices"),
        h("button", { class: "btn small ghost", type: "button", title: "Read the voice list from ElevenLabs again",
          onclick: async () => { await loadVoices(true); draw(); toast(S.voicesError || `${S.voices.length} voices`, S.voicesError ? "bad" : "ok"); } }, "Refresh")),
      S.voicesError ? h("div", { class: "field-note warn" }, S.voicesError) : null,
      h("div", { class: "voice-list" }, rows),
      redo ? h("div", { class: "notice" }, `${redo.speaker} already has ${plural(redo.shots.length, "spoken line")} in the old voice. `,
        h("button", { class: "btn small", disabled: busy, onclick: () => { const r = redo; S.voiceRedo = null; runStep(run, "voice", r.shots); } }, "Redo them")) : null,
      S.voices && S.voices.length && run.voices.length ? h("button", { class: "btn small find-voices", type: "button",
        onclick: () => voiceFinder(run, [...run.voices].filter((x) => x.speaker !== "narrator").sort((p, q) => q.shots.length - p.shots.length)
          .concat(run.voices)[0].speaker, give) },
        icon("search", 14), "Find more voices") : null,
      h("div", { class: "field-note" }, "People without a voice of their own get one from your ElevenLabs voices, matched by gender and age. Change any of them here before the voice step."),
    ].filter(Boolean));
  };
  draw();
  if (S.voices === null) loadVoices().then(draw);
  return box;
}

// ----------------------------------------------------------- script panel
// Let go of every clip and sound on the page. While the browser holds one open, the server
// has the file open too, and Windows will not let an open file be renamed or replaced.
// Voice players made with new Audio() are not in the page, so they are kept here to be let go too.
const LOOSE_AUDIO = new Set();
// Only the shots' own clips and voices: the finished video stays in its player.
function releaseMedia() {
  LOOSE_AUDIO.forEach((a) => { try { a.pause(); a.removeAttribute("src"); a.load(); } catch { /* gone */ } });
  LOOSE_AUDIO.clear();
  const ofShot = (u) => /\/(shots|audio)\//.test(u || "");
  document.querySelectorAll("video, audio").forEach((m) => {
    const srcs = [m.getAttribute("src"), ...[...m.querySelectorAll("source")].map((x) => x.getAttribute("src"))];
    if (!srcs.some(ofShot)) return;
    try { m.pause(); m.removeAttribute("src"); m.querySelectorAll("source").forEach((x) => x.remove()); m.load(); } catch { /* gone already */ }
  });
}

// Delete a video: its pictures, clips, voices and the finished cut. Asked first; cannot be undone.
async function deleteRun(run) {
  const name = (run.premise || run.run_id).trim();
  const ok = await confirmDialog({ title: "Delete this video?", ok: "Delete video", danger: true,
    text: `\u201c${name.length > 140 ? name.slice(0, 140) + "\u2026" : name}\u201d`,
    note: "Its script, pictures, clips, voices and the finished video are removed from this computer. This cannot be undone. Download the finished video first if you want to keep it." });
  if (!ok) return;
  // Windows will not delete a file that is still open in a player on this page.
  releaseMedia();
  document.querySelectorAll("video, audio").forEach((m) => { try { m.pause(); m.removeAttribute("src"); m.querySelectorAll("source").forEach((x) => x.remove()); m.load(); } catch { /* gone */ } });
  try {
    await api("DELETE", `/api/runs/${encodeURIComponent(run.run_id)}`);
  } catch (e) {
    toast(e.message, "bad");
    if (S.runId === run.run_id) renderMain();       // put the players back
    return;
  }
  toast("Video deleted", "ok");
  delete S.runTab[run.run_id];
  const here = S.runId === run.run_id;
  if (here) { S.run = null; S.runId = null; location.hash = "#/new"; }
  await refreshRuns();
}

async function moveShot(run, n, to) {
  releaseMedia();
  await new Promise((r) => setTimeout(r, 250));
  try {
    await api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/move`, { shot: n, to });
  } catch (e) { toast(e.message, "bad"); return; }
  S.moved = { run: run.run_id, from: n, to };
  S.stamps[run.run_id] = Date.now();          // the files behind each number changed
  S.selected.clear(); S.afterSave = null; S.saveErrors = null;
  await loadRun(run.run_id, { keepDraft: false });
  const row = document.getElementById(`srow-${to}`);
  if (row) { row.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); row.classList.add("just-moved"); }
}

// Take a shot out of the script, with its picture, clip and voice. Asked first.
async function removeShot(run, s) {
  const what = s.card ? `the time card \u201c${s.card}\u201d` : s.texts ? `the text messages from ${s.texts.from}` : s.app_screen ? "the app screen"
    : (s.vo_line || "").trim() ? `\u201c${s.vo_line.trim()}\u201d` : "a silent shot";
  const ok = await confirmDialog({ title: `Remove shot ${s.n}?`, ok: "Remove shot", danger: true, text: `Shot ${s.n}: ${what}`,
    note: "Its picture, clip and voice are deleted and the shots after it move up one. This cannot be undone. Assemble again afterwards to get the video without it." });
  if (!ok) return;
  releaseMedia();
  await new Promise((r) => setTimeout(r, 250));
  try {
    await api("DELETE", `/api/runs/${encodeURIComponent(run.run_id)}/shots/${s.n}`);
  } catch (e) { toast(e.message, "bad"); return; }
  toast(`Shot ${s.n} removed`, "ok");
  S.stamps[run.run_id] = Date.now();
  S.selected.clear(); S.afterSave = null; S.saveErrors = null; S.moved = null; S.added = null;
  await loadRun(run.run_id, { keepDraft: false });
}

// "Add a shot": a few plain questions; the server writes the shot from the answers (shot_new.py).
function addShotDialog(run, after) {
  const root = $("#modal-root");
  const shots = run.script.shots;
  const cast = run.script.characters.map((c) => c.id);
  const fmt = S.formats.find((f) => f.name === run.format) || {};
  const before = shots.slice(0, after).reverse().find((x) => (x.image_prompt || "").trim() || x.card || x.montage);
  const canContinue = !!(before && (before.image_prompt || "").trim() && !before.montage);
  const st = { kind: "scene", characters: canContinue ? before.characters.filter((c) => cast.includes(c)).slice(0, 2) : [], framing: "",
    sees: "", moves: "", line: "", speaker: "", same_place: canContinue, from: "", messages: ["", ""], text: "" };
  const close = () => { root.replaceChildren(); document.removeEventListener("keydown", key); };
  const key = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", key);
  const err = h("div", { class: "notice bad hidden", role: "alert" });
  const body = h("div", { class: "form-body" });
  const okBtn = h("button", { class: "btn primary", type: "button" }, "Add shot");
  const field = (label, control, note) => h("label", { class: "field" }, h("span", {}, label), control, note ? h("span", { class: "field-note dim" }, note) : null);
  const draw = () => {
    const kinds = [["scene", "A scene shot", "a picture that moves"], ["texts", "Text messages", "on the phone"]];
    if (fmt.limits && fmt.limits.cards) kinds.push(["card", "Time card", "\u201c6 MONTHS LATER\u201d"]);
    const kindRow = h("div", { class: "chips", role: "radiogroup", "aria-label": "What kind of shot" }, kinds.map(([v, text, sub]) =>
      h("button", { type: "button", class: `chip${st.kind === v ? " on" : ""}`, role: "radio", "aria-checked": String(st.kind === v),
        onclick: () => { st.kind = v; draw(); } }, text, h("span", { class: "chip-sub" }, sub))));
    const parts = [kindRow];
    if (st.kind === "scene") {
      const who = h("div", { class: "chips", role: "group", "aria-label": "Who is in the shot" }, cast.map((id) =>
        h("button", { type: "button", class: `chip${st.characters.includes(id) ? " on" : ""}`, "aria-pressed": String(st.characters.includes(id)),
          onclick: () => { st.characters = st.characters.includes(id) ? st.characters.filter((c) => c !== id) : [...st.characters, id]; draw(); } }, id)));
      const speakers = st.characters.length ? st.characters : cast;
      if (st.speaker && !speakers.includes(st.speaker)) st.speaker = "";
      parts.push(
        h("div", { class: "field" }, h("span", {}, "Who is in it"), who),
        field("What we see", h("textarea", { rows: "3", maxlength: 600, placeholder: "Marcus sets the two cups down on a table and walks out with his hood up", oninput: (e) => { st.sees = e.target.value; } }, st.sees),
          "The picture: who is where, doing what, with what look on their face. Use their names."),
        field("How it moves", h("textarea", { rows: "2", maxlength: 600, placeholder: "He puts the cups down, pulls his hood up and pushes through the crowd. The camera follows him.", oninput: (e) => { st.moves = e.target.value; } }, st.moves),
          "Optional. What happens during the clip, then one camera move."),
        h("div", { class: "form-pair" },
          field("Line said", h("input", { type: "text", maxlength: 120, placeholder: "leave empty for a silent shot", value: st.line, oninput: (e) => { st.line = e.target.value; } })),
          field("Said by", h("select", { onchange: (e) => { st.speaker = e.target.value; } },
            h("option", { value: "", selected: !st.speaker }, "nobody"), speakers.map((id) => h("option", { value: id, selected: st.speaker === id }, id))))),
        h("div", { class: "form-pair" },
          field("Framing", h("select", { onchange: (e) => { st.framing = e.target.value; } },
            [["", "Choose for me"], ["close", "Close, chest up"], ["medium", "Medium"], ["wide", "Wide"]].map(([v, t]) => h("option", { value: v, selected: st.framing === v }, t)))),
          canContinue ? h("label", { class: "check form-check" },
            h("input", { type: "checkbox", checked: st.same_place, onchange: (e) => { st.same_place = e.target.checked; } }),
            h("span", {}, `Same place and clothes as shot ${before.n}`)) : h("span", {})));
    } else if (st.kind === "texts") {
      parts.push(
        field("From", h("input", { type: "text", maxlength: 18, placeholder: "Jess", value: st.from, oninput: (e) => { st.from = e.target.value; } })),
        h("div", { class: "field" }, h("span", {}, "Messages"),
          st.messages.map((m, k) => h("input", { type: "text", maxlength: 60, placeholder: k ? "a second message (optional)" : "OMG TYLER JUST KISSED ME <3", value: m, "aria-label": `Message ${k + 1}`,
            oninput: (e) => { st.messages[k] = e.target.value; } })),
          h("span", { class: "field-note dim" }, "They arrive one at a time on the phone. Type <3 for a heart. This shot costs nothing.")));
    } else {
      parts.push(field("Card text", h("input", { type: "text", maxlength: 40, placeholder: "3 WEEKS LATER", value: st.text, oninput: (e) => { st.text = e.target.value; } }),
        "White words on black for a moment: a jump in time."));
    }
    body.replaceChildren(...parts);
  };
  okBtn.onclick = async () => {
    const shot = st.kind === "scene" ? { kind: "scene", characters: st.characters, sees: st.sees, moves: st.moves, line: st.line, speaker: st.line.trim() ? st.speaker : "", framing: st.framing || null, same_place: st.same_place }
      : st.kind === "texts" ? { kind: "texts", from: st.from, messages: st.messages.map((m) => m.trim()).filter(Boolean) }
      : { kind: "card", text: st.text };
    okBtn.disabled = true; err.classList.add("hidden");
    releaseMedia();
    try {
      const r = await api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/shots`, { after, shot });
      close();
      S.stamps[run.run_id] = Date.now();
      S.selected.clear(); S.afterSave = null; S.saveErrors = null; S.moved = null;
      S.added = { run: run.run_id, n: r.added, drawn: st.kind === "scene" };
      await loadRun(run.run_id, { keepDraft: false });
      const row = document.getElementById(`srow-${r.added}`);
      if (row) { row.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" }); row.classList.add("just-moved"); }
    } catch (e) {
      err.textContent = e.message; err.classList.remove("hidden"); okBtn.disabled = false;
    }
  };
  draw();
  root.replaceChildren(h("div", { class: "modal-back", onclick: (e) => e.target === e.currentTarget && close() },
    h("div", { class: "modal wide", role: "dialog", "aria-modal": "true", "aria-label": "Add a shot" },
      h("h2", {}, after ? `Add a shot after shot ${after}` : "Add a shot at the start"),
      h("p", {}, "Answer in plain words. VidGen writes the shot from this; you can still edit every detail of it afterwards."),
      body, err,
      h("div", { class: "actions" }, h("button", { class: "btn ghost", type: "button", onclick: close }, "Cancel"), okBtn))));
  const first = body.querySelector("textarea, input[type=text]"); if (first) first.focus();
}

// A shot's picture prompt as another app needs it: each {id} written out as the person it
// stands for, the format's look, and the shape.
function fullPicturePrompt(run, shot) {
  const who = Object.fromEntries(((run.script || {}).characters || []).map((c) => [c.id, c.description]));
  const text = (shot.image_prompt || "").replace(/\{([a-z0-9_]+)\}/gi, (m, id) => who[id] || id);
  const style = run.style && !text.startsWith(run.style) ? `\n\nStyle: ${run.style}.` : "";   // a ready-made script already starts with it
  return `${text}.${style}\n\nA tall vertical picture, 9:16.`.replace(/\.\./g, ".");
}

function draftChanged() {
  const out = new Set();
  if (!S.run || !S.run.script || !S.draft) return out;
  S.draft.shots.forEach((s, i) => {
    const o = S.run.script.shots[i] || {};
    for (const k of ["vo_line", "speaker", "caption", "card", "letter", "motion_prompt", "image_prompt", "same_scene", "sfx", "label", "app_screen", "app_still", "clip_start", "seconds", "speed"]) if ((s[k] ?? "") !== (o[k] ?? "")) out.add(s.n);
    if (JSON.stringify(s.stat ?? null) !== JSON.stringify(o.stat ?? null)) out.add(s.n);
    if (JSON.stringify(s.texts ?? null) !== JSON.stringify(o.texts ?? null)) out.add(s.n);
    if (JSON.stringify(s.captions ?? null) !== JSON.stringify(o.captions ?? null)) out.add(s.n);
  });
  // The names of the two sides belong to the whole video; a change counts on the first shot.
  if (S.draft.shots.length && sidesDiffer()) out.add(S.draft.shots[0].n);
  return out;
}

function sidesDiffer() {
  return JSON.stringify(S.draft.sides ?? null) !== JSON.stringify((S.run.script || {}).sides ?? null);
}

function scriptPanel(run, busy) {
  const changed = draftChanged();
  const speakers = run.script.characters.map((c) => c.id);
  const words = S.draft.shots.filter((s) => !s.montage).reduce((a, s) => a + (s.vo_line || "").split(/\s+/).filter(Boolean).length, 0);
  const update = (i, key, value, row) => {
    S.draft.shots[i][key] = value;
    if (key === "vo_line" && !value.trim()) S.draft.shots[i].speaker = "";
    const ch = draftChanged();
    row.classList.toggle("dirty", ch.has(S.draft.shots[i].n));
    saveBtn.disabled = busy || !ch.size;
    topSave.disabled = busy || !ch.size;
    discard.disabled = !ch.size;
    actions.classList.toggle("stuck", ch.size > 0);
    wc.textContent = `${S.draft.shots.filter((s) => !s.montage).reduce((a, s) => a + (s.vo_line || "").split(/\s+/).filter(Boolean).length, 0)} spoken words`;
  };
  // What the clip does and what the picture shows, tucked under each drawn shot.
  const lookEditor = (s, i, row) => {
    const o = run.script.shots[i] || {};
    const touched = (s.motion_prompt ?? "") !== (o.motion_prompt ?? "") || (s.image_prompt ?? "") !== (o.image_prompt ?? "")
      || (s.same_scene ?? "") !== (o.same_scene ?? "") || (s.sfx ?? "") !== (o.sfx ?? "")
      || JSON.stringify(s.stat ?? null) !== JSON.stringify(o.stat ?? null);
    // The rank and number drawn over a progress shot.
    const setStat = (key, value) => { S.draft.shots[i].stat = { ...S.draft.shots[i].stat, [key]: value }; update(i, "motion_prompt", S.draft.shots[i].motion_prompt, row); };
    const statEdit = s.stat && run.stats ? h("div", { class: "look-stat" },
      h("label", { class: "look-label" }, "Rank shown",
        h("input", { type: "text", value: s.stat.rank || "", "aria-label": `Shot ${s.n} rank`, placeholder: "GOLD II", title: `One of ${run.stats.ranks.join(", ")}, optionally with I, II or III`,
          oninput: (e) => setStat("rank", e.target.value.toUpperCase()) })),
      h("label", { class: "look-label" }, "Number",
        h("input", { type: "number", min: "0", step: "1", value: String(s.stat.value ?? 0), "aria-label": `Shot ${s.n} number`,
          oninput: (e) => setStat("value", Math.max(0, Math.round(Number(e.target.value) || 0))) })),
      h("label", { class: "look-label" }, "Counts",
        h("select", { "aria-label": `Shot ${s.n} unit`, onchange: (e) => setStat("unit", e.target.value) },
          run.stats.units.map((u) => h("option", { value: u, selected: s.stat.unit === u }, u))))) : null;
    // Offered on shots that have a drawn shot before them to continue (not the first, not a montage shot).
    const prev = S.draft.shots.slice(0, i).reverse().find((x) => !x.app_screen);
    const canContinue = !s.montage && prev && !prev.card && !prev.montage && (prev.image_prompt || "").trim();
    const sceneBox = canContinue ? h("label", { class: "look-check" },
      h("input", { type: "checkbox", checked: s.same_scene === true, "aria-label": `Shot ${s.n} continues the previous scene`,
        onchange: (e) => { if (e.target.checked) update(i, "same_scene", true, row); else { delete S.draft.shots[i].same_scene; update(i, "motion_prompt", S.draft.shots[i].motion_prompt, row); } } }),
      h("span", {}, "Same scene as the shot before: keep its place and clothes")) : null;
    // The sound on the shot's first frame (formats with sound effects only).
    const SOUNDS = [["", "Automatic"], ["none", "None"], ["whoosh", "Whoosh"], ["swish", "Swish (short whoosh)"],
      ["impact", "Impact (deep hit)"], ["pop", "Pop"], ["riser", "Riser (builds up to this shot)"]];
    const soundPick = run.sfx ? h("label", { class: "look-label look-sound" }, "Sound when this shot starts",
      h("select", { "aria-label": `Shot ${s.n} sound`,
        onchange: (e) => { if (e.target.value) update(i, "sfx", e.target.value, row); else { delete S.draft.shots[i].sfx; update(i, "motion_prompt", S.draft.shots[i].motion_prompt, row); } } },
        SOUNDS.map(([v, t]) => h("option", { value: v, selected: (s.sfx || "") === v }, t)))) : null;
    // Which part of the clip the cut uses (steps/assemble.py): where it starts, how long it stays up.
    const T = run.timing || { clip: 4, silent: 1.2, montage: 0.5 };
    const hasClip = s.animate || s.talk || (s.montage && run.animate_all) || (s.montage && s.animate);
    const ownLine = run.clip_sound && (s.vo_line || "").trim();
    const setTime = (key, value) => {
      const v = Number(value);
      if (!value || !(v > 0)) delete S.draft.shots[i][key]; else S.draft.shots[i][key] = Math.round(v * 100) / 100;
      update(i, "motion_prompt", S.draft.shots[i].motion_prompt, row);
    };
    const auto = s.montage ? T.montage : T.silent;
    const timing = hasClip ? h("div", { class: "look-timing" },
      h("div", { class: "look-timing-head" }, "Clip timing"),
      ownLine ? h("div", { class: "field-note" }, "This shot says its line from the clip, so it uses exactly the stretch where the line is said.")
      : h("div", { class: "look-stat" },
        h("label", { class: "look-label" }, "Start at (seconds into the clip)",
          h("input", { type: "number", min: "0", max: String(T.clip), step: "0.1", value: s.clip_start ? String(s.clip_start) : "",
            placeholder: "0, the start", "aria-label": `Shot ${s.n} clip start`, oninput: (e) => setTime("clip_start", e.target.value) })),
        h("label", { class: "look-label" }, (s.vo_line || "").trim() ? "On screen at least (seconds)" : "On screen for (seconds)",
          h("input", { type: "number", min: "0.3", max: "15", step: "0.1", value: s.seconds ? String(s.seconds) : "",
            placeholder: (s.vo_line || "").trim() ? "as long as its line" : `${auto}, automatic`, "aria-label": `Shot ${s.n} seconds on screen`,
            oninput: (e) => setTime("seconds", e.target.value) })),
        (s.vo_line || "").trim() || s.talk ? null : h("label", { class: "look-label" }, "Speed",
          h("select", { "aria-label": `Shot ${s.n} speed`, onchange: (e) => setTime("speed", e.target.value === "1" ? "" : e.target.value) },
            ...[["1", "Normal"], ["1.25", "1.25x, a bit busier"], ["1.5", "1.5x, sped up"], ["2", "2x, time-lapse"]].map(([v, t]) =>
              h("option", { value: v, selected: String(s.speed || 1) === v }, t))))),
      !ownLine && s.speed > 1 ? h("div", { class: "field-note" },
        `Sped up ${s.speed}x: the clip is made ${s.speed}x longer (up to 15 s) and played fast, so the shot keeps its length and packs in more action. Changing it needs a new clip for this shot.`) : null,
      ownLine ? null : h("div", { class: "field-note" },
        `The clip is ${T.clip} s long. Play it on the shot card to see when the action happens, then pick the stretch: start at 1.5 and stay 2.5 shows 1.5 to 4.0 s. Past the clip's end the last frame holds. Save, then assemble again; nothing is generated.`)) : null;
    const box = h("details", { class: "look", open: touched || S.lookOpen.has(s.n) },
      h("summary", {}, run.sfx ? "Picture, motion and sound" : "Picture and motion"),
      statEdit,
      sceneBox,
      timing,
      h("label", { class: "look-label" }, "Motion: what moves in the clip, and the camera",
        h("textarea", { rows: "3", "aria-label": `Shot ${s.n} motion`, placeholder: "the car drives forward and leaves the frame, camera holds on Marcus",
          oninput: (e) => update(i, "motion_prompt", e.target.value, row) }, s.motion_prompt || "")),
      h("label", { class: "look-label" }, "Picture: what the image shows",
        h("textarea", { rows: "5", "aria-label": `Shot ${s.n} picture`,
          oninput: (e) => update(i, "image_prompt", e.target.value, row) }, s.image_prompt || "")),
      soundPick);
    box.addEventListener("toggle", () => { if (box.open) S.lookOpen.add(s.n); else S.lookOpen.delete(s.n); });
    return box;
  };
  // The lines of text shown one after another over a silent shot (formats with timed captions).
  const linesEditor = (s, i, row) => {
    const list = () => (S.draft.shots[i].captions || (S.draft.shots[i].captions = []));
    const commit = () => { if (!list().length) delete S.draft.shots[i].captions; update(i, "motion_prompt", S.draft.shots[i].motion_prompt, row); };
    const setNum = (c, key, value) => { const v = Number(value); if (value === "" || !(v >= 0)) delete c[key]; else c[key] = Math.round(v * 100) / 100; commit(); };
    const box = h("div", { class: "cap-lines" });
    const draw = () => {
      const lines = S.draft.shots[i].captions || [];
      box.replaceChildren(
        h("div", { class: "look-timing-head" }, "Lines on screen"),
        lines.length ? h("div", { class: "cap-line cap-line-head", "aria-hidden": "true" }, h("span", {}, "At"), h("span", {}, "Text"), h("span", {}, "Until"), h("span", {}, "Height"), h("span", {})) : null,
        ...lines.map((c, k) => h("div", { class: "cap-line" },
          h("input", { type: "number", min: "0", max: "15", step: "0.1", value: c.at ?? "", placeholder: "auto", title: "Seconds into the shot when this line comes up",
            "aria-label": `Shot ${s.n} line ${k + 1}: seconds in`, oninput: (e) => setNum(c, "at", e.target.value) }),
          h("input", { type: "text", value: (c.text || "").replace(/\n/g, " / "), placeholder: "Same job.", "aria-label": `Shot ${s.n} line ${k + 1}: text`,
            oninput: (e) => { c.text = e.target.value.replace(/\s*\/\s*/g, "\n"); commit(); } }),
          h("input", { type: "number", min: "0", max: "15", step: "0.1", value: c.to ?? "", placeholder: "next", title: "Seconds into the shot when it goes. Empty: when the next line comes",
            "aria-label": `Shot ${s.n} line ${k + 1}: until`, oninput: (e) => setNum(c, "to", e.target.value) }),
          h("input", { type: "number", min: "0.04", max: "0.96", step: "0.01", value: c.y ?? "", placeholder: "usual", title: "How far down the screen: 0 is the top, 1 the bottom. Empty: the format's own place",
            "aria-label": `Shot ${s.n} line ${k + 1}: height on screen`, oninput: (e) => setNum(c, "y", e.target.value) }),
          h("button", { class: "cap-line-x", type: "button", title: "Remove this line", "aria-label": `Remove line ${k + 1} of shot ${s.n}`,
            onclick: () => { list().splice(k, 1); commit(); draw(); } }, icon("x", 12)))),
        h("button", { class: "link-btn", type: "button",
          onclick: () => { const L = list(); const last = L[L.length - 1]; L.push(last && last.at !== undefined ? { text: "", at: Math.round((last.at + 1.5) * 10) / 10 } : { text: "" }); commit(); draw(); } },
          lines.length ? "Add a line" : "Add lines of text on screen"),
        lines.length ? h("div", { class: "field-note" }, "Each line comes up at its time and stays until the next one. A / in the text starts a new line. Save, then assemble again: nothing is generated.") : null);
    };
    draw();
    return box;
  };
  // Shots can be added and removed in the image pipeline's scripts (not a song or a letter, whose lines hang together).
  const canEditShots = run.engine !== "claude_code" && !run.song;
  const addHere = (after) => !canEditShots ? null : h("button", { type: "button", class: "add-between", disabled: busy || changed.size > 0,
    title: busy ? "Wait for the running job to finish" : changed.size ? "Save or discard your changes first" : "",
    "aria-label": after ? `Add a shot after shot ${after}` : "Add a shot at the start", onclick: () => addShotDialog(run, after) },
    h("span", { class: "add-between-pill" }, icon("plus", 13), "Add a shot here"));
  const rows = S.draft.shots.map((s, i) => {
    const row = h("div", { class: `srow${changed.has(s.n) ? " dirty" : ""}`, id: `srow-${s.n}` });
    const fields = h("div", { class: "fields" });
    if (s.card) {
      fields.append(h("span", { class: "kind" }, "time card"),
        h("input", { type: "text", value: s.card, "aria-label": `Shot ${s.n} card text`, oninput: (e) => update(i, "card", e.target.value, row) }));
    } else if (s.texts) {
      // Text messages on the phone: who they are from, and each message. Drawn by the tool, so
      // changing them is free; only Assemble has to run again.
      const setTexts = (fn) => { const cur = S.draft.shots[i].texts; const t = { from: cur.from, messages: [...cur.messages] }; fn(t); update(i, "texts", t, row); };
      fields.append(h("span", { class: "kind" }, "text messages"),
        h("label", { class: "look-label" }, "From",
          h("input", { type: "text", value: s.texts.from, maxlength: 18, "aria-label": `Shot ${s.n}: who the messages are from`, oninput: (e) => setTexts((t) => { t.from = e.target.value; }) })),
        ...s.texts.messages.map((m, k) => h("input", { type: "text", value: m, maxlength: 60, "aria-label": `Shot ${s.n} message ${k + 1}`,
          oninput: (e) => setTexts((t) => { t.messages[k] = e.target.value; }) })),
        h("span", { class: "ro" }, "Each message arrives in turn. Type <3 for a heart. Saving is free; assemble again to see it."));
    } else if (s.app_screen) {
      const scr = screenFor(s.app_screen);
      fields.append(h("span", { class: "kind" }, "app screen"),
        h("div", { class: "screen-row" },
          h("span", { class: "screen-text" }, h("b", {}, screenTitle(s.app_screen)), scr && scr.shows ? h("span", { class: "ro" }, scr.shows) : null),
          h("button", { class: "btn small", type: "button", disabled: busy, onclick: async () => {
            const r = await screenPicker({ title: `Shot ${s.n}: which app screen?`, text: "Swapping the screen is free. Assemble again to see it in the video.",
              max: 1, selected: [s.app_screen] });
            if (r && r[0] && r[0] !== s.app_screen) { S.draft.shots[i].app_screen = r[0]; delete S.draft.shots[i].app_still; renderMain(); }
          } }, icon("phone", 14), "Change screen")));
      if (scr && scr.clip_url) {
        fields.append(h("label", { class: "look-check" },
          h("input", { type: "checkbox", checked: s.app_still !== true, "aria-label": `Shot ${s.n} plays the recording`,
            onchange: (e) => { if (e.target.checked) delete S.draft.shots[i].app_still; else S.draft.shots[i].app_still = true; renderMain(); } }),
          h("span", {}, `Play the recording (${Math.round(scr.seconds)} seconds). Untick to show it as a still picture.`)));
      }
      // A line said over the phone (formats that allow it): the speaker and the words can be changed.
      if (((run.script.shots[i] || {}).vo_line || "").trim()) {
        fields.append(h("div", { class: "pair" },
          h("select", { "aria-label": `Shot ${s.n} speaker`, onchange: (e) => update(i, "speaker", e.target.value, row) },
            speakers.map((id) => h("option", { value: id, selected: s.speaker === id }, id)))),
          h("textarea", { rows: "2", "aria-label": `Shot ${s.n} dialogue`, oninput: (e) => update(i, "vo_line", e.target.value, row) }, s.vo_line || ""));
      }
    } else if (s.montage || s.flash) {
      fields.append(h("span", { class: "kind" }, s.flash ? "flash" : "montage"), h("span", { class: "ro" }, s.flash ? "a flash, silent" : "silent, no caption"));
      if ((s.image_prompt || "").trim()) fields.append(lookEditor(s, i, row));
    } else {
      const sp = h("select", { "aria-label": `Shot ${s.n} speaker`, onchange: (e) => update(i, "speaker", e.target.value, row) },
        h("option", { value: "", selected: !s.speaker }, "— silent —"),
        speakers.map((id) => h("option", { value: id, selected: s.speaker === id }, id)));
      fields.append(...[
        h("div", { class: "pair" }, sp,
          h("input", { type: "text", value: s.caption || "", placeholder: "caption", "aria-label": `Shot ${s.n} caption`,
            oninput: (e) => update(i, "caption", e.target.value, row) })),
        s.letter !== undefined ? h("textarea", { rows: "2", class: "letter-field", placeholder: "the letter's line", "aria-label": `Shot ${s.n} letter`,
          oninput: (e) => update(i, "letter", e.target.value, row) }, s.letter || "") : null,
        h("textarea", { rows: "2", placeholder: run.song ? "lyric line" : "no dialogue", "aria-label": `Shot ${s.n} ${run.song ? "lyric" : "dialogue"}`,
          oninput: (e) => update(i, "vo_line", e.target.value, row) }, s.vo_line || "")].filter(Boolean));
      if (run.timed_captions) fields.append(linesEditor(s, i, row));
      if ((s.image_prompt || "").trim()) fields.append(lookEditor(s, i, row));
    }
    const meta = run.shots.find((x) => x.n === s.n);
    const shown = s.app_screen ? screenFor(s.app_screen) : null;
    const pic = shown && shown.url ? h("img", { class: "srow-thumb", src: shown.url, alt: "", loading: "lazy" })
      : meta && meta.image
      ? h("img", { class: "srow-thumb", src: bust(meta.image, run.run_id), alt: "", loading: "lazy" })
      : h("div", { class: "srow-thumb none" }, s.card ? "card" : s.app_screen ? "app" : s.texts ? "texts" : "no picture");
    // Move the shot one place earlier or later. Its picture, clip and voice go with it.
    const last = S.draft.shots.length;
    const why = busy ? "Wait for the running job to finish" : changed.size ? "Save or discard your changes first" : "";
    const mover = h("div", { class: "srow-move" },
      h("button", { type: "button", class: "icon-btn", disabled: busy || changed.size > 0 || s.n === 1, "aria-label": `Move shot ${s.n} earlier`,
        title: why || (s.n === 1 ? "Already first" : "Move earlier"), onclick: () => moveShot(run, s.n, s.n - 1) }, icon("chevron-up", 15)),
      h("button", { type: "button", class: "icon-btn", disabled: busy || changed.size > 0 || s.n === last, "aria-label": `Move shot ${s.n} later`,
        title: why || (s.n === last ? "Already last" : "Move later"), onclick: () => moveShot(run, s.n, s.n + 1) }, icon("chevron-down", 15)),
      canEditShots ? h("button", { type: "button", class: "icon-btn srow-remove", disabled: busy || changed.size > 0, "aria-label": `Remove shot ${s.n}`,
        title: why || "Remove this shot", onclick: () => removeShot(run, s) }, icon("trash", 14)) : null);
    row.append(h("div", { class: "srow-side" }, h("span", { class: "num" }, `#${s.n}`), pic, mover), fields);
    return [row, addHere(s.n)];
  }).flat();
  rows.unshift(addHere(0));
  if (run.sides) {
    // The two halves' names, on screen for the whole video (script "sides").
    const sides = S.draft.sides || (S.draft.sides = { left: "", right: "" });
    const side = (key, label) => h("label", { class: "look-label" }, label,
      h("input", { type: "text", maxlength: "22", value: sides[key] || "", "aria-label": `${label} side name`,
        oninput: (e) => { S.draft.sides = { ...S.draft.sides, [key]: e.target.value.toUpperCase() }; e.target.value = S.draft.sides[key]; update(0, "motion_prompt", S.draft.shots[0].motion_prompt, document.getElementById(`srow-${S.draft.shots[0].n}`) || e.target); } }));
    rows.unshift(h("div", { class: "srow sides-row" }, h("div", { class: "srow-side" }, h("span", { class: "num" }, "Sides")),
      h("div", { class: "fields" }, h("div", { class: "look-stat" }, side("left", "Left"), side("right", "Right")),
        h("div", { class: "field-note" }, "The names over the two halves of the picture, from the first frame to the last. Up to 4 words each. Save, then assemble again: nothing is generated."))));
  }
  const saveBtn = h("button", { class: "btn primary small", disabled: busy || !changed.size, onclick: () => saveScript(run) }, "Save script");
  const discard = h("button", { class: "btn ghost small", disabled: !changed.size,
    onclick: () => { S.draft = structuredClone(run.script); S.saveErrors = null; renderMain(); } }, "Discard");
  const wc = h("span", { class: "word-count" }, `${words} spoken words`);
  const topSave = h("button", { class: "btn primary small", disabled: busy || !changed.size, onclick: () => saveScript(run) }, "Save");
  const panel = h("section", { "aria-label": "Script" },
    h("div", { class: "panel-title" }, h("span", {}, "Script"), topSave),
    h("p", { class: "script-help" }, `Change any line, speaker or caption, then save. After saving, VidGen offers to redo just the parts that changed. To change what a shot shows or how it moves, open \u201c${run.sfx ? "Picture, motion and sound" : "Picture and motion"}\u201d under it.`));
  if (S.added && S.added.run === run.run_id) {
    const sel = () => { S.selected = new Set([S.added.n]); S.added = null; S.runTab[run.run_id] = "shots"; renderMain(); };
    panel.append(h("div", { class: "notice info" }, `Shot ${S.added.n} was added. `,
      S.added.drawn ? "It has no picture yet: " : "It needs nothing generated. Assemble again to see it in the video. ",
      S.added.drawn ? h("button", { class: "btn small", disabled: busy, onclick: () => { const n = S.added.n; S.added = null; runStep(run, "images", [n]); } }, "Make its picture") : null,
      S.added.drawn ? h("button", { class: "btn small ghost", onclick: sel }, "Show it in Shots") : null));
  }
  if (S.moved && S.moved.run === run.run_id) {
    const made = run.steps.assemble && run.steps.assemble.status === "done";
    panel.append(h("div", { class: "notice" }, `Shot ${S.moved.from} is now shot ${S.moved.to}. Its picture, clip and voice moved with it; nothing was generated. `,
      made ? h("button", { class: "btn small", disabled: busy, onclick: () => { S.moved = null; runStep(run, "assemble"); } }, "Assemble again to see it") : null));
  }
  if (S.afterSave && S.afterSave.run === run.run_id && (S.afterSave.sound || []).length) {
    const ns = S.afterSave.sound;
    panel.append(h("div", { class: "notice" }, `Saved. The sound changed on ${ns.length === 1 ? "shot" : "shots"} ${ns.join(", ")}. `,
      h("button", { class: "btn small", disabled: busy, onclick: () => { S.afterSave.sound = []; runStep(run, "assemble"); } }, "Assemble again to hear it")));
  }
  if (S.afterSave && S.afterSave.run === run.run_id && (S.afterSave.screen || []).length) {
    const ns = S.afterSave.screen;
    panel.append(h("div", { class: "notice" }, `Saved. The app screen changed on ${ns.length === 1 ? "shot" : "shots"} ${ns.join(", ")}. `,
      h("button", { class: "btn small", disabled: busy, onclick: () => { S.afterSave.screen = []; runStep(run, "assemble"); } }, "Assemble again to see it")));
  }
  if (S.afterSave && S.afterSave.run === run.run_id && (S.afterSave.overlay || []).length) {
    const ns = S.afterSave.overlay;
    panel.append(h("div", { class: "notice" }, `Saved. The on-screen rank, number, label or clip timing changed on ${ns.length === 1 ? "shot" : "shots"} ${ns.join(", ")}. `,
      h("button", { class: "btn small", disabled: busy, onclick: () => { S.afterSave.overlay = []; runStep(run, "assemble"); } }, "Assemble again to see it")));
  }
  if (S.afterSave && S.afterSave.run === run.run_id && S.afterSave.voice.length) {
    const ns = S.afterSave.voice;
    // With clip sound the line is said inside the clip, so a new line needs a new clip (its
    // words are then read from it); a shot with no clip still gets its voice redone.
    const inClip = run.clip_sound ? ns.filter((n) => run.shots.some((x) => x.n === n && x.clip)) : [];
    const rest = ns.filter((n) => !inClip.includes(n));
    panel.append(h("div", { class: "notice" }, `Saved. Lines changed on ${ns.length === 1 ? "shot" : "shots"} ${ns.join(", ")}. `,
      inClip.length ? `${inClip.length === 1 ? "Its clip says" : "Their clips say"} the old line, so ${inClip.length === 1 ? "it needs" : "they need"} a new clip. ` : null,
      inClip.length ? h("button", { class: "btn small", disabled: busy,
        onclick: () => { S.afterSave.voice = rest; runStep(run, "video", inClip); } }, inClip.length === 1 ? "Redo its clip" : "Redo their clips") : null,
      rest.length ? h("button", { class: "btn small", disabled: busy, onclick: () => { S.afterSave.voice = inClip; runStep(run, "voice", rest); } },
        inClip.length ? `Redo voice for ${rest.join(", ")}` : "Redo voice for them") : null));
  }
  if (S.afterSave && S.afterSave.run === run.run_id && (S.afterSave.images || []).length) {
    const ns = S.afterSave.images;
    panel.append(h("div", { class: "notice" }, `Saved. The picture changed on ${ns.length === 1 ? "shot" : "shots"} ${ns.join(", ")}. `,
      h("button", { class: "btn small", disabled: busy, onclick: () => { S.afterSave.video = [...new Set([...(S.afterSave.video || []), ...ns])].sort((a, b) => a - b); S.afterSave.images = []; runStep(run, "images", ns); } }, "Redo the images"),
      h("div", { class: "field-note" }, "Their clips are made from the old images, so redo the video for them afterwards.")));
  }
  if (S.afterSave && S.afterSave.run === run.run_id && (S.afterSave.video || []).length && !(S.afterSave.images || []).length) {
    const ns = S.afterSave.video;
    panel.append(h("div", { class: "notice" }, `${ns.length === 1 ? "Shot" : "Shots"} ${ns.join(", ")}: the clip no longer matches the script. `,
      h("button", { class: "btn small", disabled: busy, onclick: () => { S.afterSave.video = []; runStep(run, "video", ns); } }, "Redo the video for them")));
  }
  if (S.saveErrors) {
    panel.append(h("div", { class: "notice bad errors" }, h("b", {}, "Not saved: the script does not pass validation"),
      h("ul", {}, S.saveErrors.map((e) => h("li", {}, e)))));
  }
  const actions = h("div", { class: `script-actions${changed.size ? " stuck" : ""}` }, saveBtn, discard, wc);
  panel.append(h("div", { class: "script-list" }, rows), actions);
  return panel;
}

async function saveScript(run) {
  const changed = [...draftChanged()];
  const voice = changed.filter((n) => {
    const a = S.draft.shots.find((s) => s.n === n), b = run.script.shots.find((s) => s.n === n) || {};
    return (a.vo_line || "") !== (b.vo_line || "") && (a.vo_line || "").trim() || (a.speaker !== b.speaker && (a.vo_line || "").trim());
  });
  const differs = (key) => changed.filter((n) => {
    const a = S.draft.shots.find((s) => s.n === n), b = run.script.shots.find((s) => s.n === n) || {};
    return (a[key] || "").trim() !== (b[key] || "").trim();
  });
  const sceneChanged = changed.filter((n) => {
    const a = S.draft.shots.find((s) => s.n === n), b = run.script.shots.find((s) => s.n === n) || {};
    return (a.same_scene === true) !== (b.same_scene === true);
  });
  const images = [...new Set([...differs("image_prompt"), ...sceneChanged])].sort((a, b) => a - b);
  const sound = differs("sfx");
  const overlay = changed.filter((n) => {
    const a = S.draft.shots.find((s) => s.n === n), b = run.script.shots.find((s) => s.n === n) || {};
    return JSON.stringify(a.stat ?? null) !== JSON.stringify(b.stat ?? null) || (a.label || "") !== (b.label || "")
      || (a.clip_start || 0) !== (b.clip_start || 0) || (a.seconds || 0) !== (b.seconds || 0)
      || JSON.stringify(a.captions ?? null) !== JSON.stringify(b.captions ?? null)
      || (n === S.draft.shots[0].n && sidesDiffer());
  });
  const screen = [...new Set([...differs("app_screen"), ...changed.filter((n) => {
    const a = S.draft.shots.find((s) => s.n === n), b = run.script.shots.find((s) => s.n === n) || {};
    return (a.app_still === true) !== (b.app_still === true);
  })])].sort((a, b) => a - b);
  const clipped = new Set(run.shots.filter((s) => s.shot.animate || s.shot.talk).map((s) => s.n));
  const video = [...new Set([...differs("motion_prompt"), ...changed.filter((n) => (S.draft.shots.find((s) => s.n === n).speed || 1) !== ((run.script.shots.find((s) => s.n === n) || {}).speed || 1))])].filter((n) => clipped.has(n) && !images.includes(n));
  try {
    await api("PUT", `/api/runs/${encodeURIComponent(run.run_id)}/script`, S.draft);
    S.saveErrors = null;
    S.afterSave = { run: run.run_id, voice, images, sound, overlay, screen, video: [...video, ...images.filter((n) => clipped.has(n))].sort((a, b) => a - b) };
    toast("Script saved", "ok");
    await loadRun(run.run_id, { keepDraft: false });
  } catch (e) {
    S.saveErrors = (e.detail && e.detail.errors ? e.detail.errors : [e.message])
      .map((m) => m.replace(/shots\[(\d+)\]/g, (_, i) => `shot #${Number(i) + 1}`)
        .replace(/characters\[(\d+)\]/g, (_, i) => `character ${Number(i) + 1}`));
    renderMain();
  }
}

// ------------------------------------------------------------ characters
function renderChars() {
  const cards = S.chars.map((c) => h("a", { class: "ccard", href: `#/characters/${encodeURIComponent(c.id)}`, title: c.description },
    h("div", { class: "ccard-img" }, c.image ? h("img", { src: c.image, alt: "", loading: "lazy" })
      : h("span", { class: "ccard-none" }, c.name.slice(0, 1).toUpperCase()),
      c.keep_as_is ? h("span", { class: "fcard-tag" }, "As is") : null),
    h("div", { class: "ccard-body" }, h("div", { class: "fcard-title" }, c.name),
      c.role ? h("div", { class: "ccard-role" }, c.role) : null,
      h("div", { class: "fcard-desc" }, c.description))));
  $("#main").replaceChildren(h("div", { class: "view studio" },
    h("div", { class: "studio-head" },
      h("div", {}, h("h1", {}, "Characters"),
        h("p", { class: "lede" }, "Make a character once, then cast it in any format: it can take over a format's role or join the story.")),
      h("span", { class: "muted", style: "font-size:12px" }, plural(S.chars.length, "character"))),
    h("div", { class: "cgrid" },
      h("a", { class: "ccard new", href: "#/characters/new" },
        h("div", { class: "ccard-img" }, h("span", { class: "ccard-plus" }, "+")),
        h("div", { class: "ccard-body" }, h("div", { class: "fcard-title" }, "New character"),
          h("div", { class: "fcard-desc" }, "Describe one and draw it, or upload a picture."))),
      cards)));
}

function readFile(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result); r.onerror = () => reject(r.error);
    r.readAsDataURL(file);
  });
}

function renderCharEditor(cid) {
  const isNew = cid === "new";
  const c = isNew ? null : S.chars.find((x) => x.id === cid);
  if (!isNew && !c) {
    $("#main").replaceChildren(h("div", { class: "empty" }, S.charsLoaded ? `No character "${cid}". ` : "Loading…",
      h("a", { href: "#/characters", class: "muted" }, "Back to Characters")));
    return;
  }
  const st = { upload: null, uploadName: "", drawFormat: (c && c.drawn_in) || (S.formats.find((f) => f.default) || {}).name || "pixar_arc" };
  const name = h("input", { type: "text", maxlength: "60", value: c ? c.name : "", placeholder: "Dana", id: "c-name" });
  const desc = h("textarea", { rows: "4", maxlength: "400", id: "c-desc",
    placeholder: "a 30 year old woman with short black hair, warm brown skin, freckles, a slim build" }, c ? c.description : "");
  const role = h("input", { type: "text", maxlength: "80", value: c ? c.role : "", placeholder: "the hero (optional)" });
  const voice = h("input", { type: "text", maxlength: "64", value: c ? c.voice_id : "", placeholder: "ElevenLabs voice id (optional)" });
  const voiceBox = h("div", { class: "voice-pick" });
  const drawVoice = () => {
    if (!S.voices || !S.voices.length) { voiceBox.replaceChildren(voice); return; }
    const play = h("button", { class: "icon-btn", type: "button", title: "Hear this voice", "aria-label": "Hear this voice",
      onclick: (e) => voice.value && playPreview(voice.value, e.currentTarget) }, "▶");
    voiceBox.replaceChildren(voiceSelect(voice.value, (id) => { voice.value = id; }, { label: "Voice", emptyLabel: "No voice of their own" }), play);
  };
  drawVoice();
  if (S.voices === null) loadVoices().then(drawVoice);
  const asIs = h("input", { type: "checkbox", checked: !!(c && c.keep_as_is) });
  const errBox = h("div");
  const preview = h("div", { class: "char-preview" });
  const drawPreview = () => {
    const src = st.upload || (c && c.image);
    preview.replaceChildren(src ? h("img", { src, alt: "" }) : h("div", { class: "char-preview-none" },
      h("span", {}, (name.value || "?").slice(0, 1).toUpperCase()), h("p", {}, "No picture yet. Upload one, or draw it from the description.")));
    if (st.upload) preview.append(h("span", { class: "example-tag" }, "Not saved yet"));
  };
  name.addEventListener("input", () => { if (!st.upload && !(c && c.image)) drawPreview(); });

  const file = h("input", { type: "file", accept: "image/png,image/jpeg,image/webp", class: "hidden",
    onchange: async (e) => {
      const fl = e.target.files[0]; if (!fl) return;
      if (fl.size > 15 * 1024 * 1024) { toast("That picture is over 15 MB.", "bad"); return; }
      st.upload = await readFile(fl); st.uploadName = fl.name; drawPreview();
    } });
  const body = () => ({ name: name.value, description: desc.value, role: role.value, voice_id: voice.value,
    keep_as_is: asIs.checked, image: st.upload });

  async function save(quiet) {
    try {
      const saved = isNew ? await api("POST", "/api/characters", body())
        : await api("PUT", `/api/characters/${encodeURIComponent(cid)}`, body());
      await loadChars();
      if (!quiet) toast(`Saved ${saved.name}`, "ok");
      st.upload = null;
      if (isNew) location.hash = `#/characters/${encodeURIComponent(saved.id)}`; else renderCharEditor(cid);
      return saved;
    } catch (e) {
      errBox.replaceChildren(h("div", { class: "notice bad" }, e.message));
      return null;
    }
  }
  const saveBtn = h("button", { class: "btn primary", type: "button", onclick: () => save(false) }, isNew ? "Create character" : "Save");

  const describeBtn = h("button", { class: "btn small", type: "button", onclick: async () => {
    if (!st.upload && !(c && c.image)) { toast("Upload a picture first.", "bad"); return; }
    const ok = await confirmDialog({ title: "Describe this picture?", ok: "Describe",
      text: "Claude looks at the picture and writes a one-sentence description of who it is (face, hair, skin, build). One short API call, about a cent." });
    if (!ok) return;
    describeBtn.disabled = true; describeBtn.textContent = "Looking…";
    try {
      const r = await api("POST", "/api/characters/describe", st.upload ? { image: st.upload } : { character: cid });
      desc.value = r.description; toast("Description written. Edit it if anything is off.", "ok");
    } catch (e) { toast(e.message, "bad"); }
    describeBtn.disabled = false; describeBtn.textContent = "Describe from picture";
  } }, "Describe from picture");

  const fmtSel = h("select", { "aria-label": "Style to draw in", onchange: (e) => { st.drawFormat = e.target.value; } },
    S.formats.filter((f) => !f.error).map((f) => h("option", { value: f.name, selected: f.name === st.drawFormat }, formatTitle(f))));
  const drawBtn = h("button", { class: "btn small", type: "button", onclick: async () => {
    if (!desc.value.trim() || !name.value.trim()) { toast("Give the character a name and a description first.", "bad"); return; }
    const f = S.formats.find((x) => x.name === st.drawFormat);
    const ok = await confirmDialog({ title: `Draw ${name.value.trim()}?`, ok: "Draw",
      rows: [[`1 image in the ${formatTitle(f)} style (${providerFor("images", "")})`, imageCost(1, "")]], total: imageCost(1, ""),
      text: "Draws a reference sheet from the description. It replaces the current picture. In other formats VidGen redraws it in that format's style." });
    if (!ok) return;
    const saved = await save(true);
    if (!saved) return;
    await submit(api("POST", `/api/characters/${encodeURIComponent(saved.id)}/draw`, { format: st.drawFormat }), `draw ${saved.name}`);
  } }, "Draw it");

  const del = !isNew ? h("button", { class: "btn ghost small danger", type: "button", onclick: async () => {
    const ok = await confirmDialog({ title: `Delete ${c.name}?`, ok: "Delete",
      text: "Removes the character and its picture from your library. Runs that already used it keep their copies." });
    if (!ok) return;
    try { await api("DELETE", `/api/characters/${encodeURIComponent(cid)}`); await loadChars(); toast(`Deleted ${c.name}`, "ok"); location.hash = "#/characters"; }
    catch (e) { toast(e.message, "bad"); }
  } }, "Delete") : null;

  const field = (label, el, note) => h("label", { class: "field" }, h("span", {}, label), el, note ? h("div", { class: "field-note" }, note) : null);
  const drawing = S.jobs.some((j) => j.action === "draw_character" && ACTIVE.has(j.status) && j.params.character === cid);
  $("#main").replaceChildren(h("div", { class: "view create" },
    h("a", { class: "back-link", href: "#/characters" }, icon("chevron-left", 14), "Characters"),
    h("h1", {}, isNew ? "New character" : c.name),
    h("p", { class: "lede" }, "The description is what every shot's prompt says about them, word for word. The picture keeps their look the same from shot to shot."),
    h("div", { class: "create-grid" },
      h("div", { class: "create-left" },
        h("section", { class: "card-sec stack" },
          field("Name", name),
          h("div", { class: "field" }, h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Description"), describeBtn), desc,
            h("div", { class: "field-note" }, "Who they are, not what they wear: age, face, hair, skin, build, one distinctive feature.")),
          field("Usual role", role, "Used when you add them to a story. When they replace a format's character they take that role."),
          h("div", { class: "field" }, h("span", {}, "Voice"), voiceBox,
            h("div", { class: "field-note" }, "Speaks their lines. None: the voice of the character they replace, or one cast for the video."))),
        h("section", { class: "card-sec" },
          h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Picture")),
          h("div", { class: "pic-actions" },
            h("button", { class: "btn small", type: "button", onclick: () => file.click() }, (c && c.image) || st.upload ? "Upload a different picture" : "Upload a picture"), file),
          h("div", { class: "pic-actions" }, h("span", { class: "muted" }, "or draw it in"), fmtSel, drawBtn),
          h("label", { class: "check", style: "margin-top:10px" }, asIs, "Use my picture exactly as it is"),
          h("div", { class: "field-note" }, "Off: VidGen redraws the picture as a reference sheet in each format's style the first time it is used there (one image each). On: the picture itself is the reference, e.g. a sheet you already made.")),
        errBox,
        h("div", { class: "form-actions" }, saveBtn, del)),
      h("section", { class: "create-right" }, h("div", { class: "sec-label" }, "Picture"),
        h("div", { class: "example-wrap" }, preview,
          drawing ? h("p", { class: "example-note" }, h("span", { class: "spin" }), "  Drawing… this takes about half a minute.") : null,
          c && c.source ? h("p", { class: "example-note" }, c.source === "generated" ? `Drawn in the ${c.drawn_in || ""} style.` : "Uploaded picture.") : null)))));
  drawPreview();
  if (isNew) name.focus();
}

// ------------------------------------------------- Claude Code engine run
function storyChanged() {
  if (!S.run || !S.run.story || !S.storyDraft || S.storyFor !== S.run.run_id) return false;
  return JSON.stringify(S.storyDraft.beats) !== JSON.stringify(S.run.story.beats);
}

// "t4.2.jpg" (a moment of the three.js render) -> "4.2s"; "b03_final_t0.4.jpg" (a Blender
// preview) -> "beat 3 · final".
function stillLabel(name) {
  const m = /^b(\d+)_([a-z]+)/.exec(name);
  if (m) return `beat ${Number(m[1])} · ${m[2]}`;
  return `${Number(name.replace(/^t/, "").replace(/\.jpg$/, "")) || 0}s`;
}

function renderCodeRun() {
  const run = S.run;
  const busy = runBusy(run.run_id);
  const active = S.jobs.find((j) => j.run_id === run.run_id && ACTIVE.has(j.status));
  const has = (k) => run.steps[k].status === "done";
  const order = Object.keys(run.steps);              // HyperFrames runs the voice before the scenes
  const next = !run.story ? "story" : order.find((k) => k !== "story" && !has(k)) || null;
  const stepBtns = [];
  order.forEach((step, i) => {
    const st = run.steps[step];
    if (i) stepBtns.push(h("span", { class: `step-arrow${st.status === "done" ? " done" : ""}` }));
    stepBtns.push(h("button", { class: `step-btn ${st.status}${step === next ? " next" : ""}`,
      disabled: busy || (step !== "story" && !run.story),
      title: CODE_STEP_HELP[step], onclick: () => runCodeStep(run, step) },
      h("span", { class: "step-num" }, st.status === "done" ? icon("check", 12) : String(i + 1)),
      h("span", { class: "step-name" }, CODE_STEP_NAME[step]),
      st.note && st.note !== "claude" && st.note !== "voiced" ? h("span", { class: "count" }, st.note) : null));
  });
  const finalSrc = run.final_video ? bust(run.final_video, run.run_id) : null;
  const cta = !run.story
    ? h("button", { class: "btn primary cta", disabled: busy, onclick: () => runCodeStep(run, "story") }, h("span", {}, "Write the story"), icon("arrow-right"))
    : next ? h("button", { class: "btn primary cta", disabled: busy, onclick: () => runCodeRest(run, next) },
      h("span", {}, next === order[1] ? (next === "voice" ? "Voice, scenes and render" : "Code the scenes and render") : `Continue from ${CODE_STEP_NAME[next].toLowerCase()}`), icon("arrow-right"))
    : finalSrc ? h("a", { class: "btn primary cta", href: finalSrc, download: `${run.run_id}.mp4` }, icon("download"), h("span", {}, "Download video")) : null;
  const head = h("header", { class: "run-head" },
    h("div", { class: "run-top" },
      h("h1", { class: "run-title", title: run.premise || "" }, run.premise || run.run_id),
      cta),
    h("div", { class: "run-sub" },
      h("span", { class: "pill" }, formatName(run.format)),
      h("span", { class: "eng-pill" }, "Claude Code engine"),
      h("span", { class: "cost", title: run.cost.rows.map((r) => `${r.item}: ${usd(r.usd)}`).join("\n") }, `est. ${usd(run.cost.total)}`),
      h("span", { class: "dim" }, when(run.created_at)),
      busy ? h("span", { class: "busy-note" }, h("span", { class: `dot ${active.status}` }),
        `${active.action}${active.params.step ? ` ${active.params.step}` : ""} ${active.status}…`) : null),
    h("div", { class: "steps" }, stepBtns));

  const left = h("div", { class: "shots-col" });
  if (run.cast && run.cast.length) {
    left.append(h("div", { class: "panel-title" }, "Your characters in this run"),
      h("div", { class: "chars" }, run.cast.map((c) => h("div", { class: "char" },
        h("div", { class: "face", style: c.image ? `background-image:url("${c.image}")` : "" }, c.image ? "" : c.name.slice(0, 1)),
        c.name, c.replaced ? h("div", { class: "dim" }, `as ${c.replaced}`) : null))));
  }
  left.append(h("div", { class: "panel-title" }, `Stills${run.stills.length ? ` · ${run.stills.length}` : ""}`));
  left.append(run.stills.length ? h("div", { class: "grid" }, run.stills.map((p) =>
    h("a", { class: "shot", href: bust(p.url, run.run_id), target: "_blank", rel: "noopener", title: p.name },
      h("div", { class: "thumb" }, h("img", { src: bust(p.url, run.run_id), alt: p.name, loading: "lazy" }),
        h("div", { class: "badges" }, h("span", { class: "badge n" }, stillLabel(p.name)))))))
    : h("div", { class: "player-empty wide" }, run.story ? "Claude Code saves stills here while it codes the scenes." : "Write the story first."));
  if (run.story_notes) {
    left.append(h("details", { class: "card-sec notes" }, h("summary", {}, h("span", { class: "sec-label" }, "Claude's notes (story.md)"), h("span", { class: "muted" }, "Show")),
      h("pre", {}, run.story_notes)));
  }

  const final = h("section", { class: "side-card", "aria-label": "Final video" }, h("div", { class: "panel-title" }, "Final video"));
  if (run.final_video) {
    const src = bust(run.final_video, run.run_id);
    final.append(h("video", { class: "player", controls: true, playsinline: true, preload: "metadata", src }),
      h("div", { class: "final-actions" },
        h("a", { class: "btn small", href: src, download: `${run.run_id}.mp4` }, icon("download", 14), "Download"),
        h("a", { class: "btn small ghost", href: src, target: "_blank", rel: "noopener" }, "Open"),
        h("button", { class: "btn small ghost", onclick: () => setFormatMedia(run, "example"),
          title: "Show this video on the format's page as its example" }, "Use as example")));
  } else {
    final.append(h("div", { class: "player-empty" }, run.story ? "Not rendered yet. It appears here after the render step." : "No video yet."));
  }
  if (run.voice) final.append(h("audio", { class: "voice-player", controls: true, preload: "none", src: bust(run.voice, run.run_id) }));
  const side = h("aside", { class: "side-col" }, final);
  if (run.story) side.append(storyPanel(run, busy));
  if (run.story && captionStyles().length) side.append(h("section", { class: "side-card" }, captionsPanel(run, busy)));
  if (run.story && run.music) side.append(h("section", { class: "side-card" }, musicPanel(run, busy)));
  if (run.cost.rows.length) {
    side.append(h("section", { class: "side-card", "aria-label": "Cost" }, h("div", { class: "panel-title" }, "Cost so far"),
      h("div", { class: "cost-rows" },
        run.cost.rows.map((r) => h("div", {}, h("span", {}, r.item), h("span", {}, usd(r.usd)))),
        h("div", { class: "total" }, h("span", {}, "Estimated total"), h("span", {}, usd(run.cost.total))))));
  }
  const main = $("#main");
  const scroll = main.scrollTop;
  main.replaceChildren(head, h("div", { class: "run-body" }, left, side));
  main.scrollTop = scroll;
}

const CODE_STEP_NAME = { story: "Story", scenes: "Scenes", voice: "Voice", render: "Render" };
const CODE_STEP_HELP = {
  story: "Claude Code writes the story (one line per beat)",
  scenes: "Claude Code codes every scene for this story and checks stills",
  voice: "Read the lines with ElevenLabs and time the beats to the voice",
  render: "Render the video on this computer (node render.cjs video) and add the captions. When only the captions changed, just the captions are redone.",
};

async function runCodeStep(run, step) {
  if (storyChanged() && step !== "story") { toast("Save or discard your story edits first.", "bad"); return; }
  const texts = {
    story: ["Rewrite the story?", "Claude Code writes a new story.json (your Claude plan). The scenes, voice and render then need to run again."],
    scenes: run.code_kind === "hyperframes"
      ? ["Write the scenes?", "Claude Code writes every beat as an HTML scene timed to the voice and the music, and checks snapshots as it goes. It runs on your Claude plan and can take 15-45 minutes."]
      : run.code_kind === "blender"
      ? ["Build the scenes?", "Claude Code builds every beat in Blender in four passes (shape, edges, materials, light), previewing after each. It runs on your Claude plan and can take 30-90 minutes."]
      : ["Code the scenes?", "Claude Code rewrites each style file for this story and checks stills. It runs on your Claude plan and can take 10-30 minutes."],
    voice: ["Redo the voice?", `Reads every line with ElevenLabs (about ${usd(voiceCost(run.story ? run.story.beats.map((b) => b.line).join(" ").length : 300))}) and retimes the beats.`],
    render: run.code_kind === "hyperframes"
      ? ["Render the video?", "HyperFrames renders the scenes with the voice and the music on this computer (a minute or two for a 20 second video), then the captions go on. When only the captions changed, just the captions are redone."]
      : run.code_kind === "blender"
      ? ["Render the video?", "Blender renders every frame on this computer's graphics card (one still per beat with a push-in when there is none), then the voice and captions go on. A 20 second video takes roughly 20-60 minutes on a graphics card. When only the captions changed since the last render, just the captions are redone, in seconds."]
      : ["Render the video?", "Runs on this computer and adds the captions. The 3D styles render in software on Windows, so a 20 second video can take several minutes. When only the captions changed since the last render, just the captions are redone, in seconds."],
  };
  const [title, text] = texts[step];
  if (!(await confirmDialog({ title, text, ok: "Run" }))) return;
  await submit(api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/step`, { step }), `step ${step}`);
}

async function runCodeRest(run, from) {
  if (storyChanged()) { toast("Save or discard your story edits first.", "bad"); return; }
  const order = Object.keys(run.steps);
  const steps = order.slice(order.indexOf(from));
  const ok = await confirmDialog({ title: `Run ${steps.join(", ")}?`, ok: "Run",
    text: "Claude Code codes the scenes on your Claude plan, VidGen adds the voice (ElevenLabs) and renders on this computer. Each step is a job in the queue." });
  if (!ok) return;
  for (const step of steps) {
    const r = await submit(api("POST", `/api/runs/${encodeURIComponent(run.run_id)}/step`, { step }), `step ${step}`);
    if (!r) break;
  }
}

function storyPanel(run, busy) {
  const styles = run.styles && run.styles.length ? run.styles : [...new Set(run.story.beats.map((b) => b.style))];
  const changed = storyChanged();
  const total = S.storyDraft.beats.reduce((a, b) => a + (Number(b.seconds) || 0), 0);
  const refresh = () => { const ch = storyChanged(); save.disabled = busy || !ch; discard.disabled = !ch;
    secs.textContent = `${S.storyDraft.beats.reduce((a, b) => a + (Number(b.seconds) || 0), 0).toFixed(1)}s`; };
  const rows = S.storyDraft.beats.map((b, i) => h("div", { class: "srow" },
    h("span", { class: "num" }, `${i + 1}`),
    h("div", { class: "fields" },
      h("div", { class: "pair" },
        h("select", { "aria-label": `Beat ${i + 1} style`, disabled: styles.length < 2, onchange: (e) => { b.style = e.target.value; refresh(); } },
          styles.map((x) => h("option", { value: x, selected: x === b.style }, x))),
        h("input", { type: "text", inputmode: "decimal", value: String(b.seconds), "aria-label": `Beat ${i + 1} seconds`,
          oninput: (e) => { b.seconds = Number(e.target.value); refresh(); } })),
      h("textarea", { rows: "2", "aria-label": `Beat ${i + 1} line`, oninput: (e) => { b.line = e.target.value; refresh(); } }, b.line))));
  const save = h("button", { class: "btn primary small", disabled: busy || !changed, onclick: async () => {
    try {
      await api("PUT", `/api/runs/${encodeURIComponent(run.run_id)}/story`, S.storyDraft);
      S.storyErrors = null; toast("Story saved. Run Scenes (or Voice, if only words changed) and Render.", "ok");
      await loadRun(run.run_id, { keepDraft: false });
    } catch (e) {
      S.storyErrors = e.detail && e.detail.errors ? e.detail.errors : [e.message]; renderMain();
    }
  } }, "Save story");
  const discard = h("button", { class: "btn ghost small", disabled: !changed,
    onclick: () => { S.storyDraft = structuredClone(run.story); S.storyErrors = null; renderMain(); } }, "Discard");
  const secs = h("span", { class: "word-count" }, `${total.toFixed(1)}s`);
  return h("section", { class: "side-card story-card", "aria-label": "Story" },
    h("div", { class: "panel-title" }, h("span", {}, "Story"), h("span", { class: "dim" }, "one line per beat")),
    h("p", { class: "script-help" }, "Edit before the scenes are coded. The voice retimes the seconds to the reading."),
    S.storyErrors ? h("div", { class: "notice bad errors" }, h("b", {}, "Not saved"), h("ul", {}, S.storyErrors.map((e) => h("li", {}, e)))) : null,
    h("div", { class: "script-list" }, rows),
    h("div", { class: "script-actions" }, save, discard, secs));
}

// ---------------------------------------------------------------- drawer
function openDrawer(open) {
  const d = $("#drawer");
  d.classList.toggle("collapsed", !open);
  $("#drawer-toggle").replaceChildren(icon(open ? "chevron-down" : "chevron-up", 14));
  $("#drawer-toggle").setAttribute("aria-expanded", String(open));
  try { localStorage.setItem("vidgen.drawer", open ? "1" : "0"); } catch { /* private mode */ }
  if (open) scrollLog(true);
}

function jobLabel(j) {
  // Said the way the page says it elsewhere: "Clips · shots 3, 30", not "step video (3,30)".
  const names = { script: "Script", images: "Pictures", video: "Clips", voice: "Voices", assemble: "Assemble",
    story: "Story", scenes: "Scenes", render: "Render" };
  const only = j.params.only ? [].concat(j.params.only) : [];
  const what = j.action === "step" ? `${names[j.params.step] || j.params.step}${only.length ? ` · ${only.length === 1 ? "shot" : "shots"} ${only.join(", ")}` : ""}`
    : j.action === "assemble" ? (j.params.sound_only ? "Sound mix" : "Assemble")
    : j.action === "reroll" && j.params.what ? `Fix ${j.params.what === "clip" ? "clips" : "pictures"} of ${j.params.shots.length === 1 ? "shot" : "shots"} ${j.params.shots.join(", ")}`
    : j.action === "reroll" ? (j.params.shots ? `Reroll shots ${j.params.shots.join(", ")}` : `Reroll shot ${j.params.shot}`)
    : j.action === "review" ? `Self-review${j.params.what && j.params.what !== "all" ? ` · ${j.params.what}` : ""}`
    : j.action === "new" ? (j.params.dry_run ? (j.params.engine === "claude_code" ? "New video (story only)" : "New video (dry run)") : "New video")
    : j.action === "finish" ? "Finish the video"
    : j.action === "draw_character" ? `Draw ${j.params.character}`
    : j.action === "contrast_render" ? "Contrast videos" : j.action === "contrast_write" ? "Contrast scenes"
    : j.action === "story_render" ? `Story video${j.params.episode ? ` · part ${j.params.episode}` : ""}` : j.action === "story_write" ? `Story script${j.params.episode ? ` · part ${j.params.episode}` : ""}`
    : j.action === "lesson_render" ? "Lesson video" : j.action === "lesson_write" ? "Lesson script"
    : j.action === "ugc_render" ? "UGC video" : j.action === "ugc_post" ? "Post to socials"
    : j.action.charAt(0).toUpperCase() + j.action.slice(1);
  return what;
}
function runPremise(runId) {
  if (!runId) return "characters";
  const r = S.runs.find((x) => x.run_id === runId);
  return r ? r.premise : runId;
}

function jobWhere(j) {
  return j.params && j.params.batch ? "a contrast batch" : j.params && j.params.series ? "a choice story" : j.params && j.params.lesson ? "a lesson" : runPremise(j.run_id);
}

function renderDrawer() {
  const running = S.jobs.filter((j) => j.status === "running");
  const queued = S.jobs.filter((j) => j.status === "queued").reverse();
  const recent = S.jobs.filter((j) => !ACTIVE.has(j.status)).slice(0, 12);
  const sum = $("#drawer-summary");
  if (running.length) {
    sum.replaceChildren(...[h("span", { class: "dot running" }), h("b", {}, jobLabel(running[0])),
      h("span", { class: "muted" }, `· ${jobWhere(running[0])}`),
      queued.length ? h("span", { class: "muted" }, `· ${queued.length} queued`) : null].filter(Boolean));
  } else if (S.jobs.length) {
    const last = S.jobs[0];
    sum.replaceChildren(h("span", { class: `dot ${last.status === "done" ? "done" : "failed"}` }),
      h("span", { class: "muted" }, `Idle · last: ${jobLabel(last)} ${last.status} ${when(last.finished_at)}`));
  } else {
    sum.replaceChildren(h("span", { class: "muted" }, "No jobs yet"));
  }
  const item = (j) => h("div", { class: `job${j.id === S.viewJob ? " viewing" : ""}`, role: "button", tabindex: "0",
    onclick: () => watchJob(j.id, true), onkeydown: (e) => e.key === "Enter" && watchJob(j.id, true) },
    h("span", { class: `dot ${j.status === "done" ? "done" : j.status}` }),
    h("span", { class: "what" }, jobLabel(j)),
    h("span", { class: "when" }, `${jobWhere(j)} · ${when(j.finished_at || j.started_at || j.created_at)}`),
    j.status === "failed" && j.error ? h("span", { class: "error", title: j.error }, j.error) : null);
  $("#job-list").replaceChildren(...[
    running.length ? [h("div", { class: "job-group" }, "Running"), running.map(item)] : null,
    queued.length ? [h("div", { class: "job-group" }, `Queued · ${queued.length}`), queued.map(item)] : null,
    recent.length ? [h("div", { class: "job-group" }, "Recent"), recent.map(item)] : null,
    !S.jobs.length ? h("div", { class: "empty-side" }, "Jobs you start show up here.") : null,
  ].flat(Infinity).filter(Boolean));
}

// The log, read for a person: what the steps print is turned into headings, a row for each
// shot, call-outs for what went wrong and a small table for the cost. The lines themselves are
// kept as they came (S.logText) for the Copy button.
const STEP_SAYS = { script: "Writing the script", images: "Drawing the pictures", video: "Making the clips",
  voice: "Getting the voices", assemble: "Putting the video together", story: "Writing the story",
  scenes: "Drawing the scenes", render: "Rendering the video" };
const LOG_WARN = /NOT A CLEAN TAKE|WITHOUT SOUND|not the line|has no words|has no sound|not found|could not|cannot be|left out|failed|FAILED|skipping the|is missing|no longer/;
const sayIt = (t) => (t ? t.charAt(0).toUpperCase() + t.slice(1) : t);
const lastPart = (path) => { const parts = String(path).split("/").join("\\").split("\\"); return parts[parts.length - 1]; };
let logTrace = false;                     // inside a Python traceback: its lines stay together
function logLine(text) {
  const raw = String(text ?? "");
  S.logText.push(raw);
  if (S.logText.length > 4000) S.logText.shift();
  const line = raw.trimEnd();
  const row = (cls, ...kids) => h("div", { class: `lg ${cls}` }, ...kids);
  const pill = (t) => h("span", { class: "lg-pill" }, t);
  let m;
  if (logTrace && /^\s/.test(line)) return row("err trace", line);
  logTrace = false;
  if (!line.trim()) return row("gap");
  if (/^Traceback/.test(line)) { logTrace = true; return row("err trace", line); }
  if ((m = line.match(/^error:\s*(.*)$/s))) return row("err", pill("Stopped"), h("span", {}, m[1]));
  if (/^\s*also failed/.test(line) || /^\w*(Error|Exception): /.test(line)) return row("err", h("span", {}, line.trim()));
  if ((m = line.match(/^=== (.+?) ===$/))) {
    const t = m[1].replace(/\s*\([^()]*\)\s*$/, "");                // without the video's long id
    const step = t.match(/^step: (\w+)/);
    return row("head", step ? (STEP_SAYS[step[1]] || sayIt(step[1])) : sayIt(t));
  }
  if ((m = line.match(/^\s*shot (\d+): (.*)$/))) {
    const kind = LOG_WARN.test(m[2]) ? "warn" : /exists, skipping|nothing to/.test(m[2]) ? "quiet" : "";
    return row(`item ${kind}`, pill(`Shot ${m[1]}`), h("span", {}, sayIt(m[2])));
  }
  if ((m = line.match(/^\[(\w+)\] (.*)$/))) {
    const said = m[2];
    const f = said.match(/^final: (.+?)\s+\(([^)]*)\)(.*)$/);
    if (f) return row("done", icon("check", 14), h("span", {}, `Finished: ${lastPart(f[1])}, ${f[2]} long${f[3]}`));
    if (/^estimated cost:/.test(said)) return row("sub", "Estimated cost");
    return row(LOG_WARN.test(said) ? "info warn" : "info", h("span", {}, sayIt(said)));
  }
  if ((m = line.match(/^\s{2,}(.+?)\s{2,}\$([\d,.]+)\s*$/))) {
    return row(`cost${/^total$/i.test(m[1].trim()) ? " total" : ""}`, h("span", {}, sayIt(m[1].trim())), h("span", { class: "lg-usd" }, `$${m[2]}`));
  }
  if ((m = line.match(/^\s+([a-z][a-z ]{2,24}): (.*)$/))) {
    return row(`item ${LOG_WARN.test(m[2]) ? "warn" : ""}`, pill(sayIt(m[1])), h("span", {}, sayIt(m[2])));
  }
  return row(/^\s/.test(line) ? "info sub-line" : LOG_WARN.test(line) ? "info warn" : "info", h("span", {}, line.trim()));
}
function clearLog() { S.logText = []; logTrace = false; $("#log").replaceChildren(); }
function nearBottom() { const l = $("#log"); return l.scrollHeight - l.scrollTop - l.clientHeight < 40; }
function scrollLog(force) { const l = $("#log"); if (force || nearBottom()) l.scrollTop = l.scrollHeight; }

async function watchJob(id, pinned) {
  if (S.viewJob === id && S.es) return;
  if (S.es) { S.es.close(); S.es = null; }
  S.viewJob = id; S.viewPinned = !!pinned;
  const log = $("#log");
  clearLog();
  const j = S.jobs.find((x) => x.id === id);
  const title = $("#log-title");
  const setTitle = (job) => title.replaceChildren(...[h("span", { class: `dot ${job.status === "done" ? "done" : job.status}` }),
    h("b", {}, jobLabel(job)), h("span", {}, `· ${jobWhere(job)} · ${job.status}`),
    h("button", { class: "link-btn quiet log-copy", type: "button", title: "Copy the log as plain text, to paste somewhere or send to someone",
      onclick: async () => {
        try { await navigator.clipboard.writeText(S.logText.join("\n")); toast("Log copied", "ok"); }
        catch { toast("Could not copy the log from this page", "bad"); }
      } }, "Copy log"),
    job.run_id ? h("a", { href: `#/run/${encodeURIComponent(job.run_id)}`, class: "muted" }, "Open video ›")
      : job.action === "draw_character" ? h("a", { href: `#/characters/${encodeURIComponent(job.params.character)}`, class: "muted" }, "Open character ›")
      : job.params && job.params.batch ? h("a", { href: `#/contrast/${encodeURIComponent(job.params.batch)}`, class: "muted" }, "Open batch ›")
      : job.params && job.params.series ? h("a", { href: `#/stories/${encodeURIComponent(job.params.series)}`, class: "muted" }, "Open series ›")
      : job.params && job.params.lesson ? h("a", { href: `#/lessons/${encodeURIComponent(job.params.lesson)}`, class: "muted" }, "Open lesson ›")
      : job.params && job.params.ugc ? h("a", { href: `#/ugc/${encodeURIComponent(job.params.ugc)}`, class: "muted" }, "Open video ›") : null,
  ].filter(Boolean));
  if (j) setTitle(j);
  renderDrawer();
  if (j && !ACTIVE.has(j.status)) {
    try {
      const full = await api("GET", `/api/jobs/${encodeURIComponent(id)}`);
      if (S.viewJob !== id) return;
      setTitle(full);
      clearLog();
      log.replaceChildren(...full.log.map(logLine));
      if (full.error) log.append(logLine(`error: ${full.error}`));
      scrollLog(true);
    } catch (e) { clearLog(); log.replaceChildren(logLine(`error: ${e.message}`)); }
    return;
  }
  const es = new EventSource(`/api/jobs/${encodeURIComponent(id)}/stream`);
  S.es = es;
  let lines = 0;
  es.addEventListener("log", (e) => {
    const stick = nearBottom();
    log.append(logLine(e.data));
    if (++lines > 4000) log.firstChild.remove();
    if (stick) scrollLog(true);
  });
  es.addEventListener("status", (e) => {
    const st = JSON.parse(e.data);
    setTitle(st);
    if (!ACTIVE.has(st.status)) {
      es.close(); if (S.es === es) S.es = null;   // the server ends the stream; do not let EventSource reconnect
      if (st.error) log.append(logLine(`error: ${st.error}`));
      refreshJobs();
    }
  });
  es.onerror = () => { if (es.readyState === EventSource.CLOSED && S.es === es) S.es = null; };
}

// ---------------------------------------------------------------- router
function route() {
  const m = location.hash.match(/^#\/run\/(.+)$/);
  const runId = m ? decodeURIComponent(m[1]) : null;
  if (runId !== S.runId) { S.selected.clear(); S.saveErrors = null; S.afterSave = null; S.moved = null; S.soundChanged = null; S.draft = null; S.draftFor = null; S.run = null;
    S.storyDraft = null; S.storyFor = null; S.storyErrors = null; }
  S.runId = runId;
  renderSidebar();
  const nf = location.hash.match(/^#\/new\/(.+)$/);
  const ch = location.hash.match(/^#\/characters(?:\/(.+))?$/);
  const link = $("#screens-link"); if (link) link.classList.toggle("active", location.hash === "#/screens");
  const ct = location.hash.match(/^#\/contrast(?:\/(.+))?$/);
  const ctLink = $("#contrast-link"); if (ctLink) ctLink.classList.toggle("active", !!ct);
  if (!ct) ctStop();
  const sto = location.hash.match(/^#\/stories(?:\/(.+))?$/);
  const stLink = $("#stories-link"); if (stLink) stLink.classList.toggle("active", !!sto);
  const exr = location.hash.match(/^#\/lessons(?:\/(.+))?$/);
  const exLink = $("#lessons-link"); if (exLink) exLink.classList.toggle("active", !!exr);
  const ugr = location.hash.match(/^#\/ugc(?:\/(.+))?$/);
  const ugLink = $("#ugc-link"); if (ugLink) ugLink.classList.toggle("active", !!ugr);
  if (!ugr) ugStop();
  if (!sto) stStop();
  if (!exr) exStop();
  if (runId) {
    if (!S.run) $("#main").replaceChildren(h("div", { class: "empty" }, h("span", { class: "spin" }), "  Loading…"));
    loadRun(runId);
  } else if (nf) {
    renderCreate(decodeURIComponent(nf[1]));
  } else if (ch) {
    if (ch[1]) renderCharEditor(decodeURIComponent(ch[1])); else renderChars();
  } else if (location.hash === "#/screens") {
    renderScreens();
  } else if (ct) {
    if (ct[1]) renderContrastBatch(decodeURIComponent(ct[1])); else renderContrast();
  } else if (sto) {
    if (sto[1]) renderStorySeries(decodeURIComponent(sto[1])); else renderStories();
  } else if (exr) {
    if (exr[1]) renderLesson(decodeURIComponent(exr[1])); else renderLessons();
  } else if (ugr) {
    if (ugr[1]) renderUgc(decodeURIComponent(ugr[1])); else renderUgcHome();
  } else {
    renderStudio();
  }
  $("#main").focus({ preventScroll: true });
}

function renderMain() {
  if (S.runId && S.run && S.run.run_id === S.runId) renderRun();
}

window.addEventListener("beforeunload", (e) => {
  if (draftChanged().size || storyChanged()) { e.preventDefault(); e.returnValue = ""; }
});
// Ctrl+S / Cmd+S saves the script while it has unsaved changes.
window.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s" && S.run && S.draft && draftChanged().size && !runBusy(S.run.run_id)) {
    e.preventDefault();
    saveScript(S.run);
  }
});
window.addEventListener("hashchange", () => {
  route();
});

// ------------------------------------------------------------------ boot
// Light or dark. The choice is kept in this browser; index.html applies it before the page paints.
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const dark = theme === "dark";
  const btn = $("#theme-btn");
  if (!btn) return;
  btn.setAttribute("aria-pressed", String(dark));
  btn.title = dark ? "Switch to the light look" : "Switch to the dark look";
  $("#theme-ic").replaceChildren(icon(dark ? "sun" : "moon", 16));
  $("#theme-label").textContent = dark ? "Light mode" : "Dark mode";
}
function initTheme() {
  applyTheme(document.documentElement.dataset.theme === "dark" ? "dark" : "light");
  $("#theme-btn").onclick = () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    try { localStorage.setItem("vidgen-theme", next); } catch { /* private window: the choice lasts until the page closes */ }
    applyTheme(next);
  };
}

(async function boot() {
  initTheme();
  $("#runs-select").addEventListener("change", (e) => {
    location.hash = e.target.value ? `#/run/${encodeURIComponent(e.target.value)}` : "#/new";
  });
  $("#drawer-bar").addEventListener("click", (e) => {
    if (e.target.closest("a")) return;
    openDrawer($("#drawer").classList.contains("collapsed"));
  });
  let open = false;
  try { open = localStorage.getItem("vidgen.drawer") === "1"; } catch { /* private mode */ }
  openDrawer(open);
  try {
    await loadBasics();
  } catch (e) {
    $("#main").replaceChildren(h("div", { class: "empty" }, `Could not reach the VidGen server: ${e.message}`));
    return;
  }
  await Promise.all([refreshRuns(), refreshJobs()]);
  route();
  schedulePoll();
  setInterval(renderSidebar, 60000);   // keep "5m ago" fresh
})();

// ------------------------------------------------------------------ UGC videos
// A VolumeReel reaction hook, an Iro demo, an optional second reaction (ugc.py). Nothing here
// calls a model: picking a clip downloads it once, making the video is ffmpeg.
const UG = { home: null, video: null, timer: null, personas: null, demos: null, pick: null, page: null, emotion: "", saveTimer: null, note: "" };

function ugStop() { if (UG.timer) { clearTimeout(UG.timer); UG.timer = null; } }
function ugOn(id) { return location.hash === `#/ugc/${encodeURIComponent(id)}`; }
function ugState(v) {
  return v.job ? h("span", {}, h("span", { class: "spin" }), v.job.action === "ugc_post" ? " posting" : " making the video")
    : v.error ? "could not be made"
    : v.made ? `video made · ${Math.round(v.seconds || 0)} seconds`
    : v.stale ? "changed since the video was made"
    : v.missing && v.missing.length ? v.missing[0] : "ready to make";
}
async function ugPersonas() {
  if (!UG.personas) UG.personas = (await api("GET", "/api/ugc/personas")).personas;
  return UG.personas;
}
async function ugDemos(again = false) {
  if (!UG.demos || again) UG.demos = (await api("GET", "/api/ugc/demos")).demos;
  return UG.demos;
}
const ugName = (slug) => { const p = (UG.personas || []).find((x) => x.slug === slug); return p ? p.name : slug; };

async function renderUgcHome() {
  ugStop();
  const main = $("#main");
  if (!UG.home) main.replaceChildren(h("div", { class: "empty" }, h("span", { class: "spin" }), "  Loading…"));
  try { UG.home = await api("GET", "/api/ugc"); }
  catch (e) { if (location.hash === "#/ugc") main.replaceChildren(h("div", { class: "empty" }, e.message)); return; }
  if (location.hash !== "#/ugc") return;
  const d = UG.home;
  let personas = [];
  if (d.has_key) { try { personas = await ugPersonas(); } catch (e) { UG.note = e.message; } }
  if (location.hash !== "#/ugc") return;
  const note = h("div", { class: "field-note warn", role: "alert" }, UG.note || "");
  const name = h("input", { type: "text", maxlength: 60, placeholder: "For you to tell videos apart, e.g. coworker does my job", "aria-label": "Name of the new video",
    value: UG.newName || "", oninput: (e) => { UG.newName = e.target.value; } });
  const faces = h("div", { class: "ug-faces", role: "radiogroup", "aria-label": "The persona you use" },
    personas.map((p) => h("button", { type: "button", role: "radio", "aria-checked": String(d.persona === p.slug),
      class: `ug-face${d.persona === p.slug ? " on" : ""}`, title: `${p.count} clips`,
      onclick: async () => { try { await api("PUT", "/api/ugc/persona", { persona: p.slug }); UG.home.persona = p.slug; renderUgcHome(); } catch (e) { toast(e.message, "bad"); } } },
      p.sample ? h("img", { src: `/vr/poster/${encodeURIComponent(p.sample)}`, alt: "", loading: "lazy" }) : h("span", { class: "ug-item-blank" }),
      h("span", {}, p.name))));
  UG.newFormat = UG.newFormat || "hook_demo";
  const formats = h("div", { class: "chips", role: "radiogroup", "aria-label": "Format of the new video" },
    [["hook_demo", "Hook + Demo", "a reaction with a short hook, then Iro"], ["wall_of_text", "Wall of Text", "a long story over one clip, no app footage"]]
      .map(([val, label, sub]) => h("button", { type: "button", role: "radio", "aria-checked": String(UG.newFormat === val), title: sub,
        class: `chip${UG.newFormat === val ? " on" : ""}`, onclick: () => { UG.newFormat = val; renderUgcHome(); } }, label)));
  const go = h("button", { class: "btn primary", type: "button", disabled: !d.has_key || !d.persona }, "New video");
  go.onclick = async () => {
    go.disabled = true;
    try { const v = await api("POST", "/api/ugc", { name: name.value.trim(), format: UG.newFormat }); UG.home = null; UG.newName = ""; location.hash = `#/ugc/${encodeURIComponent(v.id)}`; }
    catch (e) { note.textContent = e.message; go.disabled = false; }
  };
  const list = d.videos || [];
  main.replaceChildren(h("div", { class: "view studio ct ug" },
    h("div", { class: "studio-head" },
      h("div", {}, h("h1", {}, "UGC videos"),
        h("p", { class: "lede" }, "A real-looking reaction to hook them, then Iro doing the thing, then a second reaction if you want one. The faces are VolumeReel's clips; nothing is generated, so a video costs nothing to make."))),
    d.has_key ? null : h("div", { class: "notice bad" }, "Add your VolumeReel key to config.local.yaml first:  keys:  volumereel: \"vrk_live_...\"  then restart VidGen."),
    h("section", { class: "card-sec ct-new" },
      h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Your persona"), h("span", { class: "muted" }, "New videos start with her; any video can use another")),
      personas.length ? faces : h("div", { class: "muted" }, d.has_key ? "Loading the faces…" : "The faces show once the key is in."),
      h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Name"), name),
      h("div", { class: "ct-field" }, h("span", { class: "sec-label" }, "Format"), formats,
        h("span", { class: "muted" }, UG.newFormat === "wall_of_text" ? "A long story in big outlined text over one reaction or lifestyle clip, the whole video. No app footage." : "A reaction with a short hook, then Iro doing the thing.")),
      note,
      h("div", { class: "ct-actions" }, go, h("span", { class: "muted ct-cost" }, d.persona ? `With ${ugName(d.persona)}` : "Pick your persona first"))),
    h("div", { class: "ct-list-head" }, h("span", { class: "sec-label" }, "Your videos"), h("span", { class: "muted" }, list.length ? plural(list.length, "video") : "")),
    list.length ? h("div", { class: "ug-list" }, list.map((v) =>
      h("a", { class: "ug-item", href: `#/ugc/${encodeURIComponent(v.id)}` },
        v.cover ? h("img", { src: v.cover, alt: "", loading: "lazy" }) : h("span", { class: "ug-item-blank" }),
        h("span", { class: "ug-item-name" }, v.name, v.format === "wall_of_text" ? h("span", { class: "muted" }, " · Wall of Text") : null),
        h("span", { class: "muted" }, ugState(v)))))
      : h("div", { class: "empty ct-none" }, "No videos yet.")));
  if (list.some((v) => v.job)) UG.timer = setTimeout(() => { if (location.hash === "#/ugc") renderUgcHome(); }, 2500);
}

function ugSave(v, changes, now = false) {
  Object.assign(UG.video, changes);
  clearTimeout(UG.saveTimer);
  const send = async () => {
    try { const fresh = await api("PUT", `/api/ugc/${encodeURIComponent(v.id)}`, changes);
      UG.video = { ...fresh, timeline: UG.video.timeline, ...(ugIsWall() ? { wall: UG.video.wall, duration: UG.video.duration } : {}) };
      ugDrawStatus(); if (UG.wallInfoDraw) UG.wallInfoDraw(); }
    catch (e) { toast(e.message, "bad"); }
  };
  if (now) return send();
  UG.saveTimer = setTimeout(send, 600);
}
const ugTimeline = () => UG.video.timeline;
const ugIsWall = () => UG.video && UG.video.format === "wall_of_text";
const ugBody = () => ({ timeline: UG.video.timeline, music: UG.video.music, mix: UG.video.mix,
  ...(ugIsWall() ? { wall: UG.video.wall, duration: UG.video.duration } : {}) });
const ugCommit = (now = false) => ugSave(UG.video, ugBody(), now);

// The reaction picker: the video's persona, an emotion, a grid of posters that play on hover.
function ugPicker(v, i) {
  const box = h("div", { class: "ug-picker" });
  const draw = async (more = false) => {
    const persona = v.persona;
    const p = (UG.personas || []).find((x) => x.slug === persona) || { emotions: [] };
    if (!more) UG.page = null;
    const offset = more && UG.page ? UG.page.offset + UG.page.items.length : 0;
    let page;
    try { page = await api("GET", `/api/ugc/reactions?persona=${encodeURIComponent(persona)}&emotion=${encodeURIComponent(UG.emotion)}&limit=30&offset=${offset}`); }
    catch (e) { box.replaceChildren(h("div", { class: "notice bad" }, e.message)); return; }
    UG.page = more && UG.page ? { ...page, offset: UG.page.offset, items: [...UG.page.items, ...page.items] } : page;
    const chosen = (ugTimeline()[i] || {}).clip;
    const tiles = UG.page.items.map((c) => {
      const vid = h("video", { muted: true, loop: true, playsinline: true, preload: "none", poster: `/vr/poster/${encodeURIComponent(c.id)}` });
      vid.muted = true;
      return h("button", { type: "button", class: `ug-clip${chosen === c.id ? " on" : ""}`, title: `${c.emotion} · ${c.seconds}s`,
        "aria-label": `${c.emotion} clip ${c.id}`, "aria-pressed": String(chosen === c.id),
        onmouseenter: () => { if (!vid.src) vid.src = `/vr/preview/${encodeURIComponent(c.id)}`; vid.play().catch(() => {}); },
        onmouseleave: () => vid.pause(),
        onclick: async () => { ugTimeline()[i].clip = c.id; UG.pick = false; await ugCommit(true); renderUgc(v.id); } },
        vid, h("span", { class: "ug-clip-tag" }, c.emotion));
    });
    box.replaceChildren(
      h("div", { class: "ug-emotions", role: "radiogroup", "aria-label": "Emotion" },
        ["", ...p.emotions].map((e) => h("button", { type: "button", role: "radio", "aria-checked": String(UG.emotion === e),
          class: `chip${UG.emotion === e ? " on" : ""}`, onclick: () => { UG.emotion = e; draw(); } }, e || "All"))),
      h("div", { class: "muted ug-count" }, `${UG.page.total} clips of ${ugName(persona)}${UG.emotion ? ` · ${UG.emotion}` : ""}. Hover to play, click to use.`),
      h("div", { class: "ug-grid" }, tiles),
      ...(UG.page.has_more ? [h("button", { class: "btn small ghost", type: "button", onclick: () => draw(true) }, "Show more")] : []),
      ...(chosen ? [h("button", { class: "link-btn", type: "button", onclick: () => { UG.pick = false; renderUgc(v.id); } }, "Close")] : []));
  };
  box.append(h("div", { class: "muted" }, h("span", { class: "spin" }), " Loading clips…"));
  draw();
  return box;
}

const ugDemoOf = (id) => (UG.demos || []).find((d) => d.id === id);
// A piece's playback speed (1 = as filmed). Applied after the trim: a 6 s stretch at 2x plays 3 s.
const ugSpeed = (p) => Number(p.speed) || 1;
const UG_SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 2, 2.5, 3, 4];
// How much of the clip a piece uses, before its speed (its trimmed length).
function ugPieceSource(p) {
  if (p.seconds) return p.seconds;
  if (p.type === "reaction") return 2.9;
  const d = ugDemoOf(p.file); return d ? Math.max(0, d.seconds - (p.start || 0)) : 0;
}
// About how long a piece runs in the video, for the timeline (the server has the exact numbers).
function ugPieceSeconds(p) {
  if (!p.seconds && ugIsWall() && p.loop && p.loop !== "off") {
    const tl = ugTimeline(); const open = tl.filter((q) => !q.seconds && q.loop && q.loop !== "off").length || 1;
    const known = tl.filter((q) => q.seconds).reduce((a, q) => a + q.seconds / ugSpeed(q), 0);
    return Math.max(0.3, ((UG.video.duration || 9) - known) / open);
  }
  return ugPieceSource(p) / ugSpeed(p);
}

// The timeline: every piece in order, to pick one, move it or remove it, and to add more.
function ugTimelineStrip(v, busy) {
  const tl = ugTimeline();
  const total = tl.reduce((a, p) => a + ugPieceSeconds(p), 0);
  const move = async (i, d) => { const [p] = tl.splice(i, 1); tl.splice(i + d, 0, p); UG.sel = i + d; await ugCommit(true); renderUgc(v.id); };
  const remove = async (i) => { tl.splice(i, 1); UG.sel = Math.max(0, Math.min(UG.sel, tl.length - 1)); await ugCommit(true); renderUgc(v.id); };
  const add = async (type) => {
    const p = type === "reaction" ? { type, clip: "", start: 0, seconds: null, overlays: [], actor_audio: false }
      : { type, file: "", start: 0, seconds: 4, overlays: [], actor_audio: false };
    const at = Math.min(tl.length, (UG.sel ?? tl.length - 1) + 1);
    tl.splice(at, 0, p); UG.sel = at; UG.pick = type === "reaction";
    await ugCommit(true); renderUgc(v.id);
  };
  const tiles = tl.map((p, i) => {
    const d = p.type === "demo" ? ugDemoOf(p.file) : null;
    const thumb = p.type === "reaction" && p.clip ? h("img", { src: `/vr/poster/${encodeURIComponent(p.clip)}`, alt: "" })
      : d ? h("video", { src: `${d.url}#t=${(p.start || 0) + 0.3}`, muted: true, preload: "metadata", playsinline: true })
      : h("span", { class: "ug-tl-blank" }, "?");
    const first = ((p.overlays || [])[0] || {}).text || "";
    return h("div", { class: `ug-tl-piece${UG.sel === i ? " on" : ""}${p.type === "reaction" ? " reaction" : ""}` },
      h("button", { type: "button", class: "ug-tl-pick", "aria-pressed": String(UG.sel === i),
        "aria-label": `Piece ${i + 1}: ${p.type === "reaction" ? "reaction" : "demo clip"}`, onclick: () => { UG.sel = i; UG.pick = false; UG.ovSel = -1; UG.stageT = 0; renderUgc(v.id); } },
        thumb,
        h("span", { class: "ug-tl-meta" }, h("b", {}, `${i + 1} · ${p.type === "reaction" ? "Reaction" : "App clip"}`), ` ${ugPieceSeconds(p).toFixed(1)} s`, ugSpeed(p) !== 1 ? h("span", { class: "ug-tl-speed" }, ` · ${ugSpeed(p)}x`) : null),
        first ? h("span", { class: "ug-tl-text" }, first) : null),
      h("span", { class: "ug-tl-tools" },
        h("button", { type: "button", class: "icon-btn", disabled: busy || i === 0, title: "Move earlier", "aria-label": `Move piece ${i + 1} earlier`, onclick: () => move(i, -1) }, icon("chevron-left", 14)),
        h("button", { type: "button", class: "icon-btn", disabled: busy || i === tl.length - 1, title: "Move later", "aria-label": `Move piece ${i + 1} later`, onclick: () => move(i, 1) }, h("span", { class: "flip" }, icon("chevron-left", 14))),
        h("button", { type: "button", class: "icon-btn", disabled: busy || tl.length === 1, title: "Remove", "aria-label": `Remove piece ${i + 1}`, onclick: () => remove(i) }, icon("x", 14))));
  });
  return h("section", { class: "card-sec ug-tl" },
    h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Timeline"),
      h("span", { class: "muted" }, `${tl.length} ${tl.length === 1 ? "piece" : "pieces"} · about ${Math.round(total)} s`)),
    h("div", { class: "ug-tl-strip" }, tiles,
      h("div", { class: "ug-tl-add" },
        h("button", { class: "btn small", type: "button", disabled: busy || tl.length >= 16, onclick: () => add("demo") }, icon("plus", 13), " App clip"),
        h("button", { class: "btn small ghost", type: "button", disabled: busy || tl.length >= 16, onclick: () => add("reaction") }, icon("plus", 13), " Reaction"))),
    h("div", { class: "field-note" }, "New pieces go after the one you have open. Mix as many app clips as you like between the reactions."));
}

// ---- text overlays: presets drawn by the export's own renderer (ugc_text.py)
// The preview never draws text itself: it shows the PNG the server makes with the same code the
// export burns in, at the place the server says, so the preview and the video match.
const UG_FRAME = { w: 1080, h: 1920 };
const UG_STYLE_FIELDS = ["size", "weight", "color", "outline_color", "outline", "bg_color", "bg_opacity", "max_width"];
const ugPreset = (id) => ((UG.textPresets || {}).presets || []).find((p) => p.id === id) || ((UG.textPresets || {}).presets || [])[0] || {};
const ugOv = (ov, f) => (ov[f] !== undefined && ov[f] !== null ? ov[f] : ugPreset(ov.preset)[f]);

const ugLayout = (p) => (p.layout === "framed" ? { layout: "framed", frame_scale: p.frame_scale ?? 0.72, frame_y: p.frame_y ?? 0.25 }
  : p.layout === "header" ? { layout: "header", header: p.header ?? 0.18 } : { layout: "full" });
async function ugLayer(ov, kind, file, piece) {
  const key = JSON.stringify([ov, kind, file, piece]);
  UG.layers = UG.layers || new Map();
  if (UG.layers.has(key)) return UG.layers.get(key);
  const out = await api("POST", "/api/ugc/text-layer", { overlay: ov, kind, file: file || "", piece: piece || null });
  if (UG.layers.size > 200) UG.layers.clear();
  UG.layers.set(key, out);
  return out;
}

// The safe-zone guides: what TikTok, Reels and Shorts draw over the video. Drawn in the editor only.
function ugGuides() {
  const sz = (UG.textPresets || {}).safe_zones || {};
  const which = UG.guide || "all";
  if (which === "none") return null;
  const zones = which === "all" ? Object.values(sz) : sz[which] ? [sz[which]] : [];
  const pct = (x) => `${(x * 100).toFixed(2)}%`;
  return h("div", { class: "ug-guides", "aria-hidden": "true" },
    zones.flatMap((z) => z.covered.map(([x0, y0, x1, y1]) => h("div", { class: "ug-guide-band",
      style: `left:${pct(x0)};top:${pct(y0)};width:${pct(x1 - x0)};height:${pct(y1 - y0)}` }))));
}

// The open piece's frame with its text on top. Drag a text to move it.
function ugStage(v, i, p) {
  const chosen = p.type === "demo" ? ugDemoOf(p.file) : null;
  const src = p.type === "reaction" ? (p.clip ? `/vr/preview/${encodeURIComponent(p.clip)}` : "") : chosen ? chosen.url : "";
  const media = src ? h("video", { class: "ug-stage-media", src, muted: true, playsinline: true, preload: "auto",
    poster: p.type === "reaction" && p.clip ? `/vr/poster/${encodeURIComponent(p.clip)}` : null }) : h("div", { class: "ug-stage-media ug-empty" }, "No clip yet");
  if (media.tagName === "VIDEO") media.muted = true;
  const framed = p.type === "demo" && p.layout === "framed" && media.tagName === "VIDEO";
  const header = p.type === "demo" && p.layout === "header" && media.tagName === "VIDEO";
  const back = framed || header ? h("video", { class: `ug-stage-media ug-stage-back${header ? " ug-stage-band" : ""}`, src, muted: true, playsinline: true, preload: "auto" }) : null;
  if (back) back.muted = true;
  if (framed) { const L = ugLayout(p); media.classList.add("ug-stage-front");
    media.style.cssText = `left:${(1 - L.frame_scale) / 2 * 100}%;top:${L.frame_y * 100}%;width:${L.frame_scale * 100}%;height:auto`; }
  // Header layout: the clip at full width pushed down (its bottom cropped), the band above it the
  // clip's own top edge stretched and blurred, as the export draws it.
  if (header) { const L = ugLayout(p); media.style.cssText = `top:${L.header * 100}%;height:${(1 - L.header) * 100}%;object-position:top`;
    back.style.cssText = `height:${L.header * 100}%;object-position:top`; }
  const layer = h("div", { class: "ug-stage-text" });
  const exact = h("img", { class: "ug-stage-exact", alt: "The exact frame", hidden: true });
  const top = ((UG.textPresets || {}).safe_area || { top: 0.11 }).top;
  const tz = framed ? { y0: top, y1: ugLayout(p).frame_y - 0.01 } : header ? { y0: top, y1: ugLayout(p).header } : chosen && chosen.text_zone;
  const zone = tz ? h("div", { class: "ug-zone", title: "Text here covers none of the app",
    style: `top:${tz.y0 * 100}%;height:${(tz.y1 - tz.y0) * 100}%` }) : null;
  const stage = h("div", { class: "ug-stage" }, back, media, zone, ugGuides(), layer, exact);
  const pieceLen = ugPieceSeconds(p) || 4;
  UG.stageT = Math.min(UG.stageT || 0, pieceLen);
  // the scrubber is time in the video; the clip moves `speed` times as far
  const seek = () => { for (const m of [media, back]) if (m && m.tagName === "VIDEO") { try { m.currentTime = (p.start || 0) + UG.stageT * ugSpeed(p) + 0.05; } catch (e) { /* not loaded */ } } };
  for (const m of [media, back]) if (m && m.tagName === "VIDEO") m.addEventListener("loadedmetadata", seek, { once: true });
  const drawText = async () => {
    const shown = (p.overlays || []).map((ov, k) => [ov, k]).filter(([ov]) => !UG.onlyNow
      || ((ov.start || 0) <= UG.stageT && UG.stageT < (ov.end ?? Infinity)));
    const got = await Promise.all(shown.map(([ov]) => ugLayer(ov, p.type, p.file, ugLayout(p)).catch(() => null)));
    // a Wall of Text is on screen over every piece, drawn by the same renderer as the export
    const wall = ugIsWall() && UG.video.wall && UG.video.wall.text ? await ugLayer(UG.video.wall, "wall").catch(() => null) : null;
    const wallImg = wall && wall.png ? h("img", { src: wall.png, alt: UG.video.wall.text, class: "ug-ov ug-wall-ov", draggable: "false",
      style: `left:${wall.left / UG_FRAME.w * 100}%;top:${wall.top / UG_FRAME.h * 100}%;width:${wall.width / UG_FRAME.w * 100}%;pointer-events:none` }) : null;
    layer.replaceChildren(...(wallImg ? [wallImg] : []), ...got.map((L, n) => {
      if (!L || !L.png) return null;
      const [ov, k] = shown[n];
      const img = h("img", { src: L.png, alt: ov.text, class: `ug-ov${UG.ovSel === k ? " on" : ""}`, draggable: "false",
        style: `left:${L.left / UG_FRAME.w * 100}%;top:${L.top / UG_FRAME.h * 100}%;width:${L.width / UG_FRAME.w * 100}%` });
      img.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        UG.ovSel = k;
        img.setPointerCapture(e.pointerId);
        const r = stage.getBoundingClientRect();
        const x0 = ugOv(ov, "x"), y0 = ugOv(ov, "y"), px = e.clientX, py = e.clientY;
        const l0 = parseFloat(img.style.left), t0 = parseFloat(img.style.top);
        const move = (m) => {
          const dx = (m.clientX - px) / r.width, dy = (m.clientY - py) / r.height;
          img.style.left = `${l0 + dx * 100}%`; img.style.top = `${t0 + dy * 100}%`;
          img.dataset.x = Math.max(0, Math.min(1, x0 + dx)).toFixed(3);
          img.dataset.y = Math.max(0, Math.min(0.98, y0 + dy)).toFixed(3);
        };
        const up = () => {
          img.removeEventListener("pointermove", move); img.removeEventListener("pointerup", up);
          if (img.dataset.y !== undefined) { ov.x = Number(img.dataset.x); ov.y = Number(img.dataset.y); ugCommit(); }
          UG.redrawPiece && UG.redrawPiece();
        };
        img.addEventListener("pointermove", move); img.addEventListener("pointerup", up);
      });
      return img;
    }));
  };
  const scrub = h("input", { type: "range", min: 0, max: pieceLen, step: 0.05, value: UG.stageT, "aria-label": "Time in this piece",
    oninput: (e) => { UG.stageT = Number(e.target.value); timeLabel.textContent = `${UG.stageT.toFixed(1)} s`; seek(); exact.hidden = true; if (UG.onlyNow) drawText(); } });
  const timeLabel = h("span", { class: "muted" }, `${UG.stageT.toFixed(1)} s`);
  // Play the piece at its speed, as the video will (silent; the export has the sound)
  const vids = [media, back].filter((m) => m && m.tagName === "VIDEO");
  const setIcon = (btn, name) => btn.replaceChildren(icon(name, 14));
  const playBtn = h("button", { class: "icon-btn", type: "button", title: "Play this piece at its speed", "aria-label": "Play this piece",
    onclick: () => {
      if (UG.stagePlay) { cancelAnimationFrame(UG.stagePlay); UG.stagePlay = null; vids.forEach((m) => m.pause()); setIcon(playBtn, "play"); return; }
      if (UG.stageT >= pieceLen - 0.05) UG.stageT = 0;
      seek(); exact.hidden = true;
      const t0 = performance.now() - UG.stageT * 1000;
      vids.forEach((m) => { m.playbackRate = ugSpeed(p); m.play().catch(() => {}); });
      setIcon(playBtn, "stop");
      const tick = () => {
        if (!stage.isConnected) { UG.stagePlay = null; return; }
        UG.stageT = Math.min(pieceLen, (performance.now() - t0) / 1000);
        scrub.value = UG.stageT; timeLabel.textContent = `${UG.stageT.toFixed(1)} s`;
        if (UG.onlyNow) drawText();
        if (UG.stageT >= pieceLen) { UG.stagePlay = null; vids.forEach((m) => m.pause()); setIcon(playBtn, "play"); return; }
        UG.stagePlay = requestAnimationFrame(tick);
      };
      UG.stagePlay = requestAnimationFrame(tick);
    } }, icon("play", 14));
  const guide = h("select", { "aria-label": "Safe-zone guide", onchange: (e) => { UG.guide = e.target.value; UG.redrawPiece && UG.redrawPiece(); } },
    [["all", "Guides: all three apps"], ["tiktok", "Guides: TikTok"], ["reels", "Guides: Instagram Reels"], ["shorts", "Guides: YouTube Shorts"], ["none", "No guides"]]
      .map(([val, label]) => h("option", { value: val, selected: (UG.guide || "all") === val }, label)));
  const exactBtn = h("button", { class: "btn small ghost", type: "button", title: "Make this frame exactly as the export will",
    onclick: async () => {
      exactBtn.disabled = true;
      try { await ugCommit(true);
        exact.src = `/api/ugc/${encodeURIComponent(v.id)}/frame?piece=${i}&t=${UG.stageT}&n=${Date.now()}`;
        exact.hidden = false; exact.onload = () => { exactBtn.disabled = false; }; exact.onerror = () => { exactBtn.disabled = false; toast("Pick the clips first", "bad"); }; }
      catch (e) { exactBtn.disabled = false; toast(e.message, "bad"); } } }, "Exact frame");
  const only = h("label", { class: "ug-check" }, h("input", { type: "checkbox", checked: !!UG.onlyNow,
    onchange: (e) => { UG.onlyNow = e.target.checked; drawText(); } }), "Only text showing now");
  drawText();
  UG.stageDraw = drawText;
  return h("div", { class: "ug-stage-wrap" }, stage,
    h("div", { class: "ug-stage-tools" }, h("div", { class: "ug-row" }, vids.length ? playBtn : null, scrub, timeLabel),
      h("div", { class: "ug-row" }, guide, exactBtn), only,
      p.type === "demo" && chosen ? h("button", { class: "link-btn", type: "button", title: "Start the piece at this point of the clip",
        onclick: () => { p.start = Math.round(((p.start || 0) + UG.stageT * ugSpeed(p)) * 10) / 10; UG.stageT = 0; ugCommit(); renderUgc(v.id); } }, "Start the piece here") : null,
      h("div", { class: "field-note" }, "Drag a text to move it. The guides and the green band (where text covers none of the app) never show in the video.")));
}

// One text overlay's settings.
function ugOverlayCard(p, k, redraw) {
  const ov = p.overlays[k];
  const presets = (UG.textPresets || {}).presets || [];
  const set = (f, val) => { if (val === "" || val === null || Number.isNaN(val)) delete ov[f]; else ov[f] = val; ugCommit(); redraw(); };
  const num = (f, label, min, max, step) => h("label", { class: "look-label" }, label,
    h("input", { type: "number", min, max, step, value: ugOv(ov, f) ?? "", onchange: (e) => set(f, e.target.value === "" ? "" : Number(e.target.value)) }));
  const color = (f, label) => h("label", { class: "look-label" }, label,
    h("input", { type: "color", value: ugOv(ov, f) || "#ffffff", onchange: (e) => set(f, e.target.value.toUpperCase()) }));
  const range = (f, label, min, max, step, fmt) => {
    const out = h("span", { class: "muted" }, fmt(ugOv(ov, f)));
    return h("label", { class: "look-label" }, h("span", {}, label, " ", out),
      h("input", { type: "range", min, max, step, value: ugOv(ov, f),
        oninput: (e) => { out.textContent = fmt(Number(e.target.value)); }, onchange: (e) => set(f, Number(e.target.value)) }));
  };
  const open = UG.ovSel === k;
  const head = h("div", { class: "ug-ov-head" },
    h("button", { type: "button", class: "ug-ov-title", "aria-expanded": String(open), onclick: () => { UG.ovSel = open ? -1 : k; redraw(true); } },
      icon(open ? "chevron-up" : "chevron-down", 13), " ", ov.text ? ov.text.slice(0, 40) : `Text ${k + 1}`),
    h("select", { "aria-label": `Text ${k + 1} preset`, onchange: (e) => {
      for (const f of UG_STYLE_FIELDS) delete ov[f];
      ov.preset = e.target.value; UG.lastPreset = ov.preset; ugCommit(); redraw(true); } },
      presets.map((pr) => h("option", { value: pr.id, selected: pr.id === ov.preset }, pr.label))),
    h("button", { class: "icon-btn", type: "button", title: "Remove this text", "aria-label": `Remove text ${k + 1}`,
      onclick: () => { p.overlays.splice(k, 1); UG.ovSel = -1; ugCommit(); redraw(true); } }, icon("x", 13)));
  if (!open) return h("div", { class: "ug-ov-card" }, head);
  const pr = ugPreset(ov.preset);
  const alignBtns = h("div", { class: "chips", role: "radiogroup", "aria-label": "Alignment" },
    ["left", "center", "right"].map((a) => h("button", { type: "button", role: "radio", "aria-checked": String(ugOv(ov, "align") === a),
      class: `chip${ugOv(ov, "align") === a ? " on" : ""}`, onclick: () => {
        ov.align = a; ov.x = a === "left" ? 0.08 : a === "right" ? 0.92 : 0.5; ugCommit(); redraw(true); } }, a)));
  return h("div", { class: "ug-ov-card open" }, head,
    h("textarea", { rows: 2, maxlength: 160, "aria-label": `Text ${k + 1}`, placeholder: "e.g. POV: you finally learned how to use AI at work",
      oninput: (e) => { ov.text = e.target.value; ugCommit(); clearTimeout(UG.ovTimer); UG.ovTimer = setTimeout(redraw, 350); } }, ov.text || ""),
    h("div", { class: "ug-ov-grid" },
      num("size", "Size (px)", 24, 140, 1),
      h("label", { class: "look-label" }, "Weight", h("select", { onchange: (e) => set("weight", e.target.value) },
        ["regular", "semibold", "bold"].map((w) => h("option", { value: w, selected: ugOv(ov, "weight") === w }, w)))),
      color("color", "Text colour"),
      color("outline_color", "Outline colour"),
      num("outline", "Outline (px)", 0, 16, 1),
      pr.box ? color("bg_color", pr.box === "strip" ? "Strip colour" : "Box colour") : null,
      pr.box ? range("bg_opacity", "Opacity", 0, 1, 0.01, (x) => `${Math.round(x * 100)}%`) : null,
      range("max_width", "Max width", 0.3, 1, 0.01, (x) => `${Math.round(x * 100)}%`),
      range("x", "Across", 0, 1, 0.005, (x) => x.toFixed(2)),
      range("y", "Down", 0, 0.98, 0.005, (x) => x.toFixed(2)),
      h("label", { class: "look-label" }, "From (s)", h("input", { type: "number", min: 0, max: 60, step: 0.1, value: ov.start ?? 0,
        onchange: (e) => set("start", Number(e.target.value) || 0) })),
      h("label", { class: "look-label" }, "Until (s)", h("input", { type: "number", min: 0.1, max: 60, step: 0.1, value: ov.end ?? "", placeholder: "end of piece",
        onchange: (e) => set("end", e.target.value === "" ? null : Number(e.target.value)) }))),
    h("div", { class: "ug-row" }, h("span", { class: "sec-label" }, "Align"), alignBtns),
    h("div", { class: "ug-ov-warn", id: `ug-ov-warn-${k}` }));
}

function ugOverlayEditor(v, i, p, redraw) {
  p.overlays = p.overlays || [];
  const box = h("div", { class: "ug-ovs" },
    p.overlays.map((_, k) => ugOverlayCard(p, k, redraw)),
    h("button", { class: "link-btn", type: "button", disabled: p.overlays.length >= 6, onclick: () => {
      const preset = UG.lastPreset || ((UG.textPresets || {}).default) || "tiktok_classic";
      const pr = ugPreset(preset);
      p.overlays.push({ text: "", preset, y: p.type === "reaction" ? 0.16 : (pr.y ?? 0.62), start: 0, end: null });
      UG.ovSel = p.overlays.length - 1; redraw(true); } }, p.overlays.length ? "Add another text" : "Add text"));
  // each overlay's warnings, from the same drawing the preview shows
  p.overlays.forEach((ov, k) => {
    if (!ov.text || UG.ovSel !== k) return;
    ugLayer(ov, p.type, p.file, ugLayout(p)).then((L) => {
      const el = document.getElementById(`ug-ov-warn-${k}`);
      if (el) el.replaceChildren(...[...(L.problems || []), ...(L.warnings || [])].map((w) => h("div", { class: "field-note warn" }, `This text ${w}.`)));
    }).catch(() => {});
  });
  return box;
}

// ---- Wall of Text: one long story over the whole video (ugc_text "wall_of_text" preset)
// The size fits itself to the text (the largest that fits the band every app leaves clear) unless
// you set one. The preview, the numbers and the warnings all come from the export's renderer.
const UG_WALL_MAX = 2200;
function ugWallPanel(v, busy) {
  const w = UG.video.wall = UG.video.wall || { text: "", preset: "wall_of_text" };
  const pr = ugPreset("wall_of_text");
  const val = (f) => (w[f] !== undefined && w[f] !== null ? w[f] : pr[f]);
  const info = h("div", { class: "ug-wall-info", "aria-live": "polite" });
  const warn = h("div", { class: "ug-wall-warn" });
  const redraw = () => {
    clearTimeout(UG.wallTimer);
    UG.wallTimer = setTimeout(async () => {
      if (UG.stageDraw) UG.stageDraw();
      if (!w.text) { info.replaceChildren(h("span", { class: "muted" }, "0 characters")); warn.replaceChildren(); return; }
      try {
        const L = await ugLayer(w, "wall");
        const r = L.wall || {};
        const dur = UG.video.duration || 9;
        info.replaceChildren(
          h("span", {}, `${r.chars} / ${UG_WALL_MAX} characters`), h("span", { class: "muted" }, ` · ${r.words} words`),
          h("span", { class: "muted" }, ` · about ${Math.round(r.reading_seconds)} s to read (the video is ${dur} s)`),
          h("span", { class: "muted" }, ` · ${r.lines} lines at ${r.size} px${r.auto_size ? " (fitted)" : ""}`));
        warn.replaceChildren(...[...(L.problems || []).map((x) => h("div", { class: "field-note warn" }, `This text ${x}. It cannot be made like this.`)),
          ...(L.warnings || []).map((x) => h("div", { class: "field-note warn" }, `This text ${x}.`))]);
        if (autoBox.checked) sizeIn.placeholder = `${r.size} (fitted)`;
      } catch (e) { warn.replaceChildren(h("div", { class: "field-note warn" }, e.message)); }
    }, 300);
  };
  UG.wallInfoDraw = redraw;
  const set = (f, x) => { if (x === "" || x === null || Number.isNaN(x)) delete w[f]; else w[f] = x; ugCommit(); redraw(); };
  const text = h("textarea", { rows: 10, maxlength: UG_WALL_MAX, class: "ug-wall-text", disabled: busy, "aria-label": "The wall of text",
    placeholder: "The whole story, as long as it needs to be. Press Enter twice to start a new paragraph.",
    oninput: (e) => { w.text = e.target.value; ugCommit(); redraw(); } }, w.text || "");
  const autoBox = h("input", { type: "checkbox", checked: w.size === undefined || w.size === null, disabled: busy,
    onchange: (e) => { if (e.target.checked) { delete w.size; sizeIn.value = ""; } else { w.size = Number(sizeIn.placeholder.split(" ")[0]) || 52; sizeIn.value = w.size; }
      sizeIn.disabled = e.target.checked || busy; ugCommit(); redraw(); } });
  const sizeIn = h("input", { type: "number", min: 24, max: 140, step: 1, value: w.size ?? "", disabled: autoBox.checked || busy, "aria-label": "Text size in px",
    onchange: (e) => set("size", e.target.value === "" ? "" : Number(e.target.value)) });
  const range = (f, label, min, max, step, fmt) => {
    const out = h("span", { class: "muted" }, fmt(val(f)));
    return h("label", { class: "look-label" }, h("span", {}, label, " ", out),
      h("input", { type: "range", min, max, step, value: val(f), disabled: busy,
        oninput: (e) => { out.textContent = fmt(Number(e.target.value)); }, onchange: (e) => set(f, Number(e.target.value)) }));
  };
  const reset = h("button", { class: "link-btn", type: "button", disabled: busy, onclick: () => {
    for (const f of ["size", "line_height", "outline", "max_width", "x", "y", "color", "outline_color", "weight"]) delete w[f];
    ugCommit(); const el = $("#ug-wall"); if (el) el.replaceWith(ugWallPanel(UG.video, busy)); } }, "Back to the preset");
  redraw();
  return h("section", { class: "card-sec ug-wall", id: "ug-wall" },
    h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Wall of Text"),
      h("span", { class: "muted" }, "On screen from the first frame to the last, over every piece")),
    text, info, warn,
    h("div", { class: "ug-ov-grid" },
      h("div", { class: "look-label" }, h("span", {}, "Size (px)"),
        h("span", { class: "ug-row" }, sizeIn, h("label", { class: "ug-check" }, autoBox, "Fit"))),
      range("line_height", "Line spacing", 0.9, 1.8, 0.01, (x) => x.toFixed(2)),
      h("label", { class: "look-label" }, "Outline (px)", h("input", { type: "number", min: 0, max: 16, step: 1, value: val("outline"), disabled: busy,
        onchange: (e) => set("outline", e.target.value === "" ? "" : Number(e.target.value)) })),
      range("max_width", "Width", 0.4, 0.95, 0.01, (x) => `${Math.round(x * 100)}%`),
      range("y", "Middle at", 0.2, 0.8, 0.005, (x) => x.toFixed(2)),
      range("x", "Across", 0.3, 0.7, 0.005, (x) => x.toFixed(2)),
      h("label", { class: "look-label" }, "Text colour", h("input", { type: "color", value: val("color"), disabled: busy, onchange: (e) => set("color", e.target.value.toUpperCase()) })),
      h("label", { class: "look-label" }, "Outline colour", h("input", { type: "color", value: val("outline_color"), disabled: busy, onchange: (e) => set("outline_color", e.target.value.toUpperCase()) })),
      h("label", { class: "look-label" }, "Video length (s)", h("input", { type: "number", min: 3, max: 60, step: 0.5, value: UG.video.duration ?? 9, disabled: busy,
        onchange: (e) => { UG.video.duration = Number(e.target.value) || 9; ugCommit(); redraw(); const el = $(".ug-tl"); if (el) renderUgc(v.id); } }))),
    h("div", { class: "ug-row" }, reset,
      h("span", { class: "field-note" }, "The size fits itself to the text unless you turn Fit off. Under 38 px is hard to read on a phone; the editor tells you. The clip repeats back and forth to fill the length.")));
}

// A spoken line on a piece: the words, an ElevenLabs voice and when it starts.
function ugSayEditor(p) {
  const say = p.say || { text: "", voice: "", at: 0 };
  const voices = UG.voices || [];
  const sel = h("select", { "aria-label": "Voice of the spoken line",
    onchange: (e) => { p.say = { ...(p.say || { text: "" }), voice: e.target.value }; ugCommit(); } },
    h("option", { value: "" }, voices.length ? "Pick a voice" : "No voices (ElevenLabs key?)"),
    voices.map((vo) => h("option", { value: vo.voice_id || vo.id, selected: (vo.voice_id || vo.id) === say.voice }, vo.name)));
  return h("div", { class: "ug-say" },
    h("span", { class: "sec-label" }, "Spoken line (optional)"),
    h("textarea", { rows: 2, maxlength: 300, placeholder: "e.g. okay this app actually made me good at AI", "aria-label": "Spoken line",
      oninput: (e) => { p.say = { ...(p.say || {}), text: e.target.value }; ugCommit(); } }, say.text || ""),
    h("div", { class: "ug-row" }, sel,
      h("label", { class: "look-label" }, "Starts at (s)", h("input", { type: "number", min: 0, max: 30, step: 0.1, value: say.at ?? 0,
        onchange: (e) => { p.say = { ...(p.say || { text: "", voice: "" }), at: Number(e.target.value) || 0 }; ugCommit(); } }))),
    h("div", { class: "field-note" }, "The music dips under it. Each new line costs a few ElevenLabs characters, once; it is kept for next time."));
}

// ---- music, from the VidGen music library (tools/music_library) and your own tracks
const UG_LIC = { cleared: ["ok", "Cleared, credit needed"], platform: ["native", "TikTok-native: add in TikTok"], unverified: ["warn", "Copyrighted: check before posting"] };
function ugLicBadge(lic) {
  if (!lic) return h("span", { class: "ug-lic warn" }, "Licence unknown");
  const [cls, label] = UG_LIC[lic.class] || UG_LIC.unverified;
  return h("span", { class: `ug-lic ${cls}`, title: lic.label + (lic.credit ? `. Credit: ${lic.credit}` : "") }, label);
}
function ugPreviewTrack(file, start) {
  UG.audio = UG.audio || new Audio();
  const a = UG.audio;
  if (UG.audioFile === file && !a.paused) { a.pause(); UG.audioFile = null; return; }
  a.src = `/music-file/${encodeURIComponent(file)}`;
  a.onloadedmetadata = () => { try { a.currentTime = start || 0; } catch (e) { /* ignore */ } };
  a.play().catch(() => toast("Could not play the track", "bad"));
  UG.audioFile = file;
}

function ugMusicPanel(v, busy) {
  const m = { track: "", level: 0.18, start: 0, loop: true, fade_in: 0.3, fade_out: 0.8, duck: true, duck_level: 0.45, ...(v.music || {}) };
  const mix = { voice: 1, actor: 0.8, ...(v.mix || {}) };
  const lib = (UG.lib && UG.lib.tracks) || [];
  const own = ((UG.music && UG.music.tracks) || []).filter((t) => !lib.some((x) => x.file === t.name));
  const f = UG.musicFilter = UG.musicFilter || { text: "", category: "", mood: "", cleared: false };
  const setM = (ch, again = false) => { UG.video.music = { ...m, ...ch }; ugCommit(true); if (again) renderUgc(v.id); };
  const setMix = (ch) => { UG.video.mix = { ...mix, ...ch }; ugCommit(true); };
  const list = h("div", { class: "ug-tracks" });
  const draw = () => {
    const words = f.text.toLowerCase().split(/\s+/).filter(Boolean);
    const hits = lib.filter((t) => (!f.category || t.category === f.category) && (!f.mood || t.mood.includes(f.mood))
      && (!f.cleared || t.licence.class === "cleared")
      && words.every((w) => `${t.title} ${t.artist} ${t.category} ${t.mood.join(" ")}`.toLowerCase().includes(w)));
    list.replaceChildren(...hits.slice(0, 40).map((t) => h("div", { class: `ug-track${m.track === t.file ? " on" : ""}` },
      h("button", { class: "icon-btn", type: "button", title: "Listen", "aria-label": `Listen to ${t.title}`, onclick: () => ugPreviewTrack(t.file, 0) }, icon("play", 13)),
      h("span", { class: "ug-track-name" }, h("b", {}, t.title), h("span", { class: "muted" }, ` ${t.artist} · ${t.category}${t.under_dialogue === "yes" ? " · under talking" : ""}`)),
      ugLicBadge(t.licence),
      h("button", { class: "btn small", type: "button", disabled: busy, onclick: () => setM({ track: t.file, level: t.level ?? m.level }, true) },
        m.track === t.file ? "In use" : "Use"))),
      ...(hits.length ? [] : [h("div", { class: "muted" }, f.cleared ? "No cleared track matches. Untick \"Cleared only\" to see the rest (for your own accounts)." : "No track matches.")]));
  };
  draw();
  const cats = Object.keys((UG.lib && UG.lib.categories) || {});
  const moods = f.category ? (UG.lib.categories[f.category] || []) : [...new Set(Object.values((UG.lib && UG.lib.categories) || {}).flat())].sort();
  const info = v.music_info;
  const rng = (label, val, min, max, step, fmt, on) => {
    const out = h("span", { class: "muted" }, fmt(val));
    return h("label", { class: "look-label" }, h("span", {}, label, " ", out),
      h("input", { type: "range", min, max, step, value: val, disabled: busy, oninput: (e) => { out.textContent = fmt(Number(e.target.value)); }, onchange: (e) => on(Number(e.target.value)) }));
  };
  const pct = (x) => `${Math.round(x * 100)}%`;
  const sec = (x) => `${x.toFixed(1)} s`;
  return h("div", { class: "ug-music" },
    h("span", { class: "sec-label" }, "Music"),
    m.track ? h("div", { class: "ug-track on" },
      h("button", { class: "icon-btn", type: "button", title: "Listen from the start point", onclick: () => ugPreviewTrack(m.track, m.start) }, icon("play", 13)),
      h("span", { class: "ug-track-name" }, h("b", {}, info ? info.title : m.track), info ? h("span", { class: "muted" }, ` ${info.artist}`) : null),
      ugLicBadge(info && info.licence),
      h("button", { class: "link-btn", type: "button", disabled: busy, onclick: () => setM({ track: "" }, true) }, "No music"))
      : h("div", { class: "muted" }, "No music: the video's sound is the voice and clips only (add music in the app you post from)."),
    info && info.licence && info.licence.credit ? h("div", { class: "field-note" }, `Put this credit in the caption: ${info.licence.credit}`) : null,
    v.music_rights && v.music_rights.issues.length ? h("div", { class: "field-note warn" },
      `Checked again before posting: ${v.music_rights.issues.join("; ")}. Fine to make the video.`) : null,
    v.music_pick ? h("div", { class: "field-note" }, `Picked for this video: ${v.music_pick.title}${v.music_pick.why.length ? ` (${v.music_pick.why.join(", ")})` : ""}.`) : null,
    m.track ? h("div", { class: "ug-music-grid" },
      rng("Music level", m.level, 0, 1, 0.01, pct, (x) => setM({ level: x })),
      h("label", { class: "look-label" }, "Start in the track (s)", h("input", { type: "number", min: 0, max: 600, step: 0.1, value: m.start, disabled: busy, onchange: (e) => setM({ start: Number(e.target.value) || 0 }) })),
      rng("Fade in", m.fade_in, 0, 5, 0.1, sec, (x) => setM({ fade_in: x })),
      rng("Fade out", m.fade_out, 0, 5, 0.1, sec, (x) => setM({ fade_out: x })),
      h("label", { class: "ug-check" }, h("input", { type: "checkbox", checked: m.loop, disabled: busy, onchange: (e) => setM({ loop: e.target.checked }) }), "Loop if the video is longer"),
      h("label", { class: "ug-check" }, h("input", { type: "checkbox", checked: m.duck, disabled: busy, onchange: (e) => setM({ duck: e.target.checked }) }), "Dip under speech"),
      m.duck ? rng("Under speech", m.duck_level, 0, 1, 0.01, pct, (x) => setM({ duck_level: x })) : null) : null,
    h("div", { class: "ug-music-grid" },
      rng("Spoken lines", mix.voice, 0, 2, 0.05, pct, (x) => setMix({ voice: x })),
      rng("Clips' own sound", mix.actor, 0, 2, 0.05, pct, (x) => setMix({ actor: x }))),
    h("details", { class: "ug-lib", open: !m.track },
      h("summary", {}, m.track ? "Change the track" : "Pick a track"),
      h("div", { class: "ug-row" },
        h("input", { type: "search", placeholder: "Search title, artist, mood", value: f.text, "aria-label": "Search the music",
          oninput: (e) => { f.text = e.target.value; draw(); } }),
        h("select", { "aria-label": "Category", onchange: (e) => { f.category = e.target.value; f.mood = ""; renderUgc(v.id); } },
          h("option", { value: "" }, "Any category"), cats.map((c) => h("option", { value: c, selected: f.category === c }, c.replace("_", " ")))),
        h("select", { "aria-label": "Mood", onchange: (e) => { f.mood = e.target.value; draw(); } },
          h("option", { value: "" }, "Any mood"), moods.map((x) => h("option", { value: x, selected: f.mood === x }, x)))),
      h("label", { class: "ug-check" }, h("input", { type: "checkbox", checked: f.cleared, onchange: (e) => { f.cleared = e.target.checked; draw(); } }),
        "Only the CC BY tracks (optional filter)"),
      ugSuggest(v, f, busy, setM),
      list,
      own.length ? h("div", { class: "ug-row" }, h("select", { "aria-label": "Your own tracks", disabled: busy, onchange: (e) => { if (e.target.value) setM({ track: e.target.value }, true); } },
        h("option", { value: "" }, "Or one of your own tracks…"), own.map((t) => h("option", { value: t.name, selected: t.name === m.track }, t.title || t.name)))) : null,
      h("div", { class: "field-note" }, `${lib.length} library tracks downloaded (tools/music_library/sync.py --clips). Any of them can be used, by you or by a script; the badge is its licence, and the music is checked again before posting.`)));
}

// The tracks that best fit this video (hook, spoken lines, persona, length), from the whole library:
// the same ranking a script's music pick uses (ugc.pick_tracks).
function ugSuggest(v, f, busy, setM) {
  const out = h("div", { class: "ug-suggest" });
  const pace = h("select", { "aria-label": "Pace" }, [["", "Any pace"], ["fast", "Fast"], ["medium", "Medium"], ["slow", "Slow"]].map(([val, name]) => h("option", { value: val }, name)));
  const go = h("button", { class: "btn small", type: "button", disabled: busy, onclick: async () => {
    go.disabled = true;
    try {
      const q = new URLSearchParams({ category: f.category, mood: f.mood, pace: pace.value, search: f.text, cleared: f.cleared ? "true" : "false" });
      const r = await api("GET", `/api/ugc/${encodeURIComponent(v.id)}/music-suggest?${q}`);
      rows.replaceChildren(...r.tracks.map((t) => h("div", { class: "ug-track" },
        h("button", { class: "icon-btn", type: "button", title: "Listen", "aria-label": `Listen to ${t.title}`, onclick: () => ugPreviewTrack(t.file, 0) }, icon("play", 13)),
        h("span", { class: "ug-track-name" }, h("b", {}, t.title), h("span", { class: "muted" }, ` ${t.why.join(" · ") || t.category}`)),
        ugLicBadge(t.licence),
        h("button", { class: "btn small", type: "button", disabled: busy, onclick: () => setM({ track: t.file, level: t.level }, true) }, "Use"))));
    } catch (e) { toast(e.message, "bad"); }
    go.disabled = false;
  } }, "Suggest for this video");
  const rows = h("div", { class: "ug-tracks" });
  out.append(h("div", { class: "ug-row" }, go, pace, h("span", { class: "muted" }, "ranks the whole library by the hook, mood, pace and account")), rows);
  return out;
}

// ---- templates: keep a video's settings to start the next one from
function ugTemplatesPanel(v, busy) {
  const list = UG.templates || [];
  const name = h("input", { type: "text", placeholder: "Template name", maxlength: 80, "aria-label": "Template name" });
  const pick = h("select", { "aria-label": "Template" }, list.length ? list.map((t) => h("option", { value: t.id }, `${t.name}${t.shipped ? "" : " (yours)"}`))
    : h("option", { value: "" }, "No templates yet"));
  const apply = (part) => async () => {
    if (!pick.value) return;
    try { await ugCommit(true); UG.video = await api("POST", `/api/ugc/${encodeURIComponent(v.id)}/apply-template`, { template: pick.value, part }); UG.sel = 0; renderUgc(v.id); }
    catch (e) { toast(e.message, "bad"); }
  };
  return h("details", { class: "ug-templates" }, h("summary", { class: "sec-label" }, "Templates"),
    h("div", { class: "ug-row" }, pick),
    h("div", { class: "ug-row" },
      h("button", { class: "btn small", type: "button", disabled: busy || !list.length, onclick: apply("all") }, "Use all"),
      h("button", { class: "btn small ghost", type: "button", disabled: busy || !list.length, onclick: apply("sound") }, "Sound only"),
      h("button", { class: "btn small ghost", type: "button", disabled: busy || !list.length, onclick: apply("text") }, "Text only")),
    h("div", { class: "ug-row" }, name, h("button", { class: "btn small ghost", type: "button", onclick: async () => {
      if (!name.value.trim()) { name.focus(); return; }
      try { await ugCommit(true); const r = await api("POST", `/api/ugc/${encodeURIComponent(v.id)}/template`, { name: name.value });
        UG.templates = r.templates; toast("Template saved"); renderUgc(v.id); } catch (e) { toast(e.message, "bad"); } } }, "Save this video as a template")));
}

// The open piece: what it shows, where it starts and how long it runs, and its text.
function ugPieceEditor(v, busy) {
  const tl = ugTimeline();
  if (!tl.length) return h("section", { class: "card-sec" }, h("div", { class: "muted" }, "Add a piece to start."));
  UG.sel = Math.max(0, Math.min(UG.sel ?? 0, tl.length - 1));
  const i = UG.sel, p = tl[i];
  const num = (key, label, min, max, step, placeholder) => h("label", { class: "look-label" }, label,
    h("input", { type: "number", min, max, step, value: p[key] ?? "", placeholder,
      oninput: (e) => { p[key] = e.target.value === "" ? null : Number(e.target.value); ugCommit(); } }));
  const redraw = (full) => {
    if (full) { const el = $("#ug-piece"); if (el) el.replaceWith(ugPieceEditor(UG.video, busy)); return; }
    if (UG.stageDraw) UG.stageDraw();
    const ov = (p.overlays || [])[UG.ovSel];
    if (ov && ov.text) ugLayer(ov, p.type, p.file, ugLayout(p)).then((L) => {
      const el = document.getElementById(`ug-ov-warn-${UG.ovSel}`);
      if (el) el.replaceChildren(...[...(L.problems || []), ...(L.warnings || [])].map((w) => h("div", { class: "field-note warn" }, `This text ${w}.`)));
    }).catch(() => {});
  };
  UG.redrawPiece = () => redraw(true);
  const text = h("div", { class: "ug-part-fields" },
    h("div", { class: "look-stat" },
      num("start", "Start at (s)", 0, 600, 0.1, "0"),
      num("seconds", ugSpeed(p) === 1 ? "Show for (s)" : "Clip length (s)", 0.3, 30, 0.1, p.loop && p.loop !== "off" && ugIsWall() ? "fills the video" : p.type === "reaction" ? "the whole clip" : "4")),
    p.type === "demo" ? h("div", { class: "ug-row" },
      h("label", { class: "look-label" }, "Layout", h("select", { onchange: (e) => { p.layout = e.target.value; ugCommit(); redraw(true); } },
        [["full", "Full screen (as filmed)"], ["header", "Text band on top (clip pushed down)"], ["framed", "Framed: smaller clip, text above"]].map(([val, label]) => h("option", { value: val, selected: (p.layout || "full") === val }, label)))),
      p.layout === "header" ? h("label", { class: "look-label" }, "Text band", h("input", { type: "range", min: 0.1, max: 0.3, step: 0.01, value: p.header ?? 0.18,
        onchange: (e) => { p.header = Number(e.target.value); ugCommit(); redraw(true); } })) : null,
      p.layout === "framed" ? h("label", { class: "look-label" }, "Clip size", h("input", { type: "range", min: 0.5, max: 0.95, step: 0.01, value: p.frame_scale ?? 0.72,
        onchange: (e) => { p.frame_scale = Number(e.target.value); ugCommit(); redraw(true); } })) : null,
      p.layout === "framed" ? h("label", { class: "look-label" }, "Clip top", h("input", { type: "range", min: 0.12, max: 0.5, step: 0.01, value: p.frame_y ?? 0.25,
        onchange: (e) => { p.frame_y = Number(e.target.value); ugCommit(); redraw(true); } })) : null) : null,
    p.type === "demo" && ugDemoOf(p.file) && ugDemoOf(p.file).kind === "lib" && !ugDemoOf(p.file).text_zone && !["framed", "header"].includes(p.layout)
      ? h("div", { class: "field-note warn" }, "This screen has no empty band: put the text in a gap (between the question and the answers, under the score) and check the exact frame.") : null,
    ugSpeedControl(v, p),
    h("label", { class: "look-label" }, "Repeat the clip", h("select", { "aria-label": "Repeat the clip",
      onchange: (e) => { if (e.target.value === "off") delete p.loop; else p.loop = e.target.value; ugCommit(); renderUgc(v.id); } },
      [["off", "No: play it once"], ["pingpong", "Back and forth (no jump)"], ["loop", "From the start again"]]
        .map(([val, label]) => h("option", { value: val, selected: (p.loop || "off") === val }, label)))),
    h("label", { class: "ug-check" }, h("input", { type: "checkbox", checked: !!p.actor_audio,
      onchange: (e) => { p.actor_audio = e.target.checked; ugCommit(); } }), "Keep this clip's own sound"),
    h("span", { class: "sec-label" }, "Text on this piece"),
    ugOverlayEditor(v, i, p, redraw),
    h("div", { class: "field-note" }, "Snapchat Classic, TikTok Classic and TikTok Background look like the apps' own text tools. Text is separate from speech."),
    ugSayEditor(p));
  if (p.type === "reaction") {
    const preview = p.clip
      ? h("video", { class: "ug-chosen", src: `/vr/preview/${encodeURIComponent(p.clip)}`, poster: `/vr/poster/${encodeURIComponent(p.clip)}`, muted: true, loop: true, autoplay: true, playsinline: true })
      : h("div", { class: "ug-chosen ug-empty" }, "No reaction yet");
    if (preview.tagName === "VIDEO") preview.muted = true;
    return h("section", { class: "card-sec ug-part", id: "ug-piece" },
      h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, `Piece ${i + 1} · Reaction`),
        h("button", { class: "btn small", type: "button", disabled: busy, onclick: () => { UG.pick = !UG.pick; renderUgc(v.id); } }, p.clip ? "Change the reaction" : "Pick a reaction")),
      UG.pick || !p.clip ? ugPicker(v, i) : null,
      h("div", { class: "ug-part-body" }, p.clip ? ugStage(v, i, p) : preview, text));
  }
  const list = UG.demos || [];
  const chosen = ugDemoOf(p.file);
  const upload = h("input", { type: "file", accept: "video/mp4,video/quicktime,.mp4,.mov", class: "hidden-file",
    onchange: async (e) => {
      const f = e.target.files[0]; if (!f) return;
      toast("Adding the demo video…");
      try { const r = await api("POST", "/api/ugc/demos", { filename: f.name, file: await readFile(f) }); UG.demos = r.demos;
        p.file = r.added.id; await ugCommit(true); renderUgc(v.id); }
      catch (err) { toast(err.message, "bad"); }
    } });
  // Which clips to show: one category of the approved Iro 4.0 library, your own, or the
  // legacy Iro 3.x screen recordings (kept apart so they are never picked by mistake).
  const cats = [...new Set(list.filter((d) => d.kind === "lib").map((d) => d.category).filter(Boolean))];
  UG.demoFilter = UG.demoFilter || (cats.length ? "lib" : "all");
  const shown = list.filter((d) => UG.demoFilter === "all" ? d.kind !== "app"
    : UG.demoFilter === "lib" ? d.kind === "lib" : UG.demoFilter === "mine" ? d.kind === "mine"
    : UG.demoFilter === "legacy" ? d.kind === "app" : d.kind === "lib" && d.category === UG.demoFilter);
  const filter = h("select", { "aria-label": "Which demo clips to show", onchange: (e) => { UG.demoFilter = e.target.value; renderUgc(v.id); } },
    [["lib", "Iro 4.0 library (all)"], ...cats.map((c) => [c, `Iro 4.0: ${c}`]), ["mine", "Your demo videos"], ["all", "4.0 library and yours"], ["legacy", "Legacy: Iro 3.x screens"]]
      .map(([val, label]) => h("option", { value: val, selected: UG.demoFilter === val }, label)));
  const tagOf = (d) => d.kind === "lib" ? `${d.title}${d.theme === "dark" ? " · dark" : ""}` : d.kind === "mine" ? d.title : `Legacy 3.x: ${d.title}`;
  const tiles = shown.map((d) => h("button", { type: "button", class: `ug-demo${p.file === d.id ? " on" : ""}${d.kind === "app" ? " legacy" : ""}`,
    title: `${d.title} · ${Math.round(d.seconds)} s${d.feature ? ` · ${d.feature}` : ""}${(d.uses || []).length ? `\nGood for: ${d.uses.join(", ")}` : ""}`,
    "aria-pressed": String(p.file === d.id), onclick: async () => { p.file = d.id; p.start = 0; await ugCommit(true); renderUgc(v.id); } },
    d.thumb ? h("img", { src: `/demo-thumb/${encodeURIComponent(d.thumb)}`, alt: "", loading: "lazy" })
      : h("video", { src: `${d.url}#t=0.5`, muted: true, preload: "metadata", playsinline: true }),
    h("span", { class: "ug-clip-tag" }, tagOf(d))));
  return h("section", { class: "card-sec ug-part", id: "ug-piece" },
    h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, `Piece ${i + 1} · App clip`),
      h("button", { class: "link-btn", type: "button", onclick: () => upload.click() }, "Add a demo video"), upload),
    list.length ? h("div", { class: "ug-demo-filter" }, filter, h("span", { class: "muted" }, `${shown.length} ${shown.length === 1 ? "clip" : "clips"}`)) : null,
    list.length ? h("div", { class: `ug-grid ug-demos${chosen ? " small" : ""}` }, tiles) : h("div", { class: "muted" }, "No demo videos yet. Add one, or drop .mp4 files in assets/demos."),
    chosen && chosen.kind === "app" ? h("div", { class: "field-note warn" }, "This is a legacy Iro 3.x screen recording. The Iro 4.0 library has the current app.") : null,
    chosen ? h("div", { class: "ug-part-body" }, h("div", { class: "ug-player" }, ugStage(v, i, p),
      h("span", { class: "muted ug-count" }, `${chosen.title}: ${chosen.seconds.toFixed(1)} s long${chosen.theme ? ` · ${chosen.theme}` : ""}`),
      (chosen.flags || []).length ? h("div", { class: "field-note" }, `Shows ${chosen.flags.join(", ")}`) : null), text) : null);
}

// Playback speed of one piece: presets 0.5x-4x or any value between, with the trimmed length and
// the length it plays for. Text timings, spoken lines and the clip's own sound follow the played time.
function ugSpeedControl(v, p) {
  const sp = ugSpeed(p);
  const custom = !UG_SPEEDS.includes(sp);
  const set = async (x) => { x = Math.round(Math.max(0.5, Math.min(4, x)) * 100) / 100;
    if (x === 1) delete p.speed; else p.speed = x; UG.stageT = 0;
    try { await ugCommit(true); } catch (e) { toast(e.message, "bad"); } renderUgc(v.id); };
  const filling = !p.seconds && ugIsWall() && p.loop && p.loop !== "off";
  const src = ugPieceSource(p), out = ugPieceSeconds(p);
  const info = filling ? `Fills the video; the clip plays ${sp}x as fast`
    : `Original ${src.toFixed(1)} s · ${sp}x · plays ${out.toFixed(1)} s`;
  return h("div", { class: "ug-speed" },
    h("label", { class: "look-label" }, "Speed", h("select", { "aria-label": "Playback speed",
      onchange: (e) => { if (e.target.value === "custom") { UG.speedCustom = true; renderUgc(v.id); } else { UG.speedCustom = false; set(Number(e.target.value)); } } },
      UG_SPEEDS.map((x) => h("option", { value: x, selected: !custom && !UG.speedCustom && x === sp }, x === 1 ? "1x (as filmed)" : `${x}x`)),
      h("option", { value: "custom", selected: custom || !!UG.speedCustom }, "Custom…"))),
    custom || UG.speedCustom ? h("label", { class: "look-label" }, "Custom (0.5-4)", h("input", { type: "number", min: 0.5, max: 4, step: 0.05, value: sp,
      "aria-label": "Custom playback speed", onchange: (e) => { if (e.target.value !== "") set(Number(e.target.value)); } })) : null,
    h("span", { class: "muted ug-speed-info" }, info));
}

// ---- posting through Post Bridge
const UG_PLATFORM = { tiktok: "TikTok", instagram: "Instagram", youtube: "YouTube", facebook: "Facebook", twitter: "X",
  linkedin: "LinkedIn", threads: "Threads", bluesky: "Bluesky", pinterest: "Pinterest", google_business: "Google" };
function ugPostPrefs() {
  try { return JSON.parse(localStorage.getItem("vidgen.post") || "{}"); } catch { return {}; }
}
function ugPostPanel(v, busy) {
  const box = h("section", { class: "ug-post", "aria-label": "Post" }, h("div", { class: "sec-head" }, h("span", { class: "sec-label" }, "Post"),
    v.made ? h("button", { class: "link-btn", type: "button", title: "Show accounts you just connected in Post Bridge",
      onclick: async (e) => { e.target.disabled = true;
        try { UG.accounts = await api("GET", "/api/postbridge/accounts?refresh=true"); renderUgc(v.id); }
        catch (err) { toast(err.message, "bad"); e.target.disabled = false; } } }, "Reload accounts") : null));
  if (!v.made) { box.append(h("div", { class: "muted" }, v.video ? "Make the video again first: it changed." : "Make the video first.")); return box; }
  const prefs = ugPostPrefs();
  const f = { accounts: new Set(prefs.accounts || []), caption: "", tiktok_draft: prefs.tiktok_draft !== false, ai_label: !!prefs.ai_label,
    when: "now", at: "", youtube_title: "", music_ok: false };
  const mr = v.music_rights || { issues: [], credit: "" };
  const body = h("div", { class: "ug-post-body" }, h("span", { class: "muted" }, h("span", { class: "spin" }), " Loading your accounts…"));
  box.append(body);
  const draw = (accs) => {
    const ids = new Set(accs.map((a) => a.id));
    f.accounts = new Set([...f.accounts].filter((i) => ids.has(i)));
    const picked = () => accs.filter((a) => f.accounts.has(a.id));
    const has = (pl) => picked().some((a) => a.platform === pl);
    const count = h("span", { class: "muted ug-count" });
    const go = h("button", { class: "btn primary", type: "button", disabled: busy });
    const extra = h("div", { class: "ug-post-extra" });
    const refresh = () => {
      count.textContent = `${f.caption.length} / 2200`;
      count.classList.toggle("warn", f.caption.length > 2200);
      go.textContent = f.when === "later" ? "Schedule" : has("tiktok") && f.tiktok_draft && picked().length === 1 ? "Send to TikTok drafts" : "Post";
      const credit = mr.credit && !f.caption.toLowerCase().includes(mr.credit.split(" by ")[0].replace(/"/g, "").toLowerCase());
      const issues = [...mr.issues.filter((x) => !x.startsWith("the caption needs")), ...(credit ? [`the caption needs the credit line: ${mr.credit}`] : [])];
      go.disabled = busy || !f.accounts.size || !f.caption.trim() || f.caption.length > 2200 || (f.when === "later" && !f.at) || (issues.length && !f.music_ok);
      extra.replaceChildren(...[
        issues.length ? h("div", { class: "ug-rights" }, h("span", { class: "sec-label" }, "Music rights"),
          ...issues.map((x) => h("div", { class: "field-note warn" }, x)),
          h("label", { class: "ug-check" }, h("input", { type: "checkbox", checked: f.music_ok, onchange: (e) => { f.music_ok = e.target.checked; refresh(); } }),
            "I've checked the music for these accounts")) : null,
        has("tiktok") ? h("label", { class: "ug-check" }, h("input", { type: "checkbox", checked: f.tiktok_draft, onchange: (e) => { f.tiktok_draft = e.target.checked; refresh(); } }),
          "TikTok: send to drafts (you add the sound in the app and post it)") : null,
        has("youtube") ? h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "YouTube title"),
          h("input", { type: "text", maxlength: 100, value: f.youtube_title, placeholder: "Default: the caption's first line", oninput: (e) => { f.youtube_title = e.target.value; } })) : null,
        h("label", { class: "ug-check" }, h("input", { type: "checkbox", checked: f.ai_label, onchange: (e) => { f.ai_label = e.target.checked; } }),
          "Add the platforms' AI-generated label")].filter(Boolean));
    };
    const accRows = accs.length ? accs.map((a) => h("label", { class: `ug-acc${a.needs_reconnect ? " off" : ""}`, title: a.needs_reconnect ? "Reconnect this account in Post Bridge" : "" },
      h("input", { type: "checkbox", checked: f.accounts.has(a.id), disabled: a.needs_reconnect,
        onchange: (e) => { if (e.target.checked) f.accounts.add(a.id); else f.accounts.delete(a.id); refresh(); } }),
      h("span", { class: "ug-acc-pl" }, UG_PLATFORM[a.platform] || a.platform), h("span", { class: "ug-acc-name" }, `@${a.username}`),
      a.needs_reconnect ? h("span", { class: "field-note warn" }, "reconnect") : null))
      : [h("div", { class: "muted" }, "No accounts connected in Post Bridge yet.")];
    const caption = h("textarea", { rows: 4, maxlength: 2400, placeholder: "The caption. Hashtags at the end.", "aria-label": "Caption",
      oninput: (e) => { f.caption = e.target.value; refresh(); } });
    const at = h("input", { type: "datetime-local", "aria-label": "When to post", hidden: true, oninput: (e) => { f.at = e.target.value; refresh(); } });
    const when = h("div", { class: "ug-styles", role: "radiogroup", "aria-label": "When" },
      [["now", "Now"], ["later", "Schedule"]].map(([id, name]) => h("button", { type: "button", role: "radio", class: `chip${f.when === id ? " on" : ""}`,
        "aria-checked": String(f.when === id), onclick: (e) => {
          f.when = id; at.hidden = id !== "later";
          e.currentTarget.parentNode.querySelectorAll(".chip").forEach((b) => { b.classList.toggle("on", b === e.currentTarget); b.setAttribute("aria-checked", String(b === e.currentTarget)); });
          refresh(); } }, name)));
    go.onclick = async () => {
      const list = picked().map((a) => `${UG_PLATFORM[a.platform] || a.platform} @${a.username}`);
      const draftOnly = has("tiktok") && f.tiktok_draft;
      let whenIso = null;
      if (f.when === "later") { const t = new Date(f.at); if (isNaN(t)) { toast("Pick a date and time", "bad"); return; } whenIso = t.toISOString(); }
      if (!await confirmDialog({ title: f.when === "later" ? "Schedule this video?" : "Post this video?",
        text: `${list.join(", ")}.${draftOnly ? " TikTok gets it as a draft to finish in the app." : ""}${whenIso ? ` Going out ${new Date(f.at).toLocaleString()}.` : picked().some((a) => a.platform !== "tiktok" || !f.tiktok_draft) ? " It goes public right away." : ""}`,
        ok: f.when === "later" ? "Schedule" : "Post" })) return;
      try { localStorage.setItem("vidgen.post", JSON.stringify({ accounts: [...f.accounts], tiktok_draft: f.tiktok_draft, ai_label: f.ai_label })); } catch {}
      go.disabled = true;
      try {
        await api("POST", `/api/ugc/${encodeURIComponent(v.id)}/post`, { caption: f.caption.trim(), accounts: [...f.accounts], scheduled_at: whenIso,
          tiktok_draft: f.tiktok_draft, ai_label: f.ai_label, youtube_title: f.youtube_title.trim(), music_ok: f.music_ok });
        toast("Uploading to Post Bridge…"); refreshJobs(); renderUgc(v.id);
      } catch (e) { toast(e.message, "bad"); go.disabled = false; }
    };
    body.replaceChildren(h("div", { class: "ug-accs" }, accRows), h("label", { class: "ct-field" }, h("span", { class: "sec-label" }, "Caption"), caption), count,
      when, at, extra, h("div", { class: "ct-actions" }, go));
    refresh();
  };
  (UG.accounts ? Promise.resolve(UG.accounts) : api("GET", "/api/postbridge/accounts").then((r) => { UG.accounts = r; return r; }))
    .then((r) => {
      if (!r.has_key) { body.replaceChildren(h("div", { class: "muted" }, "Add your Post Bridge key to .env:  POSTBRIDGE_API_KEY=...  then restart VidGen.")); return; }
      draw(r.accounts);
    }).catch((e) => body.replaceChildren(h("div", { class: "notice bad" }, e.message)));
  const posts = v.posts || [];
  if (v.post_error) box.append(h("div", { class: "field-note warn" }, `Last post failed: ${v.post_error}`));
  if (posts.length) box.append(h("div", { class: "ug-posts" }, h("span", { class: "sec-label" }, "Sent"), posts.map((p) =>
    h("div", { class: "ug-sent" },
      h("span", {}, (p.accounts || []).map((a) => `${UG_PLATFORM[a.platform] || a.platform} @${a.username}`).join(", ")),
      h("span", { class: "muted" }, `${p.tiktok_draft ? "TikTok draft · " : ""}${p.status || "sent"}${p.scheduled_at ? ` · ${new Date(p.scheduled_at).toLocaleString()}` : ""}`),
      (p.results || []).filter((r) => r.url).map((r) => h("a", { href: r.url, target: "_blank", rel: "noopener" }, "Open")),
      (p.results || []).filter((r) => r.error).map((r) => h("span", { class: "field-note warn" }, String(r.error))),
      h("span", { class: "ug-sent-actions" },
        p.dashboard_url ? h("a", { href: p.dashboard_url, target: "_blank", rel: "noopener", class: "link-btn" }, "Post Bridge") : null,
        h("button", { class: "link-btn", type: "button", onclick: async () => { try { UG.video = await api("GET", `/api/ugc/${encodeURIComponent(v.id)}/posts/${encodeURIComponent(p.id)}`); renderUgc(v.id); } catch (e) { toast(e.message, "bad"); } } }, "Check"))))));
  return box;
}

function ugDrawStatus() {
  const v = UG.video; const box = $("#ug-status"); if (!v || !box) return;
  box.replaceChildren(...[h("span", { class: "muted" }, ugState(v)),
    v.problems && v.problems.length ? h("span", { class: "field-note warn" }, v.problems.join("; ")) : null,
    v.warnings && v.warnings.length ? h("details", { class: "ug-warn" }, h("summary", {}, `${v.warnings.length} to check`),
      v.warnings.map((w) => h("div", { class: "field-note" }, w))) : null].filter(Boolean));
}

async function renderUgc(id) {
  ugStop();
  const main = $("#main");
  if (!UG.video || UG.video.id !== id) main.replaceChildren(h("div", { class: "empty" }, h("span", { class: "spin" }), "  Loading…"));
  try {
    const [v] = await Promise.all([api("GET", `/api/ugc/${encodeURIComponent(id)}`), ugPersonas().catch(() => []), ugDemos(),
      UG.voices ? null : api("GET", "/api/voices").then((r) => { UG.voices = r.voices || []; }).catch(() => { UG.voices = []; }),
      UG.music ? null : api("GET", "/api/music").then((r) => { UG.music = r; }).catch(() => { UG.music = { tracks: [] }; }),
      UG.lib ? null : api("GET", "/api/ugc/music-library").then((r) => { UG.lib = r; }).catch(() => { UG.lib = { tracks: [], categories: {} }; }),
      UG.textPresets ? null : api("GET", "/api/ugc/text-presets").then((r) => { UG.textPresets = r; }).catch(() => {}),
      UG.templates ? null : api("GET", "/api/ugc/templates").then((r) => { UG.templates = r.templates; }).catch(() => { UG.templates = []; })]);
    UG.video = v;
  } catch (e) {
    if (ugOn(id)) main.replaceChildren(h("div", { class: "empty" }, `${e.message}. `, h("a", { href: "#/ugc", class: "muted" }, "Back to UGC videos")));
    return;
  }
  if (!ugOn(id)) return;
  const v = UG.video;
  if (UG.selFor !== id) { UG.selFor = id; UG.sel = 0; UG.pick = false; }
  const busy = !!v.job;
  const make = h("button", { class: "btn primary", type: "button", disabled: busy },
    busy ? [h("span", { class: "spin" }), " Making…"] : v.made ? "Make it again" : "Make the video");
  make.onclick = async () => {
    clearTimeout(UG.saveTimer);
    make.disabled = true;
    try { UG.video = await api("PUT", `/api/ugc/${encodeURIComponent(id)}`, ugBody());
      await api("POST", `/api/ugc/${encodeURIComponent(id)}/render`); refreshJobs(); renderUgc(id); }
    catch (e) { toast(e.message, "bad"); make.disabled = false; }
  };
  const persona = h("select", { "aria-label": "Persona for this video", disabled: busy,
    onchange: async (e) => {
      try { UG.video = await api("PUT", `/api/ugc/${encodeURIComponent(id)}`, { persona: e.target.value }); } catch (err) { toast(err.message, "bad"); }
      UG.emotion = ""; UG.pick = false; renderUgc(id); } },
    (UG.personas || []).map((p) => h("option", { value: p.slug, selected: p.slug === v.persona }, p.name)));
  main.replaceChildren(h("div", { class: "view studio ct ug" },
    h("a", { class: "ct-back muted", href: "#/ugc" }, "‹ UGC videos"),
    h("div", { class: "studio-head" },
      h("div", {}, h("h1", {}, v.name), v.format === "wall_of_text" ? h("div", { class: "muted" }, "Wall of Text") : null,
        h("div", { id: "ug-status", class: "ug-status" })),
      h("div", { class: "ug-head-actions" },
        h("label", { class: "look-label" }, "Persona", persona),
        h("button", { class: "btn ghost small", type: "button", disabled: busy, onclick: async () => {
          if (!await confirmDialog({ title: "Delete this video?", text: "Its settings and the finished video are removed. Your demo videos and the downloaded clips stay.", ok: "Delete", danger: true })) return;
          try { await api("DELETE", `/api/ugc/${encodeURIComponent(id)}`); UG.video = null; UG.home = null; location.hash = "#/ugc"; } catch (e) { toast(e.message, "bad"); } } }, icon("trash", 14), " Delete"))),
    h("div", { class: "ug-layout" },
      h("div", { class: "ug-parts" }, ugIsWall() ? ugWallPanel(v, busy) : null, ugTimelineStrip(v, busy), ugPieceEditor(v, busy)),
      h("aside", { class: "ug-out card-sec" },
        h("span", { class: "sec-label" }, "The video"),
        v.video ? h("video", { class: "ug-final", src: v.video, controls: true, playsinline: true, preload: "metadata" }) : h("div", { class: "ug-final ug-empty" }, "Not made yet"),
        h("div", { class: "ct-actions" }, make,
          v.video ? h("a", { class: "btn", href: v.video.split("?")[0], download: `${v.name.replace(/[^\w -]+/g, "").trim() || "ugc"}.mp4` }, icon("download", 14), " Download") : null),
        v.stale ? h("div", { class: "field-note warn" }, "You changed it since this video was made: make it again to see the change.") : null,
        v.error ? h("div", { class: "field-note warn" }, v.error) : null,
        ugMusicPanel(v, busy),
        ugTemplatesPanel(v, busy),
        ugPostPanel(v, busy)))));
  ugDrawStatus();
  if (busy) UG.timer = setTimeout(() => { if (ugOn(id)) renderUgc(id); }, 2500);
}
