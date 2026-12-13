"""Indikátory kvality VšZP na stránkach nemocníc (/nemocnica/<slug>/) a prehľad /kvalita-nemocnic/.

Dáta: data/kvalita.json (build_kvalita.py). Úroveň 0 – 4 počíta VšZP za každé oddelenie oproti strednej hodnote
nemocníc rovnakého typu (univerzitné a fakultné / ostatné) podľa nariadenia vlády č. 752/2004 Z. z. Vlastné poradie
nemocníc nerobíme: nemocnice radíme podľa kraja a názvu a pri každej uvádzame úrovne jej oddelení.

Oddelenia intenzívnej, paliatívnej a dlhodobej starostlivosti majú úmrtnosť prirodzene vysokú (liečia najťažšie stavy),
ukazovatele nie sú očistené o závažnosť pacientov – preto ich v súhrne a pri diagnózach nepočítame, uvádzame ich len
v úplnom zozname oddelení.
"""
import json
import re
import unicodedata

LVL = {4: ("výrazne lepší", "q4"), 3: ("lepší", "q3"), 2: ("priemer", "q2"), 1: ("horší", "q1"), 0: ("výrazne horší", "q0")}
# diagnózy a výkony, pri ktorých má pacient zmysel porovnávať nemocnice (kód → nadpis, krátky popis)
DIAG = [("1.4", "Infarkt myokardu", "úmrtie po neodkladnom prijatí, vek 35 – 74 rokov"),
        ("1.5", "Cievna mozgová príhoda", "úmrtie pri akútnej mozgovej príhode"),
        ("1.3", "Zlomenina krčka stehennej kosti", "úmrtnosť, vek nad 65 rokov"),
        ("1.6", "Náhrada bedrového kĺbu", "úmrtie po operácii"),
        ("1.2", "Koronárna intervencia (PCI)", "úmrtnosť po roztiahnutí vencovitej tepny")]
HLAVNE = ["1.1", "1.4", "1.5", "1.3", "1.6", "1.2", "1.8", "1.13", "1.14", "1.15", "1.16", "1.17", "1.18", "1.9", "1.7", "1.10", "1.12"]
ICU = re.compile(r"ANESTÉZ|INTENZÍV|\bJIS\b|^JIS|JEDNOTKA INTENZ|PALIAT|DLHODOBO|HOSPIC|OŠETROVATEĽSK", re.I)
KRAJ = {"BL": "Bratislavský kraj", "TA": "Trnavský kraj", "TC": "Trenčiansky kraj", "NI": "Nitriansky kraj",
        "ZI": "Žilinský kraj", "BC": "Banskobystrický kraj", "PV": "Prešovský kraj", "KI": "Košický kraj"}
TYP = {"UFN": "univerzitné a fakultné nemocnice", "OST": "ostatné nemocnice"}

CSS = """<style>
.kq-chip{display:inline-flex;gap:6px;align-items:center;padding:3px 10px;border-radius:99px;font-size:15px;border:1px solid var(--line);margin:2px 4px 2px 0;white-space:nowrap}
.kq-chip i{width:10px;height:10px;border-radius:50%;display:inline-block;flex:none}
.q4 i{background:#0e9f6e}.q3 i{background:#5cc49a}.q2 i{background:#9aa3ae}.q1 i{background:#f0a35e}.q0 i{background:#d9534f}
.kq-sum{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:12px 0}
.kq-sum div{border:1px solid var(--line);border-radius:14px;padding:12px 14px}.kq-sum b{display:block;font-size:26px}.kq-sum span{color:var(--muted);font-size:15px}
.kq-sum .g b{color:#0e9f6e}.kq-sum .b b{color:#d9534f}
.kq-t{width:100%;border-collapse:collapse;margin:10px 0}.kq-t th,.kq-t td{text-align:left;vertical-align:top;padding:9px 6px;border-top:1px solid var(--line)}
.kq-t th[scope=row]{font-weight:500;width:38%}.kq-t small{color:var(--muted);display:block;font-weight:400}
.kq-leg{display:flex;flex-wrap:wrap;gap:4px;margin:8px 0}
details.kq-all summary{cursor:pointer;font-weight:600;padding:8px 0}
.kq-k{margin:22px 4px 8px;font-size:20px}
.kq-list li{padding:9px 0;border-top:1px solid var(--line)}.kq-list li>a,.kq-list li>strong{font-weight:600}
.kq-list small{color:var(--muted);margin-left:6px}
</style>"""


