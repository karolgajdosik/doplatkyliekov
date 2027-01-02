// Nočný test webu: preklikanie hlavných funkcií v mobilnom prehliadači (Playwright, Chromium).
//   BASE=https://doplatkyliekov.sk node tests/e2e.mjs        (predvolene živý web)
//   BASE=http://localhost:8000 node tests/e2e.mjs           (lokálna kópia – bez AI a funkcií Cloudflare)
// Každá kontrola vypíše riadok OK/CHYBA; pri chybe skončí kódom 1 (GitHub potom pošle e-mail).
// AI funkcie (asistent, fotka) sa volajú najviac raz za noc, aby sa zbytočne nemíňali limity.
import { chromium, devices } from 'playwright';

const BASE = (process.env.BASE || 'https://doplatkyliekov.sk').replace(/\/$/, '');
const LIVE = !/localhost|127\.0\.0\.1/.test(BASE);
const GH = !!process.env.GITHUB_ACTIONS;
const results = [];

function log(ok, name, info = '') {
  results.push({ ok, name, info });
  const line = `${ok ? 'OK   ' : 'CHYBA'} ${name}${info ? ' – ' + info : ''}`;
  console.log(line);
  if (GH && !ok) console.log(`::error title=${name}::${String(info).replace(/\n/g, ' ').slice(0, 300)}`);
}

const browser = await chromium.launch();
const ctx = await browser.newContext({ ...devices['Pixel 7'], locale: 'sk-SK', timezoneId: 'Europe/Bratislava', serviceWorkers: 'block' });
// testy sa nemajú započítať do návštevnosti (Cloudflare Web Analytics)
await ctx.route(/cloudflareinsights\.com|\/cdn-cgi\/rum|\/api\/nenajdene|\/api\/hodnotenie|\/api\/kviz/, (r) => r.abort());
ctx.setDefaultTimeout(35000);
const jsErrors = [];
ctx.on('page', (p) => {
  p.on('pageerror', (e) => jsErrors.push(`${p.url().replace(BASE, '')}: ${e.message}`));
  p.on('response', (r) => {
    const u = r.url();
    if (u.startsWith(BASE) && r.status() >= 400 && !u.includes('/api/') && !u.includes('/cdn-cgi/')) jsErrors.push(`${u.replace(BASE, '')}: HTTP ${r.status()}`);
  });
});
const page = await ctx.newPage();

async function check(name, fn) {
  const t0 = Date.now();
  try {
    const info = await fn();
    log(true, name, (info ? info + ', ' : '') + (Date.now() - t0) + ' ms');
  } catch (e) {
    log(false, name, String(e && e.message || e).split('\n')[0]);
    try { await page.screenshot({ path: `test-chyba-${results.length}.png`, fullPage: false }); } catch { /* nič */ }
  }
}
function assert(c, msg) { if (!c) throw new Error(msg); }

let drugUrl = '';

await check('Úvodná stránka a vyhľadávanie', async () => {
  await page.goto(BASE + '/');
  await page.fill('#q', 'concor 10');
  await page.waitForSelector('#results button');
  const n = await page.locator('#results button').count();
  assert(n > 0, 'žiadne výsledky pre „concor 10“');
  await page.locator('#results button').first().dispatchEvent('mousedown');
  await page.waitForSelector('#slip:not([hidden])');
  const rows = await page.locator('#slip a[href^="/liek/"]').count();
  assert(rows > 1, 'porovnanie nemá odkazy na lieky');
  drugUrl = await page.locator('#slip a[href^="/liek/"]').first().getAttribute('href');
  await page.evaluate(() => document.fonts.ready);
  const fonts = await page.evaluate(() => ['Onest', 'Unbounded'].filter((f) => !document.fonts.check(`16px "${f}"`, 'Doplatok č')));
  assert(!fonts.length, 'nenačítané písma: ' + fonts.join(', '));
  return `${n} výsledkov, porovnanie ${rows} liekov`;
});

