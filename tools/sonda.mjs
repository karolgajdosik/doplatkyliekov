// dočasná sonda: snímky mapy a lišty naostro + časy načítania podkladov (po použití sa zmaže)
import { chromium } from 'playwright';
import fs from 'fs';
fs.mkdirSync('raw', { recursive: true });
const b = await chromium.launch();
const log = [];
for (const [theme, w, h] of [['dark', 1744, 900], ['light', 1744, 900], ['dark', 1366, 768], ['dark', 390, 844]]) {
  const ctx = await b.newContext({ viewport: { width: w, height: h } });
  await ctx.addInitScript(t => { try { localStorage.setItem('zobrazenie.v1', JSON.stringify({ t })); } catch (e) {} }, theme);
  const pg = await ctx.newPage();
  const tiles = [];
  pg.on('requestfinished', async r => { if (/openfreemap|openstreetmap/.test(r.url())) { const t = r.timing(); tiles.push(Math.round(t.responseEnd)); } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  const t0 = Date.now();
  await pg.goto('https://doplatkyliekov.sk/lekarne/', { waitUntil: 'load' });
  await pg.waitForFunction(() => document.querySelector('.mapa-map.ready'), null, { timeout: 30000 });
  const tReady = Date.now() - t0;
  await pg.waitForTimeout(4000);
  const tag = `${theme}-${w}`;
  await pg.screenshot({ path: `raw/${tag}.png` });
  // posun a priblíženie
  const m = await pg.$('.mapa-map'); const bb = await m.boundingBox();
  const t1 = Date.now();
  await pg.mouse.move(bb.x + bb.width * .6, bb.y + bb.height / 2); await pg.mouse.wheel(0, -600);
  await pg.waitForTimeout(2500);
  await pg.screenshot({ path: `raw/${tag}-zoom.png` });
  const info = await pg.evaluate(() => ({ cls: document.querySelector('.mapa-map').className, nav: [...document.querySelectorAll('.top-nav a')].map(a => a.textContent.trim() + (getComputedStyle(a).visibility === 'hidden' ? '(skryté)' : '')).join(', ') }));
  log.push({ tag, tReady, tiles: tiles.length, tileMax: Math.max(0, ...tiles), tileMed: tiles.sort((a, b) => a - b)[tiles.length >> 1], zoomWait: Date.now() - t1, errs, ...info });
  await ctx.close();
}
fs.writeFileSync('raw/log.json', JSON.stringify(log, null, 1));
await b.close();
