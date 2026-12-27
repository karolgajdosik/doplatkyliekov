// Sledovanie denného bezplatného limitu Workers AI, ktorý je spoločný pre všetky naše weby.
// Plánovač Cloudflare ho spúšťa každých 5 minút. Keď sa limit blíži alebo sa míňa nezvyčajne rýchlo, pošle e-mail,
// každý stupeň najviac raz za deň. Deň limitu začína o 0:00 UTC.
// Väzby: SUBS (KV, kľúč limit-ai:stav), CF_TOKEN (čítanie štatistík), CF_ACCOUNT, BREVO_API_KEY, KOMU.

export const LIMIT = 10000;
const RYCHLO = 3000; // za posledných 60 minút; bežné maximum je asi 2 200
// od najvážnejšieho; pošle sa len prvý, ktorý platí a dnes ešte nebol
// predmet vždy začína „Limit AI“, podľa toho sa e-maily triedia v Gmaile
const STUPNE = [
  // 27. 12. 2026 Cloudflare odmietal už pri nameraných 8 414, preto rozhodujú odmietnuté otázky (chyba 4006), nie len súčet
  ['minuty', (s) => s.odmietnute > 0 || s.spolu >= LIMIT, 'Limit AI: dnes je minutý'],
  ['90', (s) => s.spolu >= LIMIT * 0.9, 'Limit AI: je takmer minutý'],
  ['rychlo', (s) => s.hodina >= RYCHLO, 'Limit AI: míňa sa nezvyčajne rýchlo'],
  ['75', (s) => s.spolu >= LIMIT * 0.75, 'Limit AI: minuté sú tri štvrtiny'],
];

/** Riadky z Cloudflare → spotreba za dnes, za poslednú hodinu a podľa modelov. */
export function spocitaj(riadky, teraz) {
  const pred = teraz.getTime() - 36e5, s = { spolu: 0, hodina: 0, odmietnute: 0, modely: {} };
  for (const r of riadky) {
    const n = r.sum.totalNeurons, m = r.dimensions.modelId.split('/').pop();
    s.spolu += n;
    if (r.dimensions.errorCode === 4006) s.odmietnute += r.count;
    if (Date.parse(r.dimensions.datetimeFiveMinutes) >= pred) s.hodina += n;
    s.modely[m] = (s.modely[m] || 0) + n;
  }
  return s;
}

/** Ktorý stupeň treba teraz ohlásiť. Vážnejší stupeň zruší aj miernejšie, aby po ňom neprišli. */
export function stupen(s, hlasene) {
  const i = STUPNE.findIndex(([, plati]) => plati(s));
  if (i < 0 || hlasene.includes(STUPNE[i][0])) return null;
  return { predmet: STUPNE[i][2], hlasene: [...new Set([...hlasene, ...STUPNE.slice(i).map(([k]) => k)])] };
}

async function spotreba(env, teraz) {
  const query = `query($a: String!, $f: AccountAiInferenceAdaptiveGroupsFilter_InputObject!) { viewer { accounts(filter: {accountTag: $a}) {
    h: aiInferenceAdaptiveGroups(limit: 9000, filter: $f) { count sum { totalNeurons } dimensions { datetimeFiveMinutes modelId errorCode } } } } }`;
  const r = await fetch('https://api.cloudflare.com/client/v4/graphql', {
    method: 'POST', headers: { authorization: `Bearer ${env.CF_TOKEN}`, 'content-type': 'application/json' },
    body: JSON.stringify({ query, variables: { a: env.CF_ACCOUNT, f: { datetime_geq: `${teraz.toISOString().slice(0, 10)}T00:00:00Z` } } }),
  });
  const d = await r.json();
  if (d.errors?.length) throw new Error(d.errors.map((e) => e.message).join('; ').slice(0, 300));
  return spocitaj(d.data.viewer.accounts[0].h, teraz);
}

const cislo = (n) => String(Math.round(n)).replace(/\B(?=(\d{3})+$)/g, ' ');

export function text(s) {
  const modely = Object.entries(s.modely).sort((a, b) => b[1] - a[1]).slice(0, 4).map(([m, n]) => `<li>${m}: ${cislo(n)}</li>`).join('');
  return `<p>Dnes je minutých <b>${cislo(s.spolu)} z ${cislo(LIMIT)}</b>, z toho za poslednú hodinu ${cislo(s.hodina)}.${s.odmietnute ? ` Cloudflare už odmietol ${cislo(s.odmietnute)} otázok, limit je teda minutý. Merané číslo býva o niečo nižšie než skutočné.` : ''}</p>
<p>Limit je spoločný pre Doplatky, Mesto, Faktickú aj Všetko24. Keď sa minie, AI na weboch prestane odpovedať do 1:00 (v lete do 2:00), potom sa sama obnoví. Ostatné časti webov fungujú ďalej.</p>
<p>Najviac minuli modely:</p><ul>${modely}</ul>
<p>Bežne sa za celý deň minie asi 6 000. Podrobnosti sú v Riadiacom centre, stránka Spotreba.</p>`;
}

// Vlastný odosielateľ: správy z upozornenia@ si majiteľ v Gmaile odkladá mimo doručenej pošty, túto chce vidieť hneď.
export async function posli(env, predmet, html) {
  const r = await fetch('https://api.brevo.com/v3/smtp/email', {
    method: 'POST', headers: { 'api-key': env.BREVO_API_KEY, 'content-type': 'application/json', accept: 'application/json' },
    body: JSON.stringify({ sender: { name: 'Strážca limitu AI', email: 'limit-ai@doplatkyliekov.sk' }, to: [{ email: env.KOMU }], subject: `⚠ ${predmet}`, htmlContent: html }),
  });
  if (!r.ok) throw new Error(`Brevo ${r.status}`);
}

export async function run(env, teraz) {
  const den = teraz.toISOString().slice(0, 10);
  const ulozene = await env.SUBS.get('limit-ai:stav', 'json');
  const stav = ulozene?.den === den ? ulozene : { den, hlasene: [] };
  const s = await spotreba(env, teraz);
  const n = stupen(s, stav.hlasene);
  if (n) {
    await posli(env, n.predmet, text(s)); // pri chybe sa stav neuloží a o 5 minút sa to skúsi znova
    await env.SUBS.put('limit-ai:stav', JSON.stringify({ den, hlasene: n.hlasene }), { expirationTtl: 3 * 86400 });
  }
  return { spolu: Math.round(s.spolu), hodina: Math.round(s.hodina), odmietnute: s.odmietnute, poslane: n?.predmet ?? null };
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(run(env, new Date(event.scheduledTime)).then((r) => console.log(JSON.stringify(r)), (e) => console.error('limit-ai', e.message)));
  },
  async fetch() { return new Response('Not found', { status: 404 }); },
};