await check('Stránka lieku', async () => {
  await page.goto(BASE + (drugUrl || '/liek/'));
  const h1 = await page.locator('h1').first().textContent();
  assert(/\S/.test(h1 || ''), 'chýba nadpis');
  // doplatok ako stĺpce mincí: výber iného lieku prepíše kartu
  const st = page.locator('button.mn-b');
  if (await st.count() > 1) {
    const iny = page.locator('button.mn-b:not(.me)').first();
    await iny.click();
    assert((await page.locator('[data-lk-d]').textContent()) === (await iny.getAttribute('data-dop')), 'výber stĺpca neprepísal doplatok');
    await page.locator('button.mn-b.me').click();
  } else assert(await page.locator('.mn-b').count(), 'chýbajú stĺpce mincí');
  // každá záložka ukáže svoj obsah
  const zal = page.locator('.lk-tabs [role="tab"]');
  assert(await zal.count() >= 2, 'chýbajú záložky');
  for (const t of await zal.all()) {
    await t.click();
    assert(await page.locator('#' + await t.getAttribute('aria-controls')).isVisible(), 'záložka ' + await t.textContent() + ' nič neukázala');
    assert(await page.locator('.lk-panel:visible').count() === 1, 'viditeľných je viac záložiek naraz');
  }
  const img = page.locator('figure.drug3d img').first(); // je v poslednej záložke O lieku
  if (await img.count()) {
    await img.scrollIntoViewIfNeeded();
    await page.waitForFunction((el) => el.complete && el.naturalWidth > 0, await img.elementHandle());
  }
  const price = await page.locator('text=/\\d+,\\d{2} €/').count();
  assert(price > 0, 'chýbajú ceny');
  const pharm = page.locator('.pharm-btn').first();
  if (await pharm.count()) {
    await pharm.click();
    await page.waitForSelector('.pharm-ov, .pharm-overlay, [class*="pharm"][role="dialog"]', { state: 'visible' });
    await page.keyboard.press('Escape');
  }
  return (h1 || '').trim().slice(0, 40);
});

await check('Moje lieky – pridanie a zobrazenie', async () => {
  const btn = page.locator('.mine-btn[data-kod]').first();
  assert(await btn.count(), 'chýba tlačidlo Pridať do Mojich liekov');
  const kod = await btn.getAttribute('data-kod');
  if ((await btn.getAttribute('aria-pressed')) !== 'true') await btn.click();
  await page.goto(BASE + '/moje-lieky/');
  await page.waitForFunction((k) => document.querySelector('#moje-root') && document.querySelector('#moje-root').textContent.length > 50 &&
    JSON.stringify(localStorage).includes(k), kod);
  const items = await page.locator('#moje-root li, #moje-root .mine-item').count();
  assert(items > 0, 'zoznam je prázdny');
  return `kód ${kod}, položiek ${items}`;
});

await check('Moje lieky – ročný prehľad', async () => {
  try { await page.waitForSelector('.yr-table', { timeout: 40000, state: 'attached' }); } catch (e) {
    const st = await page.evaluate(() => { const c = document.getElementById('mine-chart'); return { url: location.pathname, chart: c ? (c.hidden ? 'skrytý' : c.innerText.slice(0, 160)) : 'chýba', extras: document.getElementById('mine-extras')?.hidden, ls: Object.keys(localStorage).join(',') }; });
    throw new Error('ročný prehľad sa nezobrazil: ' + JSON.stringify(st));
  }
  const rows = await page.locator('.yr-table tbody tr').count();
  assert(rows >= 2, 'ročný prehľad je prázdny');
  return `${rows - 1} liekov`;
});

await check('Vyhľadávanie s preklepom a kódom ŠÚKL', async () => {
  await page.goto(BASE + '/');
  await page.fill('#q', 'konkor');
  await page.waitForSelector('#results button');
  const first = await page.locator('#results .rn').first().textContent();
  assert(/concor/i.test(first), `„konkor“ našlo ${first}`);
  await page.fill('#q', '94163');
  await page.waitForFunction(() => /concor/i.test(document.querySelector('#results .rn')?.textContent || ''));
  return first;
});