def _n(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9]+", " ", s).strip()


def load(DATA):
    f = DATA / "kvalita.json"
    if not f.exists():
        return None
    K = json.loads(f.read_text(encoding="utf-8"))
    return K if K.get("pzs") else None


def match(K, ico, names, city, extra, tok_match):
    """Pracoviská VšZP pre nemocnicu: podľa IČO z registra, inak podľa názvu; pri viacerých pracoviskách podľa obce."""
    if not K:
        return []
    c = [p for p in K["pzs"] if ico and p["ico"] == str(ico).zfill(8)]
    if not c:
        c = [p for p in K["pzs"] if any(nm and tok_match(p["n"], nm) for nm in names)]
    if len(c) <= 1:
        return c
    cn = _n(city)
    by_city = [p for p in c if _n(p["obec"]) == cn] or [p for p in c if cn and _n(p["obec"]).split()[0] == cn.split()[0]]
    if len(by_city) > 1 and extra:
        ex = set(_n(extra).split()) - {"ULICA", "NAMESTIE", "CESTA"}
        hit = [p for p in by_city if ex & set(_n(p["n"]).split())]
        if hit:
            by_city = hit
    return by_city if len(by_city) < len(c) or len(c) == 1 else []


def _chip(odb, lv):
    lab, cls = LVL[lv]
    return f'<span class="kq-chip {cls}" title="{lab}"><i></i>{odb} · {lab}</span>'


def _odb(o, esc):
    t = o[0][:1] + o[0][1:].lower()
    return esc(re.sub(r"\s*\(\+jzs\)", " (+JZS)", t))


def summary(ps):
    cnt = {"g": 0, "a": 0, "b": 0}
    for p in ps:
        for o in p["o"]:
            if ICU.search(o[0]):
                continue
            for k, v in o[2].items():
                cnt["g" if v >= 3 else "a" if v == 2 else "b"] += 1
    return cnt


def legend():
    return '<p class="kq-leg">' + "".join(f'<span class="kq-chip {c}"><i></i>{l}</span>' for _, (l, c) in sorted(LVL.items(), reverse=True)) + "</p>"


def hospital_html(ps, K, esc, city=""):
    """Sekcia na stránke nemocnice."""
    if not ps or not K:
        return ""
    ind = K["ind"]
    cnt = summary(ps)
    tot = sum(cnt.values())
    rows = []
    for k in HLAVNE:
        if k not in ind:
            continue
        chips = [(o, o[2][k]) for p in ps for o in p["o"] if k in o[2] and not ICU.search(o[0])]
        if not chips:
            continue
        rows.append(f'<tr><th scope="row">{esc(ind[k])}</th><td>{"".join(_chip(_odb(o, esc), v) for o, v in chips)}</td></tr>')
    allo = "".join(f'<tr><th scope="row">{_odb(o, esc)}<small>{esc(p["obec"].title()) if len(ps) > 1 else ""}</small></th><td>'
                   + "".join(_chip(esc(ind[k]), v) for k, v in sorted(o[2].items(), key=lambda kv: HLAVNE.index(kv[0]) if kv[0] in HLAVNE else 99)) + "</td></tr>"
                   for p in ps for o in p["o"])
    typ = TYP.get(ps[0]["typ"], "")
    inde = ""
    if city and not any(_n(p["obec"]) == _n(city) for p in ps):
        inde = f'<p class="hint">VšZP uvádza výsledky prevádzkovateľa spolu za pracovisko {esc(", ".join(sorted({p["obec"].title() for p in ps})))}.</p>'
    if not rows and not allo:
        return ""
    return f"""<section class="card kq" id="kvalita">
    <h2>Indikátory kvality VšZP ({K["rok"]})</h2>
    <p>VšZP každý rok porovnáva výsledky oddelení s nemocnicami rovnakého typu ({esc(typ)}): úmrtnosť, opakované hospitalizácie, reoperácie, preležaniny a nemocničné nákazy. Úroveň „priemer“ znamená, že oddelenie je v bežnom pásme.</p>
    {f'<div class="kq-sum"><div class="g"><b>{cnt["g"]}</b><span>lepší ako priemer</span></div><div><b>{cnt["a"]}</b><span>priemer</span></div><div class="b"><b>{cnt["b"]}</b><span>horší ako priemer</span></div></div>' if tot else ""}
    {inde}
    {legend()}
    {f'<table class="kq-t"><tbody>{"".join(rows)}</tbody></table>' if rows else ""}
    <details class="kq-all"><summary>Všetky oddelenia vrátane intenzívnej starostlivosti</summary><table class="kq-t"><tbody>{allo}</tbody></table></details>
    <p class="hint">Ukazovatele nie sú očistené o vek a závažnosť ochorenia pacientov: oddelenie, ktoré lieči ťažšie prípady, môže vyjsť horšie bez toho, aby liečilo zle. Súhrn a tabuľka preto nezahŕňajú oddelenia intenzívnej, paliatívnej a dlhodobej starostlivosti. Ide len o poistencov VšZP. Zdroj: <a href="{esc(K.get("stranka") or K["zdroj"])}" rel="nofollow">VšZP – indikátory kvality {K["rok"]}</a>. <a href="/kvalita-nemocnic/">Ako tomu rozumieť</a>. Nejde o hodnotenie doplatkyliekov.sk.</p>
  </section>"""


