"""Spoločný vzhľad e-mailov v dizajne „Nočný pulz“ (od 4. 12. 2026).

Rovnaký vzhľad má aj lib/mail.js (potvrdenie prihlásenia a odkaz na správu upozornení z Pages Functions).
E-maily sú tabuľkové s bgcolor, aby tmavé pozadie vydržalo aj v Gmaili a Outlooku; písma Space Grotesk / JetBrains Mono
sa použijú, ak ich klient má, inak Arial / Consolas.
"""
import html
import re

BG = "#05070a"
CARD = "#0d1218"
LINE = "#232a33"
INK = "#f2f5f7"
MUTED = "#aeb7c4"
FAINT = "#8e99a8"
MINT = "#3df5b0"
MINT_INK = "#04150e"
AMBER = "#ffb547"
VIOLET = "#8b7cff"
DISP = "'Space Grotesk',Arial,Helvetica,sans-serif"
TEXT = "Inter,Arial,Helvetica,sans-serif"
MONO = "'JetBrains Mono',Consolas,'Courier New',monospace"

# staré farby svetlého dizajnu → nový tmavý (obsah e-mailov sa skladá na viacerých miestach)
_MAP = [
    ("background:#00866a;color:#fff", f"background:{MINT};color:{MINT_INK}"),
    ("background:#00866a;color:#ffffff", f"background:{MINT};color:{MINT_INK}"),
    ("background:#087a5f", f"background:{MINT}"),
    ("#00866a", MINT), ("#087a5f", MINT), ("#b34700", AMBER),
    ("#5d716b", FAINT), ("#666", FAINT), ("#888", FAINT), ("#444", MUTED),
    ("#12211d", INK), ("#0a1a16", INK), ("1px solid #eee", f"1px solid {LINE}"), ("#dce6e3", LINE),
]


def restyle(s):
    for a, b in _MAP:
        s = s.replace(a, b)
    return s


def button(href, label):
    return (f'<p style="margin:22px 0"><a href="{html.escape(href, quote=True)}" style="display:inline-block;background:{MINT};color:{MINT_INK};'
            f'text-decoration:none;font-weight:bold;padding:13px 22px;border-radius:999px;font-family:{TEXT}">{html.escape(label)}</a></p>')


def layout(title, inner, eyebrow="", foot=""):
    """Celý e-mail: logo, štítok, nadpis, obsah v tmavej karte so svetelnou linkou hore, pätička."""
    eb = (f'<p style="margin:0 0 10px;font-family:{MONO};font-size:12px;letter-spacing:.1em;text-transform:uppercase;color:{MINT}">'
          f'&#9679;&nbsp; {html.escape(eyebrow)}</p>') if eyebrow else ""
    return f"""<!doctype html><html lang="sk"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark light"><meta name="supported-color-schemes" content="dark light"><title>{html.escape(title)}</title></head>
<body style="margin:0;padding:0;background:{BG};color:{INK};font-family:{TEXT}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{BG}" style="background:{BG}"><tr><td align="center" style="padding:28px 14px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:580px">
<tr><td style="padding:0 6px 18px;font-family:{DISP};font-size:19px;font-weight:bold;color:{INK}">
<span style="display:inline-block;width:26px;height:12px;border:2px solid {MINT};border-radius:9px;background:{MINT};background:linear-gradient(90deg,{MINT} 50%,{BG} 50%);vertical-align:-1px;margin-right:8px"></span>doplatky<span style="color:{MINT}">liekov</span>.sk</td></tr>
<tr><td bgcolor="{CARD}" style="background:{CARD};border:1px solid {LINE};border-radius:18px;padding:0">
<div style="height:3px;line-height:3px;font-size:0;background:{MINT};background:linear-gradient(90deg,{MINT},{VIOLET});border-radius:18px 18px 0 0">&nbsp;</div>
<div style="padding:26px 26px 24px;color:{INK};font-size:16px;line-height:1.6">
{eb}<h1 style="margin:0 0 16px;font-family:{DISP};font-size:25px;line-height:1.2;font-weight:bold;color:{INK};letter-spacing:-.02em">{html.escape(title)}</h1>
{restyle(inner)}
</div></td></tr>
<tr><td style="padding:18px 8px 0;font-size:12px;line-height:1.6;color:{FAINT}">{restyle(foot)}<p style="margin:10px 0 0">Údaje pochádzajú zo Zoznamu kategorizovaných liekov MZ SR a z hlásení ŠÚKL.
Majú informačný charakter a nenahrádzajú radu lekára ani lekárnika.</p><p style="margin:8px 0 0"><a href="https://doplatkyliekov.sk" style="color:{MINT};text-decoration:none">doplatkyliekov.sk</a></p></td></tr>
</table></td></tr></table></body></html>"""


def strip_tags(s):
    return re.sub(r"<[^>]+>", "", s)