await check('Kalkulačka na vloženie', async () => {
  await page.goto(BASE + '/vlozit/');
  await page.waitForSelector('.emb-preview iframe');
  const fr = page.frameLocator('.emb-preview iframe');
  await fr.locator('#q').fill('glukofag');
  await fr.locator('#res button').first().waitFor();
  await page.waitForTimeout(800); // okno po zobrazení výsledkov zmení výšku, kliknúť až potom
  await page.evaluate(() => document.querySelector('.emb-preview iframe').scrollIntoView({ block: 'start' })); // nie pod spodnou lištou
  await page.evaluate(() => scrollBy(0, -80));
  await fr.locator('#res button').first().click();
  await fr.locator('.card .big').waitFor();
  await page.waitForFunction(() => document.querySelector('.emb-preview iframe').offsetHeight > 320);
  return (await fr.locator('.card h2').textContent()).trim();
});

await check('Ťahák pre ambulancie a dáta pre novinárov', async () => {
  await page.goto(BASE + '/pre-lekarov/');
  const rows = await page.locator('.ch-table tbody tr:not(.ch-cond)').count();
  assert(rows >= 30, `ťahák má len ${rows} riadkov`);
  await page.goto(BASE + '/data/');
  const links = await page.locator('a[download]').evaluateAll((l) => l.map((a) => a.getAttribute('href')));
  assert(links.length >= 3, 'chýbajú súbory na stiahnutie');
  for (const l of links) {
    const r = await page.request.get(BASE + l);
    assert(r.ok(), `${l} HTTP ${r.status()}`);
    const head = (await r.text()).slice(0, 20);
    assert(/^\ufeff?[a-z_]+;/.test(head), `${l} nemá hlavičku`);
  }
  const rss = await page.request.get(BASE + '/rss.xml');
  assert(rss.ok() && (await rss.text()).includes('<item>'), 'RSS bez položiek');
  return `${rows} látok, ${links.length} súbory`;
});

await check('Kvíz Nočná lekáreň', async () => {
  await page.goto(BASE + '/kviz/');
  const data = JSON.parse(await page.locator('#kv-data').textContent());
  assert(data.length >= 35, `kvíz má len ${data.length} otázok`);
  for (let i = 0; i < 8; i++) { // vždy správna odpoveď
    const nadpis = await page.locator('#kv-k h2').textContent();
    const q = data.find((x) => x.q === nadpis);
    assert(q, `otázka „${nadpis}“ nie je v údajoch`);
    if (q.s) { await page.locator('#kv-r').fill(String(q.s[2])); await page.locator('.kv-cta').click(); } else await page.locator('.kv-od button').nth(q.a).click();
    assert(/Správne/.test(await page.locator('.kv-vy').textContent()), `správna odpoveď neuznaná: ${nadpis}`);
    await page.locator('.kv-cta').click();
  }
  assert(/Celá lekáreň svieti/.test(await page.locator('#kv-k h2').textContent()), 'po ôsmich správnych nesvieti celá lekáreň');
  assert(await page.locator('.kv-2d i.on').count() === 8, 'nesvieti osem regálov');
  return `${data.length} otázok`;
});

await check('Zmeny doplatkov – hľadanie a filter', async () => {
  await page.goto(BASE + '/zmeny/');
  const li = page.locator('.zm3-li li[data-a]');
  const n = await li.count();
  if (!n) return 'bez zmien v zozname';
  const slovo = (await li.first().locator('a').textContent()).split(' ')[0];
  await page.fill('#zm3-q', slovo);
  const v = await page.locator('.zm3-li li[data-a]:visible').count();
  assert(v >= 1 && v < n || n === 1, `hľadanie „${slovo}“ ukázalo ${v} z ${n}`);
  await page.fill('#zm3-q', 'xxneexistuje');
  assert(await page.locator('#zm3-nic').isVisible(), 'chýba správa pri hľadaní bez výsledku');
  return `${n} zmien, „${slovo}“ ${v}`;
});