def build_overview(c, K, H):
    """Stránka /kvalita-nemocnic/. H = nemocnice s priradenými pracoviskami VšZP (h["kval"])."""
    if not K:
        return 0
    esc, page, write, crumbs, breadcrumb_ld, urls = c["esc"], c["page"], c["write"], c["crumbs"], c["breadcrumb_ld"], c["urls"]
    ind = K["ind"]
    link = {}
    for h in H:
        for p in h.get("kval") or []:
            link.setdefault((p["ico"], p["obec"]), h)
    secs = []
    for k, title, sub in DIAG:
        if k not in ind:
            continue
        by_k = {}
        for p in K["pzs"]:
            ch = [(o, o[2][k]) for o in p["o"] if k in o[2] and not ICU.search(o[0])]
            if ch:
                by_k.setdefault(p["kraj"], []).append((p, ch))
        if not by_k:
            continue
        n_all = sum(len(v) for v in by_k.values())
        parts = []
        for kk, kn in KRAJ.items():
            lst = sorted(by_k.get(kk, []), key=lambda t: t[0]["n"])
            if not lst:
                continue
            lis = []
            for p, ch in lst:
                h = link.get((p["ico"], p["obec"]))
                nm = esc(h["title"]) if h else esc(p["n"].title())
                head = f'<a href="{h["path"]}#kvalita">{nm}</a>' if h else f"<strong>{nm}</strong>"
                lis.append(f'<li>{head}<small>{esc(p["obec"].title())}</small><br>{"".join(_chip(_odb(o, esc), v) for o, v in ch)}</li>')
            parts.append(f'<h4>{kn}</h4><ul class="plain kq-list">{"".join(lis)}</ul>')
        secs.append(f"""<details class="card kp-g" id="d{k.replace('.', '-')}"><summary><span>{esc(title)}<small style="display:block;font-weight:400">{esc(sub)}</small></span><small>{n_all}</small></summary>
    <div style="padding:0 18px 12px">{"".join(parts)}</div></details>""")
    allc = summary(K["pzs"])
    crumb_items = [("Domov", "/"), ("Nemocnice", "/nemocnice/"), ("Kvalita nemocníc", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Nemocnice</p>
    <h1 class="page-h1">Kvalita nemocníc: úmrtnosť, reoperácie, nákazy</h1>
    <p class="page-sub">Ako dopadli oddelenia slovenských nemocníc v indikátoroch kvality, ktoré každý rok vyhodnocuje Všeobecná zdravotná poisťovňa. Podľa diagnózy a nemocnice, bez vlastného poradia.</p>
  </section>
  <section class="card">
    <h2>Čo sa meria</h2>
    <p>VšZP za rok {K["rok"]} vyhodnotila {len(K["pzs"])} pracovísk nemocníc a {sum(len(p["o"]) for p in K["pzs"])} ich oddelení v {len(ind)} ukazovateľoch: celková úmrtnosť, úmrtnosť pri infarkte, mozgovej príhode, zlomenine krčka stehennej kosti a po operáciách, opakované hospitalizácie do 30 a 90 dní, reoperácie, preležaniny a nemocničné nákazy.</p>
    <p>Každé oddelenie dostane úroveň podľa toho, ako ďaleko je jeho výsledok od strednej hodnoty nemocníc rovnakého typu (univerzitné a fakultné sa porovnávajú medzi sebou, ostatné medzi sebou). Pravidlá určuje nariadenie vlády č. 752/2004 Z. z.:</p>
    {legend()}
    <ul class="kp-how">
      <li><strong>Priemer</strong>: výsledok je do jednej štandardnej odchýlky od strednej hodnoty, teda v bežnom pásme.</li>
      <li><strong>Lepší / horší</strong>: o jednu až dve štandardné odchýlky lepší alebo horší; <strong>výrazne</strong>: o viac ako dve.</li>
    </ul>
    <div class="kq-sum"><div class="g"><b>{allc["g"]}</b><span>hodnotení lepších ako priemer</span></div><div><b>{allc["a"]}</b><span>v priemere</span></div><div class="b"><b>{allc["b"]}</b><span>horších ako priemer</span></div></div>
    <p class="hint">Súčty sú za oddelenia mimo intenzívnej, paliatívnej a dlhodobej starostlivosti.</p>
  </section>
  <section class="card">
    <h2>Na čo si dať pozor</h2>
    <ul class="kp-how">
      <li><strong>Výsledky nie sú očistené o závažnosť pacientov.</strong> Veľké nemocnice a špecializované ústavy dostávajú najťažšie prípady, preto môžu mať vyššiu úmrtnosť, aj keď liečia výborne.</li>
      <li><strong>Ide len o poistencov VšZP</strong> (viac ako polovica obyvateľov). Pri malých oddeleniach môže výsledok ovplyvniť pár pacientov.</li>
      <li><strong>Jedno horšie číslo neznamená zlú nemocnicu.</strong> Pozerajte viac ukazovateľov a viac rokov, pri plánovanej operácii sa poraďte s lekárom.</li>
    </ul>
  </section>
  <h2 class="kq-k">Podľa diagnózy</h2>
  <p class="kp-p">Nemocnice sú zoradené podľa kraja a názvu. Pri každej uvádzame úroveň oddelení, ktoré danú diagnózu liečili.</p>
  {"".join(secs)}
  <section class="card">
    <h2>Ďalšie hodnotenia</h2>
    <ul class="plain kp-links">
      <li><a href="/nemocnice/">Nemocnice</a> <small>na stránke každej nemocnice nájdete všetky jej indikátory</small></li>
      <li><a href="https://www.kdesaliecit.sk/" rel="nofollow">Kde sa liečiť (INEKO)</a> <small>nezávislé hodnotenie a rebríčky nemocníc</small></li>
      <li><a href="{esc(K.get("stranka") or K["zdroj"])}" rel="nofollow">VšZP – indikátory kvality</a> <small>pôvodné súbory za všetky ročníky</small></li>
      <li><a href="/cakacie-lehoty/">Čakanie na operáciu</a></li>
    </ul>
    <p class="hint">Zdroj: <a href="{esc(K["zdroj"])}" rel="nofollow">VšZP, indikátory kvality ústavnej starostlivosti {K["rok"]}</a> (súbor {esc(K.get("subor", ""))}), stiahnuté {esc(".".join(reversed(K.get("datum", "").split("-"))))}. Ukazovatele podiel prekladov na JIS a operovanosť nezobrazujeme, lebo vyššia ani nižšia hodnota sama osebe neznamená lepšiu starostlivosť.</p>
  </section>
  <style>
  .kp-how{{padding-left:1.1em;display:grid;gap:8px}} .kp-p{{margin:0 4px 12px}}
  details.kp-g.card{{display:block;padding:0;margin:0 0 10px}}
  .kp-g summary{{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:16px 18px;cursor:pointer;font-weight:600;list-style:none}}
  .kp-g summary::-webkit-details-marker{{display:none}}
  .kp-g summary>small{{margin-left:auto;color:var(--muted);font-weight:400}}
  .kp-g h4{{margin:14px 0 4px}}
  .kp-links li{{padding:6px 0}} .kp-links small{{color:var(--muted);margin-left:6px}}
  </style>
  {CSS}"""
    write("/kvalita-nemocnic/", page("Kvalita nemocníc – úmrtnosť, reoperácie a nákazy podľa VšZP",
                                     f"Indikátory kvality VšZP za rok {K['rok']}: ako dopadli oddelenia slovenských nemocníc pri infarkte, mozgovej príhode, zlomenine stehna, v reoperáciách a nemocničných nákazách.",
                                     "/kvalita-nemocnic/", body, breadcrumb_ld(crumb_items)))
    urls.append(("/kvalita-nemocnic/", "0.6"))
    return 1
