// POST /api/kviz {u: "start"|"koniec"} – anonymné počítadlo hier kvízu Nočná lekáreň (prvá odpoveď a dohratie).
// KV `kviz:RRRR-MM` = {"start": n, "koniec": n}. Nič o človeku ani jeho odpovediach sa neukladá, roboty sa nepočítajú.
// GET vráti počty za posledné 3 mesiace.
const json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });
const ROBOT = /bot|crawl|spider|slurp|headless|lighthouse|preview|facebookexternalhit|curl|wget|python|go-http/i;
const mesiac = (posun = 0) => { const d = new Date(); d.setUTCDate(1); d.setUTCMonth(d.getUTCMonth() + posun); return d.toISOString().slice(0, 7); };

export async function onRequestPost({ request, env }) {
  if (!env.SUBS) return json({ ok: false }, 503);
  let host = '';
  try { host = new URL(request.headers.get('origin') || request.headers.get('referer') || '').hostname; } catch { /* bez pôvodu */ }
  if (ROBOT.test(request.headers.get('user-agent') || '') || !(host === 'doplatkyliekov.sk' || host === 'www.doplatkyliekov.sk')) return new Response(null, { status: 204 });
  let b;
  try { b = JSON.parse((await request.text()).slice(0, 200)); } catch { return json({ ok: false }, 400); }
  const u = b?.u;
  if (u !== 'start' && u !== 'koniec') return json({ ok: false }, 400);
  const key = `kviz:${mesiac()}`, n = (await env.SUBS.get(key, 'json')) || { start: 0, koniec: 0 };
  n[u] = Math.min(1e6, (n[u] || 0) + 1);
  await env.SUBS.put(key, JSON.stringify(n), { expirationTtl: 86400 * 800 });
  return new Response(null, { status: 204 });
}

export async function onRequestGet({ env }) {
  if (!env.SUBS) return json({ ok: false }, 503);
  const out = {};
  for (let i = 0; i > -3; i--) out[mesiac(i)] = (await env.SUBS.get(`kviz:${mesiac(i)}`, 'json')) || { start: 0, koniec: 0 };
  return json({ ok: true, mesiace: out });
}