await check('Stránka látky – sila a balenie', async () => {
  await page.goto(BASE + '/latka/atorvastatin/');
  const sel = page.locator('#lat-s'), n = await sel.locator('option').count();
  assert(n > 1 && await sel.isVisible(), 'chýba výber sily a balenia');
  for (const i of [0, n - 1]) {
    await sel.selectOption({ index: i });
    const ceny = await page.locator('.lat-g > li').nth(i).locator('.mono').allTextContents();
    const st = await page.locator('.mn-b').evaluateAll((l) => l.map((b) => b.dataset.dop));
    assert(st[0] === ceny[0] && st.at(-1) === ceny.at(-1), `stĺpce skupiny ${i} nesedia so zoznamom: ${st} / ${ceny}`);
    assert((await page.locator('[data-lk-min]').textContent()) === ceny[0], 'nesedí najnižší doplatok');
  }
  return `${n} skupín`;
});

await check('Výpadky a účinné látky – hľadanie', async () => {
  await page.goto(BASE + '/vypadky/');
  const li = page.locator('.zm3-li li[data-a]'), n = await li.count();
  if (n > 1) {
    await page.fill('#zm3-q', (await li.first().locator('a').first().textContent()));
    const v = await page.locator('.zm3-li li[data-a]:visible').count();
    assert(v >= 1 && v < n, `hľadanie vo výpadkoch ukázalo ${v} z ${n}`);
  }
  await page.goto(BASE + '/lieky/#p-B');
  assert(await page.locator('#p-B').evaluate((d) => d.open), 'odkaz na písmeno neotvoril skupinu');
  await page.fill('input[data-filter]', 'atorvastat');
  assert(await page.locator('#p-A a[href="/latka/atorvastatin/"]').isVisible(), 'filter látok nenašiel atorvastatín');
  await page.goto(BASE + '/nemocnice/');
  await page.fill('#nm-q', 'zilina');
  assert(await page.locator('.nm-cards li:visible').count() >= 1, 'hľadanie nemocnice nič neukázalo');
  return `${n} výpadkov`;
});

await check('Index doplatkov a skutočné doplatky z lekární', async () => {
  await page.goto(BASE + '/index-doplatkov/');
  const n = await page.locator('.ix-num b').first().textContent();
  assert(/\d+,\d{2} €/.test(n), 'index bez čísla');
  assert(await page.locator('.ix-chart svg path').count() >= 2, 'graf indexu chýba');
  const g = await page.request.get(BASE + '/index-doplatkov/graf/');
  assert(g.ok(), 'graf na vloženie HTTP ' + g.status());
  if (LIVE) {
    const r = await page.request.get(BASE + '/api/ceny?kod=94163');
    assert(r.ok(), '/api/ceny HTTP ' + r.status());
  }
  await page.goto(BASE + '/liek/concor-10-mg-94163/');
  await page.waitForSelector('.ceny-card:not([hidden])');
  return n.trim();
});

await check('Ochranný limit – kalkulačka', async () => {
  await page.goto(BASE + '/ochranny-limit/');
  await page.waitForSelector('#calc');
  const sel = page.locator('#skupina');
  if (await sel.count()) { const opts = await sel.locator('option').count(); assert(opts > 1, 'prázdny výber skupiny'); }
  await page.fill('#suma', '150');
  await page.locator('#suma').dispatchEvent('input');
  await page.waitForFunction(() => (document.querySelector('#vysledok') || {}).textContent?.trim().length > 10);
  // sumy majú byť na aktuálny rok (LIMIT_ROK sa prepína sám 1. 1., ak je rok v PMMZ a od Nového roka prebehol build)
  const h = await page.evaluate(() => [...document.querySelectorAll('h2')].map((e) => e.textContent).find((t) => /Limity na štvrťrok/.test(t)) || '');
  const rok = new Date().getFullYear();
  assert(h.includes('(' + rok + ')'), `sumy limitu nie sú na rok ${rok}: „${h.trim()}“`);
  const hr = await page.evaluate(() => (document.body.innerText.match(/[Dd]ôchodok do ([\d\s ]+,\d{2}) €/) || [])[1] || '');
  return `výsledok zobrazený, sumy na rok ${rok}` + (hr ? `, hranica dôchodku ${hr.trim()} €` : '');
});

