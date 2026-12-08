"""Stránka /telo/ – „3D telo“ (od 7. 12. 2026, hologram od 8. 12. 2026).

Interaktívny 3D hologram (site/telo3d.js zo zdroja assets-src/telo3d/scene.js, three.js) a ovládanie
a panel (site/telo.js). Tri režimy: Všeobecne (časť tela → ochorenia → lieky → lekár → lekáreň),
Moje lieky (lieky z Moje lieky v prehliadači podľa časti tela a koľko sa dá ušetriť) a
Doplatky na Slovensku (teplotná mapa: podiel balení s doplatkom podľa časti tela z aktuálneho zoznamu).
Bez WebGL alebo JS zostáva jednoduchá SVG postava a karty častí tela pod ňou.
"""
import hashlib
import json
import statistics
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"

# (id, názov, krátky názov, farba, kotva [x,y,z], orgány [[x,y,z,sx,sy,sz]], bod na SVG [x,y],
#  ochorenia [(slug, názov)], skupiny ATC [(kód, názov)], lekári [(označenie, odbornosť na mape)], prefixy ATC, koža)
_L = lambda x, y, z, sx, sy=None, sz=None: [x, y, z, sx, sy or sx, sz or sx]
CASTI = [
    ("hlava", "Hlava a nervy", "Hlava", "#b3a8ff", [0, 1.69, 0.03], [_L(0, 1.665, 0.0, 0.07, 0.058, 0.078)], (100, 40),
     [("migrena", "Migréna"), ("epilepsia", "Epilepsia"), ("demencia", "Demencia"), ("parkinson", "Parkinsonova choroba"),
      ("depresia-uzkost", "Depresia a úzkosť"), ("spanok", "Spánok"), ("psychiatria", "Psychiatria")],
     [("n", "Nervový systém")], [("Neurológ", "Neurológia"), ("Psychiater", "Psychiatria")], ["N"], False),
    ("oci", "Oči", "Oči", "#7cc4ff", [0.036, 1.632, 0.09], [_L(-0.036, 1.632, 0.082, 0.016), _L(0.036, 1.632, 0.082, 0.016)], (90, 34),
     [("glaukom", "Glaukóm")], [("s", "Zmyslové orgány")], [("Očný lekár", "Oftalmológia")], ["S"], False),
    ("hormony", "Cukrovka a hormóny", "Hormóny", "#ffd166", [0, 1.45, 0.05], [_L(0, 1.45, 0.035, 0.032, 0.016, 0.016), _L(0.03, 1.035, 0.02, 0.065, 0.014, 0.02)], (100, 92),
     [("cukrovka", "Cukrovka"), ("stitna-zlaza", "Štítna žľaza"), ("pohlavne-hormony", "Pohlavné hormóny")],
     [("a10", "Lieky na cukrovku"), ("h", "Hormóny (okrem pohlavných)")],
     [("Diabetológ", "Diabetológia, poruchy látkovej premeny a výživy"), ("Endokrinológ", "Endokrinológia")], ["H", "A10", "G03"], False),
    ("pluca", "Pľúca a dýchanie", "Pľúca", "#3df5b0", [-0.08, 1.3, 0.06], [_L(-0.075, 1.28, 0, 0.058, 0.1, 0.06), _L(0.075, 1.28, 0, 0.058, 0.1, 0.06)], (86, 124),
     [("astma-chochp", "Astma a CHOCHP"), ("alergia", "Alergia")], [("r", "Dýchací systém")],
     [("Pneumológ", "Pneumológia a ftizeológia"), ("Alergológ", "Klinická imunológia a alergológia")], ["R"], False),
    ("srdce", "Srdce a cievy", "Srdce", "#ff6b8a", [0.03, 1.235, 0.07], [_L(0.03, 1.235, 0.045, 0.042, 0.048, 0.04)], (112, 128),
     [("srdce", "Srdce"), ("vysoky-krvny-tlak", "Vysoký krvný tlak"), ("cholesterol", "Cholesterol"), ("riedenie-krvi", "Riedenie krvi")],
     [("c", "Srdce a cievy"), ("b", "Krv")], [("Kardiológ", "Kardiológia"), ("Internista", "Vnútorné lekárstvo")], ["C", "B"], False),
    ("travenie", "Žalúdok a trávenie", "Trávenie", "#ffb547", [0.05, 1.1, 0.07],
     [_L(0.05, 1.1, 0.04, 0.058, 0.042, 0.038), _L(-0.06, 1.12, 0.02, 0.075, 0.04, 0.05), _L(0, 0.96, 0.035, 0.095, 0.06, 0.045)], (100, 172),
     [("zaludok-reflux", "Žalúdok a reflux")], [("a", "Tráviaci trakt a metabolizmus")], [("Gastroenterológ", "Gastroenterológia")], ["A"], False),
    ("mocove", "Obličky a močové cesty", "Močové", "#5ec8c8", [0, 0.88, 0.07],
     [_L(-0.06, 1.03, -0.045, 0.024, 0.04, 0.024), _L(0.06, 1.03, -0.045, 0.024, 0.04, 0.024), _L(0, 0.88, 0.04, 0.032)], (100, 214),
     [("prostata-mocovy-mechur", "Prostata a močový mechúr")], [("g", "Močové a pohlavné orgány")],
     [("Urológ", "Urológia"), ("Nefrológ", "Nefrológia")], ["G"], False),
    ("klby", "Kĺby, kosti a svaly", "Kĺby", "#f59e6b", [0.1, 0.5, 0.07],
     [_L(s * 0.1, 0.5, 0.02, 0.045) for s in (-1, 1)] + [_L(s * 0.1, 0.9, 0, 0.042) for s in (-1, 1)]
     + [_L(s * 0.19, 1.395, 0, 0.04) for s in (-1, 1)] + [_L(s * 0.245, 1.12, -0.01, 0.03) for s in (-1, 1)], (76, 300),
     [("osteoporoza", "Osteoporóza"), ("dna", "Dna"), ("bolest-zapal", "Bolesť a zápal")], [("m", "Svaly, kĺby a kosti")],
     [("Ortopéd", "Ortopédia"), ("Reumatológ", "Reumatológia")], ["M"], False),
    ("koza", "Koža", "Koža", "#ff9ecb", [-0.275, 0.98, 0.05], [_L(-0.272, 0.98, 0.035, 0.022)], (52, 236),
     [], [("d", "Kožné lieky (dermatologiká)")], [("Dermatológ", "Dermatovenerológia")], ["D"], True),
    ("infekcie", "Infekcie, imunita a nádory", "Imunita", "#9be15d", [0.15, 1.33, 0.04],
     [_L(s * 0.04, 1.47, 0.03, 0.014) for s in (-1, 1)] + [_L(s * 0.15, 1.33, 0, 0.016) for s in (-1, 1)]
     + [_L(s * 0.085, 0.9, 0.05, 0.016) for s in (-1, 1)], (140, 200),
     [("antibiotika", "Antibiotiká")], [("j", "Lieky proti infekciám"), ("l", "Onkológia a imunita")],
     [("Infektológ", "Infektológia"), ("Onkológ", "Klinická onkológia"), ("Imunológ", "Klinická imunológia a alergológia")], ["J", "L", "P"], False),
]


