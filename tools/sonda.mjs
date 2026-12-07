// dočasná sonda: karta lekárne naostro (po použití sa zmaže)
import { chromium } from 'playwright';
import fs from 'fs';
fs.mkdirSync('raw', { recursive: true });
const b = await chromium.launch();
for (const [w, h] of [[1440, 900], [390, 844]]) {
  const pg = await b.newPage({ viewport: { width: w, height: h } });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto('https://doplatkyliekov.sk/lekarne/', { waitUntil: 'load' });
  await pg.waitForSelector('.ms-mesta button'); await pg.waitForTimeout(2500);
  await pg.evaluate(() => document.querySelector('#lek-root').scrollIntoView());
  await pg.locator('.ms-mesta button').nth(3).dispatchEvent('click'); await pg.waitForTimeout(3000);
  const idx = await pg.evaluate(() => [...document.querySelectorAll('.mapa-item')].findIndex(li => /Otvorené/.test(li.textContent)));
  await pg.locator('.mapa-item .mapa-main').nth(Math.max(0, idx)).dispatchEvent('click'); await pg.waitForTimeout(5000);
  if (w < 500) await pg.evaluate(() => { const s = document.getElementById('lek-sheet'); });
  await pg.screenshot({ path: `raw/karta-${w}.png` });
  fs.writeFileSync(`raw/log-${w}.txt`, errs.join('\n'));
  await pg.close();
}
await b.close();