await check('Lekárne a pobočky v okolí – hľadanie obce', async () => {
  await page.goto(BASE + '/lekarne/');
  await page.waitForFunction(() => /lekár/.test(document.querySelector('#lek-msg')?.textContent || ''), null, { timeout: 20000 });
  await page.fill('#lek-q', 'Žilina');
  await page.waitForSelector('#lek-sug li.is-city', { timeout: 15000 });
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => /do 10 km|v tejto oblasti/.test(document.querySelector('#lek-msg')?.textContent || '') && document.querySelectorAll('#lek-list .mapa-item').length > 3, null, { timeout: 20000 });
  let out = (await page.locator('#lek-list .mapa-item').count()) + ' lekární v Žiline';
  if (await page.locator('[data-typ="poistovne"]').count()) {
    await page.click('[data-typ="poistovne"]');
    await page.waitForFunction(() => /poisťov/.test(document.querySelector('#lek-msg')?.textContent || ''), null, { timeout: 15000 });
    out += ', ' + (await page.locator('#lek-list .mapa-item').count()) + ' pobočiek';
  }
  const pins = await page.locator('.mapa-pin, .mapa-cl, .mapa-num').count();
  assert(pins > 0, 'na mape nie sú značky');
  return out + `, ${pins} značiek`;
});

await check('Nemocnica – odkaz Na mape ukáže len ju', async () => {
  await page.goto(BASE + '/nemocnice/');
  const url = await page.$eval('a[href^="/nemocnica/"]', (a) => a.getAttribute('href'));
  await page.goto(BASE + url);
  await page.click('a[href^="/lekarne/?typ=nemocnice&n="]');
  await page.waitForFunction(() => /len táto nemocnica/.test(document.querySelector('#lek-msg')?.textContent || '') && document.querySelector('.mapa-pin.sel'), null, { timeout: 20000 });
  const n = await page.locator('#lek-list .mapa-item').count(), pins = await page.locator('.mapa-pin, .mapa-cl, .mapa-num').count();
  assert(n === 1 && pins === 1, `v zozname ${n}, na mape ${pins} značiek namiesto jednej`);
  assert(await page.locator(`#lek-list a[href="${url}"]`).count(), 'na mape je iná nemocnica');
  await page.click('#lek-ctx-x');
  await page.waitForFunction(() => document.querySelectorAll('.mapa-pin, .mapa-cl').length > 3, null, { timeout: 15000 });
  return url;
});

await check('Zdravotnícke pomôcky a oznamy ŠÚKL', async () => {
  await page.goto(BASE + '/pomocky/');
  await page.fill('#zp-q', 'prúžky');
  await page.waitForSelector('#zp-out li a', { timeout: 15000 });
  const n = await page.$$eval('#zp-out li', (l) => l.length);
  assert(n >= 3, `vyhľadávanie pomôcok vrátilo ${n} výsledkov`);
  const href = await page.$eval('#zp-out li a', (a) => a.getAttribute('href'));
  await page.goto(BASE + href);
  const rows = await page.$$eval('ul.glist li', (l) => l.length);
  assert(rows >= 1, 'stránka skupiny pomôcok je prázdna');
  await page.goto(BASE + '/upozornenia-sukl/');
  const oz = await page.$$eval('.glist li', (l) => l.length);
  assert(oz >= 5, `na stránke oznamov ŠÚKL je len ${oz} položiek`);
  const j = await page.request.get(BASE + '/oznamy.json');
  assert(j.status() === 200, 'chýba /oznamy.json');
  return `${n} výsledkov pre „prúžky“, ${rows} pomôcok v skupine, ${oz} oznamov ŠÚKL`;
});