def _stats():
    """Podiel balení s doplatkom, medián doplatku a skupiny s liekom bez doplatku – podľa časti tela."""
    try:
        data = json.loads((SITE / "data.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, ""
    pref = sorted(((p, c[0]) for c in CASTI for p in c[10]), key=lambda x: -len(x[0]))
    acc = {}
    for g in data.get("groups", []):
        pid = next((cid for p, cid in pref if g["a"].startswith(p)), None)
        if not pid:
            continue
        a = acc.setdefault(pid, {"n": 0, "d": [], "g": 0, "f": 0})
        ds = [i[5] for i in g["i"] if i[5] is not None]
        if not ds:
            continue
        a["g"] += 1
        a["n"] += len(ds)
        a["d"] += [x for x in ds if x > 0.004]
        if min(ds) <= 0.004:
            a["f"] += 1
    out = {pid: {"p": round(100 * len(a["d"]) / a["n"]) if a["n"] else 0, "m": round(statistics.median(a["d"]), 2) if a["d"] else 0,
                 "g": a["g"], "f": a["f"], "n": a["n"]} for pid, a in acc.items()}
    return out, data.get("platnost") or ""


def _eur(x):
    return f"{x:.2f}".replace(".", ",") + " €"


def _lek_href(odb):
    from urllib.parse import quote
    return "/lekarne/?typ=lekari&odb=" + quote(odb)


CSS = """
.wrap:has(#t3){max-width:1180px}
.t3{--t3-bg:#05070a;--t3-ink:#f2f5f7;--t3-mut:#aeb7c4;--t3-line:rgba(255,255,255,.1);display:grid;gap:14px}
.t3-bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between}
.t3-tabs{display:flex;gap:4px;padding:4px;border-radius:14px;background:var(--surface);border:1px solid var(--line);max-width:100%;overflow-x:auto}
.t3-tabs button{min-height:44px;padding:0 16px;border-radius:10px;border:0;background:transparent;color:var(--muted);font:600 15px var(--font-body,inherit);cursor:pointer;white-space:nowrap}
.t3-tabs button[aria-selected="true"]{background:var(--accent);color:var(--accent-ink)}
.t3-tabs button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.t3-main{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);gap:20px;align-items:start}
.t3-stage{position:relative;height:min(720px,calc(100svh - 150px));min-height:520px;border-radius:24px;overflow:hidden;color:var(--t3-ink);
  background:radial-gradient(circle at 50% 42%,rgba(139,124,255,.22),transparent 62%),radial-gradient(circle at 50% 100%,rgba(61,245,176,.10),transparent 50%),var(--t3-bg);
  border:1px solid rgba(139,124,255,.28);zoom:calc(1 / var(--z,1))}
.t3-host{position:absolute;inset:0}
.t3-canvas{position:absolute;inset:0;display:block;touch-action:none}
.t3-fallback{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;padding:24px}
.t3-fallback svg{height:100%;max-height:560px;width:auto}
.t3-fallback .bd{fill:none;stroke:#b3a8ff;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}
.t3.on .t3-fallback{display:none}
.t3-spots{position:absolute;inset:0;pointer-events:none;display:none}
.t3.on .t3-spots{display:block}
.t3-spot{position:absolute;left:0;top:0;pointer-events:auto;cursor:pointer;display:flex;align-items:center;gap:6px;margin:-7px 0 0 -7px;transition:opacity .2s;font-size:calc(12px * var(--z,1))}
.t3-spot i{width:14px;height:14px;border-radius:50%;background:var(--c);border:2px solid var(--t3-bg);box-shadow:0 0 0 1px var(--c),0 0 12px var(--c);flex:none}
.t3-spot b{font:600 1em/1.2 var(--font-body,inherit);color:var(--t3-ink);background:rgba(5,7,10,.78);border:1px solid var(--c);border-radius:8px;padding:2px 8px;white-space:nowrap;display:none}
.t3-spot.lab b:not(:empty),.t3-spot:hover b:not(:empty){display:block}
.t3-spot.sel i{transform:scale(1.25)}
.t3-spot.sel b{background:var(--c);color:#05070a}
.t3-spot.back{opacity:.28}
.t3-spot.dim{opacity:.18}
.t3-hud{position:absolute;left:16px;top:14px;font:11px/1.6 var(--font-mono,monospace);color:#8e99a8;letter-spacing:.06em;text-transform:uppercase;pointer-events:none;max-width:60%}
.t3-ctrl{position:absolute;right:12px;top:12px;display:flex;flex-direction:column;gap:6px}
.t3-ctrl button{width:44px;height:44px;border-radius:12px;border:1px solid var(--t3-line);background:rgba(255,255,255,.05);color:var(--t3-ink);display:grid;place-items:center;cursor:pointer}
.t3-ctrl button:hover{border-color:rgba(139,124,255,.6)}
.t3-ctrl button:focus-visible{outline:2px solid #3df5b0;outline-offset:2px}
.t3:not(.on) .t3-ctrl{display:none}
.t3-legend{position:absolute;left:16px;right:16px;bottom:14px;margin:0;display:flex;align-items:center;gap:10px;font-size:12px;color:var(--t3-mut)}
.t3-legend span.g{flex:1;height:8px;border-radius:6px;background:linear-gradient(90deg,#8b7cff,#ffb547,#ff8a3d,#ff4d4d)}
.t3-go{display:none}
.t3-side{display:grid;gap:12px;min-width:0}
.t3-chips{display:flex;flex-wrap:wrap;gap:6px}
.t3-chips button{min-height:40px;padding:4px 12px 4px 10px;border-radius:12px;border:1px solid var(--line);background:var(--surface);color:var(--ink);font:500 14px var(--font-body,inherit);display:inline-flex;align-items:center;gap:8px;cursor:pointer}
.t3-chips button::before{content:"";width:10px;height:10px;border-radius:50%;background:var(--c);box-shadow:0 0 8px var(--c)}
.t3-chips button[aria-pressed="true"]{border-color:var(--c);box-shadow:0 0 0 1px var(--c) inset}
.t3-chips button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.t3-panel{border-radius:22px;border:1px solid var(--line);background:var(--surface);padding:20px;display:grid;gap:14px;min-width:0}
.t3-panel h2{margin:0;font-size:24px;line-height:1.2;display:flex;align-items:center;gap:10px}
.t3-panel h2 .d{width:14px;height:14px;border-radius:50%;background:var(--c);box-shadow:0 0 10px var(--c);flex:none}
.t3-panel p{margin:0;font-size:15px;line-height:1.5}
.t3-mut{color:var(--muted);font-size:14px}
.t3-st{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.t3-st div{border-radius:14px;background:var(--raise,rgba(127,127,127,.06));border:1px solid var(--line);padding:10px 14px}
.t3-st b{display:block;font:600 24px/1.2 var(--font-mono,monospace)}
.t3-st .am{color:var(--save)}.t3-st .mi{color:var(--accent)}
.t3-st span{font-size:13px;color:var(--muted)}
.t3-flow{list-style:none;margin:0;padding:0;counter-reset:f}
.t3-flow>li{counter-increment:f;display:grid;grid-template-columns:28px minmax(0,1fr);gap:8px;padding:12px 0;border-top:1px solid var(--line)}
.t3-flow>li::before{content:"0" counter(f);font:600 13px/1.6 var(--font-mono,monospace);color:var(--violet)}
.t3-flow .t3-l{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:0 0 8px}
.t3-links{display:flex;flex-wrap:wrap;gap:6px}
.t3-links a{display:inline-flex;align-items:center;min-height:38px;padding:4px 12px;border-radius:10px;border:1px solid var(--line);color:var(--ink);text-decoration:none;font-size:15px}
.t3-links a:hover{border-color:var(--c,var(--accent))}
.t3-links a.go{border-color:color-mix(in srgb,var(--accent) 50%,transparent);color:var(--ink)}
.t3-rank{list-style:none;margin:0;padding:0;display:grid;gap:4px}
.t3-rank button{width:100%;display:grid;grid-template-columns:minmax(0,10em) minmax(0,1fr) 3.4em 4.6em;gap:10px;align-items:center;min-height:40px;padding:4px 6px;border:0;border-radius:10px;background:transparent;color:var(--ink);font:500 14px var(--font-body,inherit);text-align:left;cursor:pointer}
.t3-rank button:hover{background:var(--raise,rgba(127,127,127,.06))}
.t3-rank .bar{height:10px;border-radius:6px;background:rgba(127,127,127,.15);overflow:hidden}
.t3-rank .bar i{display:block;height:100%;border-radius:6px;background:linear-gradient(90deg,#8b7cff,var(--h))}
.t3-rank .n{font:600 14px var(--font-mono,monospace);text-align:right}
.t3-rank .m{font:13px var(--font-mono,monospace);text-align:right;color:var(--muted)}
.t3-my{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.t3-my li{display:grid;grid-template-columns:12px minmax(0,1fr) auto;gap:12px;align-items:start;padding:12px 14px;border-radius:14px;border:1px solid var(--line)}
.t3-my li>i{width:12px;height:12px;border-radius:50%;background:var(--c);box-shadow:0 0 8px var(--c);margin-top:5px}
.t3-my a{font-weight:600}
.t3-my .pr{font:600 15px var(--font-mono,monospace);text-align:right;white-space:nowrap}
.t3-my small{display:block;font-size:13px;color:var(--muted)}
.t3-my .sv{color:var(--accent)}
.t3-sum{display:flex;flex-wrap:wrap;gap:12px 22px;padding:14px 16px;border-radius:16px;border:1px solid color-mix(in srgb,var(--accent) 40%,transparent);background:var(--accent-soft)}
.t3-sum b{display:block;font:600 22px var(--font-mono,monospace)}
.t3-sum span{font-size:13px;color:var(--muted)}
.t3-cta{display:inline-flex;align-items:center;min-height:44px;padding:0 18px;border-radius:12px;background:var(--accent);color:var(--accent-ink);text-decoration:none;font-weight:600;justify-self:start}
.t3-note{font-size:12px;color:var(--muted);margin:0}
.t3.nojs .t3-tabs,.t3.nojs .t3-chips{display:none}
:root[data-eff="light"]:not([data-contrast]) .t3-stage{border-color:rgba(91,71,214,.35)}
:root[data-contrast] .t3-stage{border:2px solid #fff}
.telo-all{margin-top:8px}
.telo-parts{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px}
.telo-part{border:1px solid var(--line);border-radius:18px;padding:16px 18px;scroll-margin-top:100px;background:var(--surface)}
.telo-part:target{border-color:var(--c);box-shadow:0 0 0 2px var(--c)}
.telo-part h3{display:flex;align-items:center;gap:10px;margin:0 0 6px;font-size:19px}
.telo-part h3::before{content:"";width:12px;height:12px;border-radius:50%;background:var(--c);box-shadow:0 0 10px var(--c);flex:none}
.telo-part ul{list-style:none;margin:0 0 10px;padding:0;display:flex;flex-wrap:wrap;gap:6px}
.telo-part li a{display:inline-flex;min-height:36px;align-items:center;padding:4px 12px;border-radius:10px;border:1px solid var(--line);text-decoration:none;color:var(--ink);font-size:15px}
.telo-part li a:hover{border-color:var(--c);color:var(--ink)}
.telo-part .tp-s{font-size:14px;color:var(--muted);margin:0 0 8px}
.telo-part .tp-l{font-size:12px;font-family:var(--font-mono);letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:10px 0 6px}
@media (max-width:899px){
  .t3-main{grid-template-columns:1fr}
  .t3-stage{height:max(360px,52svh);min-height:0}
  .t3-hud{display:none}
  .t3-go:not([hidden]){display:flex;align-items:center;gap:8px;position:absolute;left:12px;bottom:12px;max-width:calc(100% - 24px);min-height:44px;padding:0 14px;border-radius:12px;border:1px solid var(--c,#3df5b0);background:rgba(5,7,10,.85);color:#f2f5f7;font:600 14px var(--font-body,inherit);cursor:pointer}
  .t3-go::after{content:"↓";color:var(--c,#3df5b0)}
  .t3-tabs{width:100%;box-sizing:border-box;background:var(--surface-solid,var(--bg))}
  .t3-tabs button{flex:1;padding:0 10px;font-size:14px}
  .t3-chips{flex-wrap:nowrap;overflow-x:auto;margin:0 -18px;padding:2px 18px 4px;scrollbar-width:none}
  .t3-chips button{flex:none}
  .t3-panel{padding:16px}
  .t3-rank button{grid-template-columns:minmax(0,8.5em) minmax(0,1fr) 3.2em 4.4em;gap:8px;font-size:13px}
}
@media (max-width:420px){.t3-tabs button{font-size:13px;padding:0 6px}}
"""

ICON = {
    "l": '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
    "r": '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>',
    "p": '<path d="M12 5v14M5 12h14"/>',
    "m": '<path d="M5 12h14"/>',
    "c": '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/>',
}


def _ic(k):
    return f'<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICON[k]}</svg>'


def build_telo(c):
    esc, page, write, crumbs, breadcrumb_ld, urls = c["esc"], c["page"], c["write"], c["crumbs"], c["breadcrumb_ld"], c["urls"]
    exists = c.get("exists", lambda p: True)
    st, platnost = _stats()
    parts_js, dots, cards = [], "", ""
    for cid, name, short, col, anchor, organs, (x, y), chor, atc, lek, pref, skin in CASTI:
        chor = [(f"/choroby/{s}/", t) for s, t in chor if exists(f"/choroby/{s}/")]
        atc = [(f"/skupina/{k}/", t) for k, t in atc if exists(f"/skupina/{k}/")]
        lek = [(t, _lek_href(o)) for t, o in lek]
        s = st.get(cid)
        parts_js.append({"id": cid, "n": name, "s": short, "c": col, "a": anchor, "o": organs, "skin": skin,
                         "ch": chor, "atc": atc, "lek": lek, "pref": pref, "st": s})
        dots += (f'<a href="#{cid}" data-part="{cid}" aria-label="{esc(name)}"><circle cx="{x}" cy="{y}" r="9" fill="{col}" fill-opacity=".45" stroke="{col}" stroke-width="2"/></a>')
        ch = "".join(f'<li><a href="{h}">{esc(t)}</a></li>' for h, t in chor)
        sk = "".join(f'<li><a href="{h}">{esc(t)}</a></li>' for h, t in atc)
        lk = "".join(f'<li><a href="{h}">{esc(t)} na mape</a></li>' for t, h in lek)
        sline = (f'<p class="tp-s">Doplatok má {s["p"]} % balení (medián {_eur(s["m"])}). Liek bez doplatku má {s["f"]} z {s["g"]} skupín.</p>'
                 if s and s["n"] else "")
        cards += f"""<section class="telo-part" id="{cid}" style="--c:{col}">
      <h3>{esc(name)}</h3>
      {sline}
      {f'<p class="tp-l">Ochorenia a lieky</p><ul>{ch}</ul>' if ch else ''}
      {f'<p class="tp-l">Skupiny liekov</p><ul>{sk}</ul>' if sk else ''}
      <p class="tp-l">Lekár a nemocnica</p>
      <ul>{lk}<li><a href="/nemocnice/">Nemocnice</a></li></ul>
    </section>"""
    fig = f"""<svg viewBox="0 0 200 400" role="img" aria-labelledby="telo-fig-t"><title id="telo-fig-t">Postava človeka s bodmi pre časti tela</title>
      <ellipse class="bd" cx="100" cy="42" rx="26" ry="32"/>
      <path class="bd" d="M86 72 80 92 46 104 34 190 40 250M114 72 120 92 154 104 166 190 160 250M68 100 64 210 70 232 82 390M132 100 136 210 130 232 118 390M100 232 98 390M70 232h60M80 92h40"/>
      <path class="bd" style="stroke-opacity:.25" d="M64 130h72M62 160h76M64 190h72M100 92v140"/>
      {dots}</svg>"""
    v3d = hashlib.sha1((SITE / "telo3d.js").read_bytes()).hexdigest()[:10] if (SITE / "telo3d.js").exists() else "0"
    data = {"parts": parts_js, "platnost": platnost, "src": f"/telo3d.js?v={v3d}"}
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    crumb_items = [("Domov", "/"), ("3D telo", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">3D telo · beta</p>
    <h1 class="page-h1">Ťuknite, kde to bolí</h1>
    <p class="page-sub">Ochorenia, lieky bez doplatku, lekári a lekárne pre každú časť tela. Telom otočíte potiahnutím, v režime Moje lieky uvidíte, čo liečite a koľko môžete ušetriť.</p>
  </section>
  <div id="t3" class="t3 nojs">
    <div class="t3-bar">
      <div class="t3-tabs" role="tablist" aria-label="Režim zobrazenia">
        <button type="button" role="tab" id="t3-tab-vseob" data-mode="vseob" aria-selected="true" aria-controls="t3-panel">Všeobecne</button>
        <button type="button" role="tab" id="t3-tab-moje" data-mode="moje" aria-selected="false" aria-controls="t3-panel" tabindex="-1">Moje lieky</button>
        <button type="button" role="tab" id="t3-tab-dopl" data-mode="dopl" aria-selected="false" aria-controls="t3-panel" tabindex="-1">Doplatky na Slovensku</button>
      </div>
    </div>
    <div class="t3-main">
      <div class="t3-stage" id="t3-stage">
        <div class="t3-host" id="t3-host">
          <div class="t3-fallback">{fig}</div>
          <div class="t3-spots" id="t3-spots" aria-hidden="true"></div>
        </div>
        <div class="t3-hud" id="t3-hud" aria-hidden="true">Hologram · potiahnite = otočiť</div>
        <div class="t3-ctrl">
          <button type="button" data-act="l" aria-label="Otočiť doľava">{_ic("l")}</button>
          <button type="button" data-act="r" aria-label="Otočiť doprava">{_ic("r")}</button>
          <button type="button" data-act="p" aria-label="Priblížiť">{_ic("p")}</button>
          <button type="button" data-act="m" aria-label="Oddialiť">{_ic("m")}</button>
          <button type="button" data-act="c" aria-label="Celé telo">{_ic("c")}</button>
        </div>
        <button type="button" class="t3-go" id="t3-go" hidden></button>
        <p class="t3-legend" id="t3-legend" hidden><span>menej</span><span class="g"></span><span>viac balení s doplatkom</span></p>
      </div>
      <div class="t3-side">
        <div class="t3-chips" id="t3-chips" role="group" aria-label="Časti tela"></div>
        <div class="t3-panel" id="t3-panel" role="tabpanel" aria-labelledby="t3-tab-vseob" aria-live="polite">
          <h2>Vyberte časť tela</h2>
          <p class="t3-mut">Ťuknite na svietiaci bod na tele alebo na časť tela v zozname nižšie.</p>
        </div>
        <p class="t3-note">Orientačné informácie, nenahrádzajú vyšetrenie ani radu lekára. Pri náhlej silnej bolesti volajte 155.</p>
      </div>
    </div>
  </div>
  <section class="telo-all" aria-labelledby="telo-all-h">
    <h2 id="telo-all-h">Všetky časti tela</h2>
    <div class="telo-parts">{cards}</div>
  </section>
  <p class="hint">Rozdelenie je orientačné a slúži na rýchle nájdenie informácií. Štatistiky doplatkov sú zo zoznamu kategorizovaných liekov MZ SR{f" platného od {esc(platnost)}" if platnost else ""}. Nenahrádza vyšetrenie ani radu lekára.</p>
  <script type="application/json" id="t3-data">{data_json}</script>"""
    write("/telo/", page("3D telo – lieky, lekári a doplatky podľa časti tela",
                         "Interaktívne 3D telo: ťuknite na časť tela a uvidíte ochorenia, lieky bez doplatku, lekárov na mape a lekárne. Moje lieky na tele a kde Slováci doplácajú najviac.",
                         "/telo/", body, breadcrumb_ld(crumb_items), script='<script src="/telo.js" defer></script>'))
    urls.append(("/telo/", "0.5"))
