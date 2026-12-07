// dočasná sonda: satelitná mapa naostro (po použití sa zmaže)
import { chromium } from 'playwright';
import fs from 'fs';
fs.mkdirSync('raw', { recursive: true });
const b = await chromium.launch();
const pg = await b.newPage({ viewport: { width: 1440, height: 900 } });
const errs = []; pg.on('pageerror', e => errs.push(e.message));
await pg.goto('https://doplatkyliekov.sk/lekarne/', { waitUntil: 'load' });
await pg.waitForSelector('.ms-mesta button'); await pg.waitForTimeout(2500);
await pg.evaluate(() => document.querySelector('#lek-root').scrollIntoView());
await pg.locator('.ms-mesta button').nth(3).click(); await pg.waitForTimeout(3000);
await pg.locator('.mapa-item .mapa-main').nth(3).click(); await pg.waitForTimeout(3000);
await pg.screenshot({ path: 'raw/mapa.png' });
await pg.locator('.mapa-layers button[data-sat="1"]').click(); await pg.waitForTimeout(5000);
await pg.screenshot({ path: 'raw/satelit.png' });
await pg.locator('.mapa-layers button[data-sat="0"]').click(); await pg.waitForTimeout(3000);
await pg.screenshot({ path: 'raw/spat.png' });
fs.writeFileSync('raw/log.txt', errs.join('\n'));
await b.close();