await check('Dietetické potraviny a nehradené lieky', async () => {
  await page.goto(BASE + '/dieteticke-potraviny/');
  await page.fill('#zp-q', 'nutridrink');
  await page.waitForSelector('#zp-out li a', { timeout: 15000 });
  const n = await page.$$eval('#zp-out li', (l) => l.length);
  assert(n >= 2, `vyhľadávanie dietetických potravín vrátilo ${n} výsledkov`);
  const href = await page.$eval('#zp-out li a', (a) => a.getAttribute('href'));
  assert(href.startsWith('/dieteticke-potraviny/'), `zlý odkaz ${href}`);
  await page.goto(BASE + href.split('#')[0]);
  const rows = await page.$$eval('ul.glist li', (l) => l.length);
  assert(rows >= 1, 'stránka skupiny potravín je prázdna');
  await page.goto(BASE + '/');
  await page.waitForFunction(() => document.querySelectorAll('#chips .chip').length > 0, null, { timeout: 15000 });
  await page.fill('#q', 'ibalgin');
  await page.waitForSelector('#results .neh-row', { timeout: 15000 });
  const neh = await page.$$eval('#results .neh-row', (l) => l.length);
  return `${n} výsledkov pre „nutridrink“, ${rows} potravín v skupine, ${neh} nehradených liekov pre „ibalgin“`;
});

await check('Hľadanie bez výsledku: Možno hľadáte', async () => {
  await page.goto(BASE + '/');
  await page.waitForFunction(() => document.querySelectorAll('#chips .chip').length > 0, null, { timeout: 15000 });
  await page.fill('#q', 'pásiky do glukomeru');
  await page.waitForSelector('#results a.neh-row[href^="/pomocky/"]', { timeout: 15000 });
  await page.fill('#q', 'pohotovosť');
  await page.waitForSelector('#results a.neh-row[href^="/lekarne/"]', { timeout: 15000 });
  await page.goto(BASE + '/pomocky/?q=pásiky');
  await page.waitForSelector('#zp-out li a', { timeout: 15000 });
  const n = await page.$$eval('#zp-out li', (l) => l.length);
  assert(n >= 2, `pomôcky pre „pásiky“ vrátili ${n} výsledkov`);
  return `odkazy na pomôcky a pohotovosť, ${n} pomôcok pre „pásiky“`;
});

await check('Kto je môj obvodný lekár', async () => {
  await page.goto(BASE + '/kto-je-moj-lekar/');
  assert(await page.$('#ob-q'), 'chýba vyhľadávanie obce');
  if (/localhost/.test(BASE)) return 'stránka (API sa lokálne netestuje)';
  const r = await page.request.get(BASE + '/api/obvod?q=Malacky');
  const j = await r.json();
  assert(j.obce && j.obce.length, 'register obvodov nevrátil obec Malacky');
  const o = j.obce[0];
  const r2 = await page.request.get(`${BASE}/api/obvod?k=${o.k}&id=${o.id}&n=${encodeURIComponent(o.n)}&o=1`);
  const j2 = await r2.json();
  assert(j2.amb && j2.amb.length, 'register obvodov nevrátil ambulancie');
  return `${j2.amb.length} ambulancií, ${j2.ulice.length} ulíc v Malackách`;
});

await check('Presmerovanie vypadnutého lieku', async () => {
  const r = await page.request.get(BASE + '/liek/granal-2958e/', { maxRedirects: 0 });
  if (r.status() === 301 || r.status() === 308) return `${r.status()} → ${r.headers()['location']}`;
  assert(r.status() === 200, `stav ${r.status()}`);
  const t = await r.text();
  assert(t.includes('noindex') && t.includes('/latka/alfakalcidol/'), 'chýba vysvetlenie s odkazom na látku');
  return 'stránka s vysvetlením a odkazom na látku';
});

await check('Ďalšie jazyky a podstránky', async () => {
  const paths = ['/hu/', '/uk/', '/asistent/', '/bez-doplatku/', '/na-vytlacenie/', '/clanky/', '/statistiky/', '/pristupnost/',
    '/sitemap.xml', '/manifest.webmanifest', '/sw.js', '/ai/search.json', '/lekarne.json', '/lekari.json', '/sluzba.json', '/kupele/', '/cakacie-lehoty/', '/neh.json', '/dp.json'];
  const bad = [];
  for (const p of paths) { const r = await page.request.get(BASE + p); if (r.status() !== 200) bad.push(`${p} ${r.status()}`); }
  assert(!bad.length, bad.join(', '));
  return `${paths.length} adries`;
});

