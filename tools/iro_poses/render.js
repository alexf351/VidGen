#!/usr/bin/env node
// Renders extra Iro 4.0 poses for the penguin format straight from the app's own rig, framed
// exactly like the app's share stills (assets/mascot-4.0/{rank}-{pose}.png), so they sit beside
// the six stills that came from the app. Nothing is redrawn: rigSvg is the app's renderer.
//
//   NODE_PATH=<dir with typescript + pngjs>:<global node_modules with playwright> \
//     node tools/iro_poses/render.js /path/to/kiro-app [pose,pose...]
const fs = require('fs');
const path = require('path');
const kiro = path.resolve(process.argv[2] || '../kiro-app');
const R = require(path.join(kiro, 'scripts/render-iro-v2.js'));
const { rigSvg, frameAt, RIG, POSE } = R;
const MS = POSE.IRO_ACTION_MS;
const PX = 640;
// pose name in VidGen -> the rig frame. Held poses are the authored pose at rest; the others are
// one frame of an app action, picked from a contact sheet.
const POSES = {
  notes: () => [frameAt('hold', 0, false, 'notes'), 'notes'],
  teach: () => [frameAt('hold', 0, false, 'teaching'), 'teaching'],
  read: () => [frameAt('hold', 0, false, 'reading'), 'reading'],
  laptop: () => [frameAt('hold', 0, false, 'typing'), 'typing'],
  think: () => [frameAt('think', MS.think * 0.5, false), null],
  surprised: () => [frameAt('surprised', MS.surprised * 0.3, false), null],
  talk: () => [frameAt('talk', MS.talk * 0.4, false), null],
  encourage: () => [frameAt('encourage', MS.encourage * 0.5, false), null],
};
const RANKS = ['bronze', 'silver', 'gold', 'platinum', 'diamond', 'iridescent'];
const FRAME = { bottom: 1199, top: 16, topIridescent: -64 };
function viewBox(tier) {
  const top = tier === 'iridescent' ? FRAME.topIridescent : FRAME.top;
  const side = FRAME.bottom - top;
  return [620 - side / 2, top, side, side];
}
(async () => {
  const only = process.argv[3] ? process.argv[3].split(',') : null;
  const out = path.join(__dirname, '..', '..', 'assets', 'mascot-4.0');
  const { chromium } = require('playwright');
  const { PNG } = require('pngjs');
  const b = await chromium.launch();
  const pg = await b.newPage();
  for (const [name, make] of Object.entries(POSES)) {
    if (only && !only.includes(name)) continue;
    const [frame, prop] = make();
    for (const tier of RANKS) {
      const svg = rigSvg(frame, { lit: true, rank: tier, body: RIG.IRO_PREFERRED_BODY_PALETTE, uid: 'p', headroom: true, prop })
        .replace(/viewBox="[^"]*"/, `viewBox="${viewBox(tier).join(' ')}"`);
      const res = await pg.evaluate(async ({ svg, R }) => {
        const img = new Image();
        img.src = URL.createObjectURL(new Blob([svg.replace('<svg ', `<svg width="${R}" height="${R}" `)], { type: 'image/svg+xml' }));
        await img.decode();
        const c = document.createElement('canvas'); c.width = R; c.height = R;
        const x = c.getContext('2d'); x.imageSmoothingQuality = 'high'; x.drawImage(img, 0, 0, R, R);
        const d = x.getImageData(0, 0, R, R).data;
        let edge = 0;
        for (let y = 0; y < R; y++) for (let i = 0; i < R; i++) {
          if (d[(y * R + i) * 4 + 3] > 8 && (y < 2 || y > R - 3 || i < 2 || i > R - 3)) edge++;
        }
        return { url: c.toDataURL('image/png'), edge };
      }, { svg, R: PX });
      if (res.edge > 0) throw new Error(`${tier}-${name}: ${res.edge} px touch the frame edge (clipped)`);
      let bytes = Buffer.from(res.url.split(',')[1], 'base64');
      bytes = PNG.sync.write(PNG.sync.read(bytes), { deflateLevel: 9, filterType: -1 });
      fs.writeFileSync(path.join(out, `${tier}-${name}.png`), bytes);
      console.log(`${tier}-${name}.png ${bytes.length} bytes`);
    }
  }
  await b.close();
})().catch((e) => { console.error(e.message); process.exit(1); });
