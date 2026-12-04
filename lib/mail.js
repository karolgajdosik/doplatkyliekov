// Spoločné funkcie pre Cloudflare Pages Functions (prihlásenie na upozornenia).
// Potrebné nastavenia v Cloudflare Pages → Settings:
//   KV binding  SUBS            (úložisko prihlásení)
//   premenná    BREVO_API_KEY   (odosielanie e-mailov cez brevo.com) – alebo RESEND_API_KEY (resend.com)
//   premenná    MAIL_FROM       (voliteľné, napr. "doplatkyliekov.sk <upozornenia@doplatkyliekov.sk>")

export const SITE = 'https://doplatkyliekov.sk';

export function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' },
  });
}

export function redirect(path) {
  return new Response(null, { status: 302, headers: { location: path, 'cache-control': 'no-store' } });
}

export function ready(env) {
  return Boolean(env.SUBS && (env.BREVO_API_KEY || env.RESEND_API_KEY));
}

export function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

const DEFAULT_FROM = 'doplatkyliekov.sk <upozornenia@doplatkyliekov.sk>';

function parseFrom(from) {
  const m = /^\s*(.*?)\s*<([^>]+)>\s*$/.exec(from);
  return m ? { name: m[1], email: m[2] } : { email: from.trim() };
}

export async function sendMail(env, to, subject, html, unsubscribeUrl) {
  const headers = {};
  if (unsubscribeUrl) {
    headers['List-Unsubscribe'] = `<${unsubscribeUrl}>`;
    headers['List-Unsubscribe-Post'] = 'List-Unsubscribe=One-Click';
  }
  const from = env.MAIL_FROM || DEFAULT_FROM;
  let r;
  if (env.BREVO_API_KEY) {
    r = await fetch('https://api.brevo.com/v3/smtp/email', {
      method: 'POST',
      headers: { 'api-key': env.BREVO_API_KEY, 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({
        sender: parseFrom(from), to: [{ email: to }], subject, htmlContent: html,
        ...(unsubscribeUrl ? { headers } : {}),
      }),
    });
  } else {
    r = await fetch('https://api.resend.com/emails', {
      method: 'POST',
      headers: { Authorization: `Bearer ${env.RESEND_API_KEY}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({ from, to: [to], subject, html, headers }),
    });
  }
  return r.ok;
}

// Vzhľad e-mailov „Nočný pulz“ – rovnaký ako scripts/mailstyle.py (tabuľky s bgcolor, aby tmavé pozadie vydržalo v Gmaili a Outlooku).
const C = { bg: '#05070a', card: '#0d1218', line: '#232a33', ink: '#f2f5f7', muted: '#aeb7c4', faint: '#8e99a8', mint: '#3df5b0', mintInk: '#04150e', violet: '#8b7cff' };
const F = { disp: "'Space Grotesk',Arial,Helvetica,sans-serif", text: 'Inter,Arial,Helvetica,sans-serif', mono: "'JetBrains Mono',Consolas,'Courier New',monospace" };

function restyle(s) {
  return s.replace(/#5d716b/g, C.faint).replace(/#00866a/g, C.mint).replace(/#0a1a16/g, C.ink);
}

export function mailLayout(title, inner, eyebrow = 'Upozornenia na doplatky') {
  return `<!doctype html><html lang="sk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark light"><meta name="supported-color-schemes" content="dark light"><title>${esc(title)}</title></head>
<body style="margin:0;padding:0;background:${C.bg};color:${C.ink};font-family:${F.text}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="${C.bg}" style="background:${C.bg}"><tr><td align="center" style="padding:28px 14px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:580px">
<tr><td style="padding:0 6px 18px;font-family:${F.disp};font-size:19px;font-weight:bold;color:${C.ink}">
<span style="display:inline-block;width:26px;height:12px;border:2px solid ${C.mint};border-radius:9px;background:${C.mint};background:linear-gradient(90deg,${C.mint} 50%,${C.bg} 50%);vertical-align:-1px;margin-right:8px"></span>doplatky<span style="color:${C.mint}">liekov</span>.sk</td></tr>
<tr><td bgcolor="${C.card}" style="background:${C.card};border:1px solid ${C.line};border-radius:18px;padding:0">
<div style="height:3px;line-height:3px;font-size:0;background:${C.mint};background:linear-gradient(90deg,${C.mint},${C.violet});border-radius:18px 18px 0 0">&nbsp;</div>
<div style="padding:26px 26px 24px;color:${C.ink};font-size:16px;line-height:1.6">
<p style="margin:0 0 10px;font-family:${F.mono};font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:${C.mint}">&#9679;&nbsp; ${esc(eyebrow)}</p>
<h1 style="margin:0 0 16px;font-family:${F.disp};font-size:25px;line-height:1.2;font-weight:bold;color:${C.ink};letter-spacing:-.02em">${esc(title)}</h1>
${restyle(inner)}
</div></td></tr>
<tr><td style="padding:18px 8px 0;font-size:12px;line-height:1.6;color:${C.faint}"><p style="margin:0">Údaje pochádzajú zo Zoznamu kategorizovaných liekov MZ SR a z hlásení ŠÚKL. Majú informačný charakter a nenahrádzajú radu lekára ani lekárnika.</p>
<p style="margin:8px 0 0"><a href="${SITE}" style="color:${C.mint};text-decoration:none">doplatkyliekov.sk</a></p></td></tr>
</table></td></tr></table></body></html>`;
}

export function button(href, label) {
  return `<p style="margin:22px 0"><a href="${esc(href)}" style="display:inline-block;background:${C.mint};color:${C.mintInk};text-decoration:none;font-weight:bold;padding:13px 22px;border-radius:999px;font-family:${F.text}">${esc(label)}</a></p>`;
}