await check('Odkazy z úvodnej stránky', async () => {
  await page.goto(BASE + '/');
  const links = [...new Set(await page.$$eval('a[href^="/"]', (as) => as.map((a) => a.getAttribute('href').split('#')[0])))].filter(Boolean).slice(0, 60);
  const bad = [];
  for (const l of links) {
    // jedno opakovanie pri výpadku spojenia (ECONNRESET), aby test nezlyhal na náhodnej chybe siete
    let r;
    try { r = await page.request.get(BASE + l, { maxRedirects: 3 }); } catch { r = await page.request.get(BASE + l, { maxRedirects: 3 }); }
    if (r.status() >= 400) bad.push(`${l} ${r.status()}`);
  }
  assert(!bad.length, bad.join(', '));
  return `${links.length} odkazov`;
});

await check('Aktuálnosť údajov', async () => {
  const r = await page.request.get(BASE + '/data.json');
  const d = await r.json();
  assert(d.groups && d.groups.length > 1000, `málo skupín (${d.groups && d.groups.length})`);
  // platnosť zoznamu ŠÚKL nesmie byť staršia ako 40 dní
  const iso = d.platnostIso || '';
  const age = (Date.now() - Date.parse(iso.slice(0, 10))) / 86400e3;
  assert(!(age > 40), `údaje platné od ${iso}, ${Math.round(age)} dní`);
  return `${d.groups.length} skupín, platnosť ${d.platnost}`;
});

await check('Odkaz s otázkou neminie AI bez kliknutia', async () => {
  const p = await ctx.newPage();
  let volania = 0;
  await p.route('**/api/asistent', (r) => { volania++; return r.fulfill({ json: { answer: 'Skúšobná odpoveď', refs: [] } }); });
  await p.goto(BASE + '/asistent/?kod=94586&q=' + encodeURIComponent('Je k tomuto lieku lacnejšia alternatíva?'));
  await p.waitForTimeout(1500);
  assert(volania === 0 && (await p.inputValue('#ai-q')).startsWith('Je k tomuto'), `volaní ${volania}, otázka má byť len predvyplnená`);
  await p.goto(BASE + drugUrl);
  await p.locator('.ai-card nav a').first().click();
  await p.waitForSelector('.ai-msg.bot .ai-md');
  assert(volania === 1, `po kliknutí volaní ${volania}`);
  await p.close();
  return 'bez kliknutia 0, po kliknutí 1';
});

if (LIVE) {
  await check('AI asistent odpovedá', async () => {
    const r = await page.request.post(BASE + '/api/asistent', { data: { q: 'Aký je doplatok na Concor 10 mg a existuje lacnejšia náhrada?', history: [] }, timeout: 60000 });
    const t = await r.text();
    assert(r.ok(), `HTTP ${r.status()} ${t.slice(0, 120)}`);
    assert(/concor|bisoprolol/i.test(t), 'odpoveď nespomína Concor ani bisoprolol');
    return `${t.length} znakov`;
  });

  await check('Rozpoznanie lieku z fotky', async () => {
    // vyrobí obrázok „balenia“ s textom a pošle ho na /api/foto
    const img = await page.evaluate(() => {
      const c = document.createElement('canvas'); c.width = 800; c.height = 500;
      const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, 800, 500);
      g.fillStyle = '#c00'; g.fillRect(0, 0, 800, 60); g.fillStyle = '#000';
      g.font = 'bold 90px Arial'; g.fillText('Concor 10', 60, 220);
      g.font = '44px Arial'; g.fillText('10 mg filmom obalené tablety', 60, 300); g.fillText('30 tabliet', 60, 370);
      return c.toDataURL('image/jpeg', 0.9);
    });
    const r = await page.request.post(BASE + '/api/foto', { data: { img }, timeout: 90000 });
    const j = await r.json().catch(() => ({}));
    assert(r.ok(), `HTTP ${r.status()} ${j.error || ''}`);
    assert((j.items || []).some((x) => /concor/i.test(x.name)), `nerozpoznal Concor (${JSON.stringify(j.found || []).slice(0, 100)})`);
    return `${j.model?.split('/').pop()}, ${j.ms} ms`;
  });

  await check('Zdieľanie medzi zariadeniami (šifrovaná synchronizácia)', async () => {
    const r = await page.request.get(BASE + '/api/sync?id=' + 'x'.repeat(4));
    assert(r.status() < 500, `HTTP ${r.status()}`);
    return `HTTP ${r.status()}`;
  });
}

