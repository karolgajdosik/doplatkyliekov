import test from 'node:test';
import assert from 'node:assert/strict';
import { run, spocitaj, stupen, text } from '../workers/limit-ai/index.js';

const T = new Date('2026-12-27T04:40:00Z');
const riadok = (cas, n, m = '@cf/meta/llama-4-scout-17b-16e-instruct') => ({ count: 1, sum: { totalNeurons: n }, dimensions: { datetimeFiveMinutes: `2026-12-27T${cas}:00Z`, modelId: m, errorCode: 0 } });

test('spočíta dnešok, poslednú hodinu a modely', () => {
  const s = spocitaj([riadok('03:10', 300), riadok('04:20', 900), riadok('04:35', 50, '@cf/google/gemma')], T);
  assert.deepEqual(s, { spolu: 1250, hodina: 950, odmietnute: 0, modely: { 'llama-4-scout-17b-16e-instruct': 1200, gemma: 50 } });
});
test('bežný deň neupozorní, rýchle míňanie áno a len raz', () => {
  assert.equal(stupen({ spolu: 6400, hodina: 2224 }, []), null);
  const n = stupen({ spolu: 3400, hodina: 3100 }, []);
  assert.match(n.predmet, /rýchlo/);
  assert.equal(stupen({ spolu: 7600, hodina: 3100 }, n.hlasene), null);
  assert.match(stupen({ spolu: 9100, hodina: 3100 }, n.hlasene).predmet, /takmer/);
});
test('po minutom limite už nepríde miernejšie upozornenie', () => {
  const n = stupen({ spolu: 10020, hodina: 100 }, []);
  assert.match(n.predmet, /minutý/);
  assert.equal(stupen({ spolu: 9990, hodina: 0 }, n.hlasene), null);
});
test('odmietnuté otázky znamenajú minutý limit, aj keď meranie ukazuje menej', () => {
  const odmietnuty = { count: 606, sum: { totalNeurons: 0 }, dimensions: { datetimeFiveMinutes: '2026-12-27T04:40:00Z', modelId: 'a', errorCode: 4006 } };
  const s = spocitaj([riadok('04:30', 8414), odmietnuty], T);
  assert.equal(s.odmietnute, 606);
  assert.match(stupen(s, ['rychlo', '75']).predmet, /minutý/);
  assert.match(text(s), /odmietol 606 otázok/);
});
test('text má čísla s medzerou', () => assert.match(text({ spolu: 7512.4, hodina: 3100, modely: { a: 7512 } }), /7 512 z 10 000/));

test('celý beh pošle jeden e-mail a pri chybe odoslania to skúsi znova', async (t) => {
  const kv = new Map(), maily = [];
  let brevo = 500;
  t.mock.method(globalThis, 'fetch', async (url, o) => {
    if (String(url).includes('graphql')) return Response.json({ data: { viewer: { accounts: [{ h: [riadok('04:30', 9200)] }] } } });
    maily.push(JSON.parse(o.body).subject);
    return new Response('{}', { status: brevo });
  });
  const env = { KOMU: 'a@b.sk', SUBS: { get: async (k) => JSON.parse(kv.get(k) ?? 'null'), put: async (k, v) => kv.set(k, v) } };
  await assert.rejects(run(env, T), /Brevo 500/);
  brevo = 201;
  await run(env, T);
  await run(env, T);
  assert.deepEqual(maily, ['⚠ Denný limit AI je takmer minutý', '⚠ Denný limit AI je takmer minutý']);
});