await check('Výhodnejšie balenie', async () => {
  await page.goto(BASE + '/vyhodnejsie-balenie/');
  assert(await page.locator('.vb-box').count() === 2, 'chýbajú krabičky');
  const pred = await page.locator('#vb-res').textContent();
  await page.selectOption('#vb-sel', { index: 5 });
  assert(/€/.test(await page.locator('#vb-res').textContent()), 'chýba úspora');
  return pred.slice(0, 30);
});

await check('Prehliadky podľa veku', async () => {
  await page.goto(BASE + '/prehliadky/');
  const vek = (v) => page.locator('#pv-r').evaluate((e, x) => { e.value = x; e.dispatchEvent(new Event('input')); }, v);
  await page.click('#pv-z'); await vek(50);
  assert(await page.locator('#pv-l >> text=Mamografia').count() === 1, 'žena 50: chýba mamografia');
  await page.click('#pv-m');
  assert(await page.locator('#pv-l >> text=Mamografia').count() === 0, 'muž má mamografiu');
  await vek(10);
  assert(await page.locator('#pv-l >> text=Pediater').count() === 1, 'dieťa nemá pediatra');
  await vek(30);
  await page.locator('#pv-l input[type=date]').first().fill('2026-01-31');
  assert(/31\. 1\. 2028/.test(await page.locator('.pv-i').first().textContent()), 'zlý ďalší termín');
});

await check('Nové ambulancie', async () => {
  await page.goto(BASE + '/nove-ambulancie/');
  const n = await page.locator('#na-l li').count();
  assert(n > 0, 'prázdny zoznam');
  await page.selectOption('#na-k', 'Bratislava');
  await page.reload();
  assert(await page.locator('#na-k').inputValue() === 'Bratislava', 'výber sa nezapamätal');
  return `${n} záznamov`;
});

await check('Pozor z letáka', async () => {
  await page.goto(BASE + '/pozor-z-letaka/');
  await page.waitForSelector('#pz-o article');
  await page.fill('#pz-i', 'concor');
  await page.locator('#pz-r button').first().click();
  assert(/concor/i.test(await page.locator('#pz-o article h3').first().textContent()), 'liek sa nepridal');
  assert(await page.locator('#pz-o article').count() <= 3, 'viac než tri lieky');
});

await check('Ďalšie stránky sa otvoria bez chýb', async () => {
  const paths = ['/asistent/', '/hu/', '/uk/', '/upozornenia/sprava/', '/vyhody-poistovni/', '/na-vytlacenie/'];
  for (const p of paths) { await page.goto(BASE + p); await page.waitForLoadState('load'); }
  await page.goto(BASE + '/moje-lieky/');
  await page.waitForSelector('#moje-rest:not([hidden])');
  await page.waitForSelector('#sync-card .sync-body > *');
  return `${paths.length + 1} stránok`;
});

await check('Bez chýb JavaScriptu a chýbajúcich súborov', async () => {
  const uniq = [...new Set(jsErrors)];
  assert(!uniq.length, uniq.slice(0, 5).join(' | '));
});

await browser.close();
const bad = results.filter((r) => !r.ok);
console.log(`\n${results.length - bad.length}/${results.length} kontrol v poriadku`);
if (GH) console.log(`::notice title=Nočný test::${results.length - bad.length}/${results.length} kontrol v poriadku${bad.length ? ' – chyby: ' + bad.map((b) => b.name).join(', ') : ''}`);
process.exit(bad.length ? 1 : 0);
