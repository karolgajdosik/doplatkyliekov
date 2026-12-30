"""Stránky nemocníc (/nemocnice/, /nemocnica/<slug>/) a dostupnosti lekárov (/dostupnost-lekarov/, …/<okres>/).

Zdroje (žiadne vlastné hodnotenie, len úradné údaje so zdrojom a dátumom):
- data/lekari.json „nemocnice“ – pracoviská z registrov zdravotníckych zariadení samosprávnych krajov (e-VÚC):
  adresa, súradnice, druh, oddelenia (Košický kraj v e-VÚC chýba),
- data/nemocnice.json (build_nemocnice.py):
  siet   – rozhodnutia MZ SR o zaradení do siete nemocníc (úroveň, PDF rozhodnutia),
  cakanie – analýza ÚDZS o čakajúcich na plánovanú starostlivosť (súhrn, nemocnice s najvyšším podielom prekročenej lehoty),
  vos    – vyhodnotenie optimálnej siete ambulancií ÚDZS (všeobecní lekári, pediatri, gynekológovia, špecialisti) podľa okresov.
Hodnotenie nemocníc INEKO len odkazujeme (kdesaliecit.sk), poradie nepreberáme.
"""
import json
import math
import re
import unicodedata

import build_kvalita_pages as kvp

CSS = """
/* nemocnice a dostupnosť lekárov (build_nemocnice_pages.py) */
.nm-list li { padding: 8px 0; border-top: 1px solid var(--line); }
.nm-list li:first-child { border-top: 0; }
.nm-list small, .nm-cnt { color: var(--muted); margin-left: 6px; font-weight: 400; }
.nm-list .tag { margin-left: 6px; vertical-align: 1px; white-space: nowrap; }
.nm-odd { columns: 2 220px; column-gap: 24px; padding-left: 18px; }
.nm-odd li { break-inside: avoid; padding: 2px 0; }
.nm-acts { display: flex; flex-wrap: wrap; gap: 10px; }
.nm-btn { display: inline-flex; align-items: center; min-height: 44px; padding: 0 16px; border-radius: 999px; text-decoration: none; }
.nm-tw { overflow-x: auto; margin: 0 -4px; }
.nm-t { width: 100%; border-collapse: collapse; margin: 10px 0; font-size: 15px; }
.nm-t caption { text-align: left; font-weight: 600; padding-bottom: 8px; }
.nm-t th, .nm-t td { padding: 9px 6px; border-top: 1px solid var(--line); text-align: left; vertical-align: top; }
.nm-t thead th { font-size: 12px; font-family: var(--font-mono); text-transform: uppercase; letter-spacing: .06em; color: var(--muted); font-weight: 500; }
.nm-t td, .nm-t thead th + th { text-align: right; white-space: nowrap; }
.nm-t td small { display: block; color: var(--muted); font-size: 12px; }
.nm-sas th[scope="row"] { font-weight: 400; }
.nm-sas th[scope="row"]::first-letter { text-transform: uppercase; }
.nm-lo { color: var(--save); } .nm-ok { color: var(--accent); }
.nm-legend { display: flex; flex-wrap: wrap; gap: 14px; font-family: var(--font-mono); font-size: 13px; }
.nm-legend span::before { content: ""; display: inline-block; width: 10px; height: 10px; border-radius: 50%; background: currentColor; margin-right: 6px; }
.nm-legend .nm-mid { color: var(--muted); }
.nm-boxes { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin-bottom: 8px; }
.nm-box { border: 1px solid var(--line); border-radius: 14px; padding: 14px 16px; }
.nm-box h3 { font-size: 15px; margin: 0 0 6px; }
.nm-box .nm-big { font-size: 30px; font-weight: 600; margin: 0; }
.nm-box.nm-lo, .nm-box.nm-ok { color: inherit; }
.nm-box.nm-lo .nm-big { color: var(--save); } .nm-box.nm-ok .nm-big { color: var(--accent); }
.nm-box .nm-cap { color: var(--muted); font-size: 13px; margin: 0 0 8px; }
.nm-box li { padding: 2px 0; font-size: 14.5px; }
.nm-jump { margin-top: 8px; }
"""

NCZI = "https://ecakacielistiny.npz.sk/"
INEKO = "https://www.kdesaliecit.sk/"
MZ_SIET = "https://www.health.gov.sk/odbornik/klasifikacie-katalogy-a-registre/siet-nemocnic"
UDZS_CAK = "https://www.udzs-sk.sk/"

KRAJE = [("BA", "bsk", "Bratislavský kraj"), ("TT", "ttsk", "Trnavský kraj"), ("TN", "tsk", "Trenčiansky kraj"),
         ("NR", "nsk", "Nitriansky kraj"), ("ZA", "zsk", "Žilinský kraj"), ("BB", "bbsk", "Banskobystrický kraj"),
         ("PO", "psk", "Prešovský kraj"), ("KE", "ksk", "Košický kraj")]
KRAJ_NAZOV = {k: n for k, _, n in KRAJE}
EVUC_KRAJ = {e: k for k, e, _ in KRAJE}

KAT = {
    "I": ("Nemocnica I. úrovne", "Základná nemocnica v sieti. Zložitejšie výkony robia nemocnice vyššej úrovne."),
    "II-V": ("Nemocnica II. – V. úrovne", "Nemocnica vyššej úrovne siete. Čím vyššia úroveň, tým zložitejšie výkony smie robiť; presnú úroveň uvádza rozhodnutie."),
    "P": ("Partnerská nemocnica", "Partnerská nemocnica siete. Rozsah starostlivosti, ktorú smie poskytovať, uvádza rozhodnutie."),
    "S": ("Špecializovaná nemocnica", "Ostatná špecializovaná nemocnica siete. Rozsah starostlivosti uvádza rozhodnutie."),
}

# obce s nemocnicou, ktoré nie sú sídlom okresu → okres (pre odkaz na dostupnosť lekárov)
OBEC_OKRES = {
    "Bojnice": "Prievidza", "Handlová": "Prievidza", "Šahy": "Levice", "Hronovce": "Levice", "Hnúšťa": "Rimavská Sobota",
    "Číž": "Rimavská Sobota", "Sliač": "Zvolen", "Kováčová": "Zvolen", "Veľké Zálužie": "Nitra", "Lehnice": "Dunajská Streda",
    "Dunajská Lužná": "Senec", "Ľubochňa": "Ružomberok", "Trstená": "Tvrdošín", "Vysoké Tatry": "Poprad",
    "Muránska Huta": "Revúca", "Kremnica": "Žiar nad Hronom",
}

STOP = {"a", "s", "r", "o", "n", "spol", "as", "sro", "no", "v", "na", "pri", "so", "sv", "nemocnica", "nemocnice",
        "poliklinikou", "fakultna", "univerzitna", "vseobecna", "agel", "mudr", "sidlom", "fn", "nsp"}


def norm_tokens(s):
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return {w for w in re.findall(r"[a-z0-9]+", s) if w not in STOP and len(w) > 1}


def full_tokens(s):
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return {w for w in re.findall(r"[a-z0-9]+", s) if w not in {"a", "s", "r", "o", "n", "as", "sro", "no"}}


def operator(name):
    m = re.search(r"\(([^()]*)\)\s*$", name)
    return (m.group(1) if m else name).strip()


def city_of(addr):
    last = addr.split(",")[-1].strip()
    return re.sub(r"^\d{3}\s?\d{2}\s+", "", last).strip()


def okres_of(city, okresy):
    for c in (city, city.split("-")[0].strip()):
        if c in okresy:
            return c
        if c in OBEC_OKRES:
            return OBEC_OKRES[c]
    return None


def skd(iso):
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", str(iso or ""))
    return f"{int(m.group(3))}. {int(m.group(2))}. {m.group(1)}" if m else str(iso or "")


def thous(v):
    return f"{v:,}".replace(",", "\u00a0") if isinstance(v, int) else str(v)


def pct(x):
    return "–" if x is None else f"{round(x * 100)} %"


def num(x):
    if x is None:
        return "–"
    return (f"{x:.1f}".rstrip("0").rstrip(".")).replace(".", ",")


def chyba_txt(x):
    """„chýba 1 ambulancia“, „chýbajú 3 ambulancie“, „chýba 13 ambulancií“, „chýba 2,5 ambulancie“."""
    if x is None:
        return "počet chýbajúcich ambulancií neuvedený"
    if x != int(x):
        return f"chýba {num(x)} ambulancie"
    return f"chýba {num(x)} ambulancia" if x == 1 else f"chýbajú {num(x)} ambulancie" if 2 <= x <= 4 else f"chýba {num(x)} ambulancií"


def lvl(x):
    """CSS trieda podľa miery naplnenia (len vizuálne odlíšenie úradného čísla, nie hodnotenie)."""
    if x is None:
        return ""
    return "lo" if x < 0.8 else ("mid" if x < 1 else "ok")


PTS = []
IC_HOSP = ('<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
           '<path d="M4 21V5l8-3 8 3v16"/><path d="M10 9h4M12 7v4M9 21v-5h6v5"/></svg>')
FIND_JS = """<script>
(function () {
  var q = document.getElementById('nm-q'), res = document.getElementById('nm-res'); if (!q) return;
  function n(s) { return s.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase(); }
  var items = [].slice.call(document.querySelectorAll('.nm-cards li')).map(function (li) { return [li, n(li.getAttribute('data-q') || '')]; });
  q.addEventListener('input', function () {
    var t = n(q.value.trim()).split(/\\s+/).filter(Boolean), c = 0;
    items.forEach(function (x) { var ok = t.every(function (w) { return x[1].indexOf(w) >= 0; }); x[0].hidden = !ok; if (ok) c++; });
    document.querySelectorAll('.nm-kraj').forEach(function (s) { s.hidden = t.length && !s.querySelector('li:not([hidden])'); if (t.length) s.open = !s.hidden; });
    res.textContent = t.length ? (c ? 'Nájdené: ' + c : 'Nič sme nenašli – skúste iné slovo.') : '';
  });
})();
</script>"""

# --- vizuálne prvky sekcie (7. 12. 2026) ---
BB = (16.80, 22.60, 47.72, 49.62)  # lon min/max, lat min/max Slovenska


def _xy(lat, lon, w=400, h=200):
    x = (lon - BB[0]) / (BB[1] - BB[0]) * w
    y = (BB[3] - lat) / (BB[3] - BB[2]) * h
    return round(x, 1), round(y, 1)


def dotmap(H, pts, mz_rest_n=0):
    """SVG: obrys Slovenska z lekární (mriežka bodov) + nemocnice farbou podľa siete."""
    cells = set()
    for lat, lon in pts:
        x, y = _xy(lat, lon)
        cells.add((int(x // 6), int(y // 6)))
    grid = "".join(f'<circle cx="{cx * 6 + 3}" cy="{cy * 6 + 3}" r="1.7"/>' for cx, cy in sorted(cells))
    kat_cls = {"I": "k1", "II-V": "k2", "P": "kp", "S": "ks"}
    dots = "".join(f'<circle class="{kat_cls.get((h["mz"] or {}).get("kat"), "k0")}" cx="{_xy(h["lat"], h["lon"])[0]}" cy="{_xy(h["lat"], h["lon"])[1]}" r="3.4"/>'
                   for h in sorted(H, key=lambda h: -h["lat"]))
    return (f'<svg class="nm-map" viewBox="-6 -6 412 212" role="img" aria-label="Mapa {len(H)} nemocníc na Slovensku">'
            f'<g class="g">{grid}</g><g class="h">{dots}</g></svg>')


def aerial(lat, lon, z=17):
    """Letecký pohľad: 3×3 dlaždice ortofotomozaiky (Freemap.sk, údaje GKÚ/NLC) so stredom na nemocnici."""
    n = 2 ** z
    fx = (lon + 180) / 360 * n
    fy = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * n
    tx, ty = int(fx), int(fy)
    ox, oy = (fx - tx) * 256, (fy - ty) * 256  # posun, aby bol bod v strede
    imgs = "".join(f'<img src="https://ofmozaika.tiles.freemap.sk/{z}/{tx + dx}/{ty + dy}.jpg" alt="" width="256" height="256" loading="lazy" decoding="async">'
                   for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    return (f'<div class="nm-aer"><div class="nm-aer-t" style="transform:translate({round(-ox + 128 - 256)}px,{round(-oy + 128 - 256)}px)">{imgs}</div>'
            f'<span class="nm-pin"></span><span class="nm-aer-c">Ortofoto © GKÚ, NLC · Freemap.sk</span></div>')


def ring(x, label, big=False):
    """Kruhový ukazovateľ miery naplnenia (len zobrazenie úradného čísla)."""
    if x is None:
        return ""
    p = max(0, min(100, round(x * 100)))
    return (f'<div class="nm-ring nm-{lvl(x)}{" big" if big else ""}" style="--p:{p}"><svg viewBox="0 0 36 36"><circle class="t" cx="18" cy="18" r="15.9"/>'
            f'<circle class="v" cx="18" cy="18" r="15.9" pathLength="100" stroke-dasharray="{p} 100"/></svg>'
            f'<b>{round(x * 100)}<small>%</small></b><span>{label}</span></div>')


ODD_GROUPS = [
    ("Intenzívna starostlivosť", "icu", r"JIS|ARO|OAIM|anestéz|intenzív|resusc"),
    ("Chirurgické odbory", "sur", r"chirurg|ortoped|úraz|traumat|urolog|neurochir|ORL|otorino|oftalm|očn|plastick|cievn|kardiochir|hrudn"),
    ("Ženy a deti", "kid", r"gynek|pôrod|novoroden|neonat|pediatr|detsk|dorast"),
    ("Interné odbory", "int", r"vnútorn|intern|kardiol|gastro|nefrol|endokr|pneumo|ftizeo|infekt|reumat|hemat|onkol|geriat|diabet"),
    ("Nervy a psychika", "neu", r"neurol|psychiat|psychol|drog|závislost|návyk"),
]


# --- doplnkové údaje (data/nemocnice_extra.json, build_nemocnice_extra.py) ---
EXTRA_ROWS = []   # nemocnice mimo e-VÚC pre mapu (sluzba.json „n“)
ZZS_ROWS = []     # stanice ZZS pre mapu (sluzba.json „z“)
ROM = {1: "I.", 2: "II.", 3: "III.", 4: "IV.", 5: "V."}
KEY_PROG = [("urg", "Urgentný príjem", r"urgentnej medic"), ("por", "Pôrodnica", r"^Pôrodnícky"), ("tra", "Úrazová chirurgia", r"Traumatolog"),
            ("srd", "Srdce a cievy", r"kardiol|kardiochir|arytmol|cievnej chir|vaskulárnych"), ("neu", "Neurológia a mozgové príhody", r"Neurolog|cievnych mozgových"),
            ("onk", "Onkológia", r"onkolog"), ("det", "Deti", r"pediatr|neonatol|detsk")]
ZZS_TYP = {"AŠP": "ambulancia špecializovanej prepravy", "RLP": "rýchla lekárska pomoc", "RLP/MIJ": "rýchla lekárska pomoc / mobilná intenzívna jednotka",
           "RV": "rýchla lekárska pomoc v stretávacom režime", "RLZP": "rýchla lekárska a zdravotná pomoc", "RZP": "rýchla zdravotná pomoc",
           "RZP „S“": "rýchla zdravotná pomoc „S“", "VZZS": "letecká záchranná služba"}


def _dist(a, b):
    dy = (a[0] - b[0]) * 111.32
    dx = (a[1] - b[1]) * 111.32 * math.cos(math.radians(a[0]))
    return math.hypot(dx, dy)


def km_txt(d):
    return f"{round(d * 1000 / 10) * 10} m" if d < 1 else f"{d:.1f} km".replace(".", ",")


def tok_match(a, b, thr=0.75):
    ta, tb = norm_tokens(a), norm_tokens(b)
    return bool(ta and tb) and len(ta & tb) / min(len(ta), len(tb)) >= thr and len(ta & tb) >= min(2, len(ta), len(tb))


def kraj_from_psc(addr, pt, H):
    m = re.search(r"\b(\d{3})\s?(\d{2})\b", addr or "")
    if m:
        p = m.group(1)
        if p.startswith("04") or p.startswith("07") or p in ("052", "053", "055", "056"):
            return "KE"
    if H:
        return min(H, key=lambda h: _dist(pt, (h["lat"], h["lon"])))["kraj"]
    return ""


def prog_html(pr, esc):
    if not pr or not pr.get("prog"):
        return ""
    keys = []
    for k, lab, rx in KEY_PROG:
        hit = [p for p in pr["prog"] if re.search(rx, p[0], re.I)]
        if hit:
            mx = max(p[1] for p in hit)
            keys.append(f'<div class="nm-key {k}"><b>{esc(lab)}</b><span>program {ROM.get(mx, "")} úrovne</span></div>')
    chips = "".join(f'<li class="l{p[1]}"><span>{esc(p[0])}</span><em>{ROM.get(p[1], "")}</em></li>' for p in pr["prog"])
    lvl = f'<p class="nm-lvlbig"><span>Úroveň nemocnice</span><b>{ROM.get(pr.get("uroven"), "–")}</b></p>' if pr.get("uroven") else ""
    return f"""<section class="card nm-prog">
    <h2>Čo nemocnica smie robiť</h2>
    <div class="nm-proghead">{lvl}<p>Ministerstvo zdravotníctva v rozhodnutí o zaradení do siete určuje <strong>medicínske programy</strong> – druhy liečby, ktoré nemocnica poskytuje, a ich úroveň (I. = základná, vyššia = zložitejšie výkony).</p></div>
    {f'<div class="nm-keys">{"".join(keys)}</div>' if keys else ""}
    <details class="nm-progall"><summary>Všetky programy ({len(pr["prog"])})</summary><ul class="nm-progs">{chips}</ul></details>
    <p class="hint">Zdroj: rozhodnutie MZ SR o zaradení do siete nemocníc (programy schválené rozhodnutím; nemocnica musí poskytovať aj nižšie úrovne programu). Pri urgentnom príjme ide o program urgentnej medicíny.</p>
  </section>"""


def spok_html(sp, rok, src, esc):
    if not sp:
        return ""
    lab = {1: ("najlepšia", "s1"), 2: ("priemerná", "s2"), 3: ("najhoršia", "s3")}[sp[2]]
    dots = "".join(f'<i class="{"on " if i == sp[2] else ""}s{i}"></i>' for i in (1, 2, 3))
    return f"""<section class="card nm-spok">
    <h2>Spokojnosť pacientov</h2>
    <div class="nm-spokrow"><div class="nm-spokdots" aria-hidden="true">{dots}</div><p>V prieskume VšZP za rok {rok} vyšla spokojnosť hospitalizovaných pacientov <strong class="{lab[1]}">{lab[0]}</strong> v skupine „{esc(sp[1])}“.</p></div>
    <p class="hint">Zdroj: <a href="{esc(src)}" rel="nofollow">VšZP – prieskum spokojnosti pacientov {rok}</a> (dotazník medzi poistencami VšZP, hodnotí prevádzkovateľa nemocnice ako celok). Nejde o hodnotenie doplatkyliekov.sk.</p>
  </section>"""


def okolie_html(ok, zzs3, esc):
    parts = []
    if ok and ok.get("mhd"):
        parts.append('<h3>Zastávky do 450 m</h3><ul class="nm-stops">' + "".join(
            f'<li><span class="k">{esc(k)}</span><b>{esc(n)}</b><em>{d} m</em></li>' for n, k, d in ok["mhd"]) + "</ul>")
    if ok and ok.get("park"):
        paid = sum(1 for p in ok["park"] if p[1] == "yes")
        free = sum(1 for p in ok["park"] if p[1] == "no")
        parts.append(f'<h3>Parkoviská do 400 m</h3><p>{len(ok["park"])} {"parkovisko" if len(ok["park"]) == 1 else "parkoviská" if len(ok["park"]) < 5 else "parkovísk"}, najbližšie {ok["park"][0][0]} m'
                     + (f" · spoplatnené: {paid}" if paid else "") + (f" · bezplatné: {free}" if free else "") + ".</p>")
    if zzs3:
        parts.append('<h3>Najbližšie stanice záchrannej služby</h3><ul class="nm-stops">' + "".join(
            f'<li><span class="k z">{esc(z["typ"])}</span><b>{esc(z["nazov"][len(z["typ"]) + 1:] if z["nazov"].startswith(z["typ"] + " ") else z["nazov"])}</b><em>{km_txt(d)}</em></li>' for d, z in zzs3) + "</ul>")
    if not parts:
        return ""
    return f"""<section class="card nm-okol">
    <h2>Ako sa sem dostať</h2>
    {"".join(parts)}
    <p class="hint">Zastávky a parkoviská podľa OpenStreetMap (vzdušná vzdialenosť). Stanice záchrannej služby podľa vyhlášky MZ SR č. 116/2025 Z. z. – poloha obce alebo jej časti, nie presná adresa. Záchranku volajte na <strong>155</strong> alebo 112.</p>
  </section>"""


OSM_D = {"Mo": "Po", "Tu": "Ut", "We": "St", "Th": "Št", "Fr": "Pi", "Sa": "So", "Su": "Ne", "PH": "sviatky"}


def oh_txt(oh):
    if not oh:
        return ""
    if "24/7" in oh:
        return "nonstop"
    t = oh.replace("off", "zatvorené")
    for k, v in OSM_D.items():
        t = re.sub(rf"\b{k}\b", v, t)
    t = re.sub(r"\b0(\d):", r"\1:", t).replace("-", "–").replace(";", " ·")
    return t


def near_html(h, AMB, ODB, LEK, LPM, APS, esc):
    pt = (h["lat"], h["lon"])
    parts = []
    # 1. ambulancie v areáli (do 200 m)
    amb = [a for a in AMB if abs(a[0] - pt[0]) < 0.003 and abs(a[1] - pt[1]) < 0.004 and _dist(pt, a[:2]) <= 0.2]
    if amb:
        from collections import Counter
        cnt = Counter()
        for a in amb:
            o = ODB[a[4]] if isinstance(a[4], int) and a[4] < len(ODB) else ""
            cnt[(o.split(",")[0] or re.split(r",", a[2])[0]).strip()] += 1
        mc = cnt.most_common(60)
        chip = lambda kv: f'<li>{esc(kv[0])}{f" <b>{kv[1]}</b>" if kv[1] > 1 else ""}</li>'
        chips = "".join(chip(kv) for kv in mc[:12])
        if len(mc) > 12:
            chips += f'</ul><details class="nm-more"><summary>ďalších {len(mc) - 12} odborov</summary><ul class="nm-amb">' + "".join(chip(kv) for kv in mc[12:]) + "</ul></details><ul hidden>"
        parts.append(f"""<div class="nm-nb"><h3>Ambulancie v areáli <small>{len(amb)}</small></h3>
      <ul class="nm-amb">{chips}</ul>
      <p class="hint">Ambulancie do 200 m podľa registra e-VÚC. Ordinačné hodiny a neprítomnosť lekára nájdete na <a href="/lekarne/?typ=lekari">mape ambulancií</a>.</p></div>""")
    # 2. lekárne
    lk = sorted(((_dist(pt, r[:2]), r) for r in LEK if abs(r[0] - pt[0]) < 0.02 and abs(r[1] - pt[1]) < 0.03), key=lambda t: t[0])[:3]
    lk = [x for x in lk if x[0] <= 1.5]
    lp = sorted(((_dist(pt, v[:2]), v) for v in LPM), key=lambda t: t[0])[:1]
    if lk or lp:
        li = "".join(f'<li><span class="k l">lekáreň</span><b>{esc(r[2])}{f"<small>{esc(oh_txt(r[5]))}</small>" if r[5] else ""}</b><em>{km_txt(d)}</em></li>' for d, r in lk)
        if lp and lp[0][0] <= 15:
            d, v = lp[0]
            li += f'<li><span class="k p">pohotovostná</span><b>{esc(v[2].title() if v[2].isupper() else v[2])}<small>má pohotovostnú službu podľa rozpisu kraja – <a href="/lekarne/?sluzba=1">kto slúži dnes</a></small></b><em>{km_txt(d)}</em></li>'
        parts.append(f'<div class="nm-nb"><h3>Lekárne</h3><ul class="nm-stops">{li}</ul></div>')
    # 3. ambulantná pohotovosť
    groups = [("dospelí", r"dospel"), ("deti", r"deti|dorast"), ("zubná", r"zubn")]
    li = ""
    for lab, rx in groups:
        c = sorted(((_dist(pt, a[:2]), a) for a in APS if re.search(rx, a[5], re.I) and "do 31." not in a[5]), key=lambda t: t[0])[:1]
        if c and c[0][0] <= 40:
            d, a = c[0]
            li += f'<li><span class="k a">{lab}</span><b>{esc(a[3].split(",")[0] if a[3] else a[2])}<small>{esc(a[3].split(",", 1)[-1].strip() if "," in a[3] else "")} · {esc(a[4].replace(" - ", "–"))}</small></b><em>{km_txt(d)}</em></li>'
    if li:
        parts.append(f'<div class="nm-nb"><h3>Najbližšia ambulantná pohotovosť</h3><ul class="nm-stops">{li}</ul>'
                     '<p class="hint">Na pohotovosť choďte pri náhlych ťažkostiach, ktoré nepočkajú do rána; pri ohrození života volajte 155. Ordinačný čas podľa registra e-VÚC, pred cestou ho overte.</p></div>')
    if not parts:
        return ""
    return f'<section class="card nm-near"><h2>V okolí nemocnice</h2>{"".join(parts)}</section>'


WC = {"yes": ("bezbariérový prístup", "ok"), "limited": ("čiastočne bezbariérový prístup", "mid"), "no": ("bez bezbariérového prístupu", "lo")}


def contact_html(ev, osm, urg, esc):
    ev, osm = ev or {}, osm or {}
    tel = re.split(r"\s*Cenník", ev.get("tel") or osm.get("tel", ""))[0]
    web = ev.get("web") or osm.get("web", "")
    mail = ev.get("mail") or osm.get("mail", "")
    rows = []
    if tel:
        tels = [t.strip() for t in re.split(r"[,;]", tel) if t.strip()][:3]
        rows.append("<dt>Telefón</dt><dd>" + ", ".join(f'<a href="tel:{re.sub(r"[^0-9+]", "", t)}">{esc(t)}</a>' for t in tels) + "</dd>")
    if web:
        u = web if web.startswith("http") else "https://" + web
        rows.append(f'<dt>Web</dt><dd><a href="{esc(u)}" rel="nofollow noopener" target="_blank">{esc(re.sub(r"^https?://(www\.)?", "", web).rstrip("/"))}</a></dd>')
    if mail:
        m0 = re.split(r"[,; ]", mail)[0]
        rows.append(f'<dt>E-mail</dt><dd><a href="mailto:{esc(m0)}">{esc(m0)}</a></dd>')
    ico_s = f" (IČO {esc(ev['ico'])})" if ev.get("ico") else ""
    if ev.get("op"):
        rows.append(f'<dt>Prevádzkovateľ</dt><dd>{esc(ev["op"])}{ico_s}</dd>')
    if ev.get("poist"):
        rows.append(f'<dt>Zmluvné poisťovne</dt><dd>{esc(", ".join(ev["poist"]))}</dd>')
    if ev.get("oz"):
        rows.append(f'<dt>Odborný zástupca</dt><dd>{esc(ev["oz"])}</dd>')
    if ev.get("cennik"):
        rows.append(f'<dt>Cenník</dt><dd><a href="{esc(ev["cennik"])}" rel="nofollow" target="_blank">cenník výkonov a služieb (PDF)</a><small>poplatky za to, čo neplatí poisťovňa – zverejnený samosprávnym krajom</small></dd>')
    if osm.get("wc") in WC:
        lab, cls = WC[osm["wc"]]
        rows.append(f'<dt>Prístup</dt><dd class="nm-{cls}">{lab}</dd>')
    if urg:
        rows.append(f'<dt>Vchod na urgent</dt><dd><a href="https://www.google.com/maps/dir/?api=1&amp;destination={urg[0]},{urg[1]}" target="_blank" rel="noopener">navigovať priamo k vchodu</a></dd>')
    if not rows:
        return ""
    src = []
    if ev:
        src.append("register zdravotníckych zariadení samosprávneho kraja (e-VÚC)")
    if osm or urg:
        src.append("OpenStreetMap")
    return f"""<section class="card nm-kontakt"><h2>Kontakt</h2><dl class="nm-dl">{"".join(rows)}</dl>
    <p class="hint">Zdroj: {" a ".join(src)}. Kontakt na konkrétne oddelenie nájdete na webe nemocnice.</p></section>"""


def zmeny_html(zm, esc):
    if not zm:
        return ""
    li = []
    for z in zm[-5:][::-1]:
        d = skd(z["d"])
        if z["typ"] == "úroveň":
            li.append(f"<li><b>{d}</b> zmena úrovne nemocnice z {ROM.get(z['z'], z['z'])} na {ROM.get(z['na'], z['na'])}</li>")
        elif z["typ"] == "programy":
            plus = ", ".join(x.split("|")[0] + " " + ROM.get(int(x.split("|")[1]), "") for x in z.get("plus", []))
            minus = ", ".join(x.split("|")[0] + " " + ROM.get(int(x.split("|")[1]), "") for x in z.get("minus", []))
            li.append(f"<li><b>{d}</b> zmena programov{(': pribudlo ' + esc(plus)) if plus else ''}{('; ubudlo ' + esc(minus)) if minus else ''}</li>")
        else:
            li.append(f"<li><b>{d}</b> {esc(z['typ'])}</li>")
    return f'<section class="card nm-zmeny"><h2>Zmeny v sieti nemocníc</h2><ul>{"".join(li)}</ul><p class="hint">Zistené pri mesačnej kontrole rozhodnutí MZ SR. Dátum je deň zistenia, nie účinnosti – tú uvádza rozhodnutie.</p></section>'


def odd_n(n):
    return f"{n} oddelenie" if n == 1 else (f"{n} oddelenia" if 2 <= n <= 4 else f"{n} oddelení")


def odd_grouped(odd):
    out, rest = [], list(odd)
    for name, cls, rx in ODD_GROUPS:
        sel = [o for o in rest if re.search(rx, o, re.I)]
        rest = [o for o in rest if o not in sel]
        if sel:
            out.append((name, cls, sel))
    if rest:
        out.append(("Ďalšie", "oth", rest))
    return out


def town_in(h):
    t = h["city"].split("-")[0].lower()
    return t in h["title"].lower()


def build_nemocnice_pages(c):
    esc, page, write, crumbs, breadcrumb_ld, urls, DATA, slugify = (c["esc"], c["page"], c["write"], c["crumbs"], c["breadcrumb_ld"],
                                                                    c["urls"], c["DATA"], c["slugify"])
    BASE = c.get("BASE", "https://doplatkyliekov.sk")
    src_l, src_n = DATA / "lekari.json", DATA / "nemocnice.json"
    if not src_l.exists() or not src_n.exists():
        return {}, None
    L = json.loads(src_l.read_text(encoding="utf-8"))
    N = json.loads(src_n.read_text(encoding="utf-8"))
    siet, cak, vos = N.get("siet") or {}, N.get("cakanie") or {}, N.get("vos") or {}
    src_e = DATA / "nemocnice_extra.json"
    E = json.loads(src_e.read_text(encoding="utf-8")) if src_e.exists() else {}
    PROG, GEO, OKOL = E.get("programy") or {}, E.get("geo") or {}, E.get("okolie") or {}
    ZZS = [z for z in (E.get("zzs") or []) + (E.get("vzzs") or []) if z.get("g")]
    SPOK = E.get("spokojnost") or {}
    EVD, ZMENY = E.get("evuc") or {}, E.get("zmeny") or []
    AMB, ODB, APS = L.get("lekari", []), L.get("odbory", []), L.get("pohotovosti", [])
    LPM = list((L.get("lp_miesta") or {}).values())
    try:
        LEK = json.loads((DATA.parent / "site" / "lekarne.json").read_text(encoding="utf-8"))["lekarne"]
    except (OSError, ValueError, KeyError):
        LEK = []
    ZZS_ROWS[:] = [[z["g"][0], z["g"][1], z["nazov"], z.get("q", z.get("obec", "")).replace(", Slovensko", ""), z["typ"], z.get("cas", "")] for z in ZZS]
    vld = (vos.get("vld") or {}).get("okresy") or {}
    okresy = set(vld)
    okres_slug = {o: slugify(o) for o in okresy}
    datum_reg = skd(L.get("datum", ""))
    global PTS
    try:
        PTS = [(r[0], r[1]) for r in json.loads((DATA.parent / "site" / "lekarne.json").read_text(encoding="utf-8"))["lekarne"]]
    except (OSError, ValueError, KeyError):
        PTS = [(r[0], r[1]) for r in L.get("lekari", [])[::5]]

    # --- pracoviská nemocníc z e-VÚC + priradenie k rozhodnutiam MZ SR ---
    mz = siet.get("nemocnice") or []
    mz_tok = [(m, norm_tokens(m["n"])) for m in mz]
    lcd = cak.get("lcd") or []
    place = set()
    for o in okresy | set(OBEC_OKRES):
        place |= norm_tokens(o)
    for r in L.get("nemocnice", []):
        place |= norm_tokens(city_of(r[3]))
    raw = [r for r in L.get("nemocnice", []) if r[4] in ("všeobecná nemocnica", "špecializovaná nemocnica")]
    H, used_mz, seen = [], set(), set()
    for r in raw:
        lat, lon, name, addr, druh, odd, kraj_e, pid = r[:8]
        op = re.sub(r"\bNsP\b", "Nemocnica s poliklinikou", operator(name))
        city = city_of(addr)
        t = norm_tokens(op) | norm_tokens(city)
        best, sc = None, 0
        for m, mt in mz_tok:
            if not mt:
                continue
            ot_, a_, b_ = norm_tokens(op), norm_tokens(op) - place, mt - place
            # zhoda len v názve mesta nestačí (napr. „Nemocnica BORY“ ≠ „Univerzitná nemocnica Bratislava“)
            if not b_:
                if not (full_tokens(m["n"]) <= full_tokens(op + " " + city)):
                    continue
            elif not (a_ & b_):
                continue
            s = len(mt & t) / len(mt)
            if s > sc:
                best, sc = m, s
        if sc < 0.6:
            best = None
        if best:
            used_mz.add(best["n"])
        ot = norm_tokens(op)
        lc = [x for x in lcd if (lambda xt: xt and len(xt & ot) / len(xt) >= 0.8)(norm_tokens(x[1]))]
        parts = [p.strip() for p in addr.split(",")]
        site = parts[0] if len(parts) >= 3 else ""
        street = parts[-2] if len(parts) >= 2 else ""
        base = re.sub(r",?\s*\b(a\.\s?s\.|s\.\s?r\.\s?o\.|n\.\s?o\.|štátny podnik)(?=$|[\s,])", "", op, flags=re.I).strip(" ,")
        base = re.sub(r"\s{2,}", " ", base)
        H.append({"lat": lat, "lon": lon, "op": op, "name": base, "site": site, "street": re.sub(r"\s*[0-9/]+[A-Za-z]?$", "", street),
                  "addr": addr, "city": city, "druh": druh,
                  "odd": [o.strip() for o in (odd or "").split(",") if o.strip()], "kraj": EVUC_KRAJ.get(kraj_e, ""),
                  "evuc": kraj_e, "pid": pid, "mz": best, "lcd": lc, "okres": okres_of(city, okresy)})
    # názov a adresa stránky: prevádzkovateľ (+ pracovisko, ak ich má viac)
    per_op = {}
    for h in H:
        per_op.setdefault(h["op"], []).append(h)
    for h in H:
        town = h["city"].split("-")[0]
        multi = len(per_op[h["op"]]) > 1
        place = h["site"] or (h["city"] if h["city"] != town else h["street"]) or h["city"]
        h["title"] = f"{h['name']} – {place}" if multi else h["name"]
        cands = [h["name"] if town.lower() in h["name"].lower() else f"{h['name']} {town}"]
        if multi:
            cands = [f"{cands[0]} {place}", f"{cands[0]} {place} {h['street']}"]
        slug = next((sl for sl in (slugify(x, 90) for x in cands) if sl not in seen), f"{slugify(cands[0], 80)}-{h['pid']}")
        seen.add(slug)
        h["slug"], h["path"] = slug, f"/nemocnica/{slug}/"
    mz_rest = [m for m in mz if m["n"] not in used_mz]
    # nemocnice zo siete MZ SR bez pracoviska z e-VÚC (najmä Košický kraj): poloha z build_nemocnice_extra.py
    n_evuc = len(H)
    for m in mz_rest:
        gg = GEO.get(m["n"])
        if not gg:
            continue
        lat, lon = gg["g"]
        near = [x for x in H[:n_evuc] if _dist((lat, lon), (x["lat"], x["lon"])) < 0.5]
        if near:  # to isté miesto ako pracovisko z e-VÚC (iný názov prevádzkovateľa) → priradíme rozhodnutie k nemu
            for x in near:
                if not x["mz"]:
                    x["mz"] = m
            used_mz.add(m["n"])
            continue
        sid = gg.get("sidlo") or (PROG.get(m["n"]) or {}).get("sidlo", "")
        parts_ = [re.sub(r"^\d{3}\s?\d{2}\s*", "", x.strip()).strip() for x in sid.split(",")]
        parts_ = [x for x in parts_ if x and not re.match(r"^\d", x)]
        city = parts_[-1] if len(parts_) >= 2 else ""
        if not city:
            city = next((o for o in sorted(okresy | set(OBEC_OKRES), key=len, reverse=True) if o.lower() in m["n"].lower()), "")
        base = re.sub(r",?\s*\b(a\.\s?s\.|s\.\s?r\.\s?o\.|n\.\s?o\.|štátny podnik)(?=$|[\s,])", "", m["n"], flags=re.I).strip(" ,")
        kraj = kraj_from_psc(sid, (lat, lon), H[:n_evuc])
        if kraj != "KE" and H[:n_evuc] and min(_dist((lat, lon), (x["lat"], x["lon"])) for x in H[:n_evuc]) > 20 and lon > 20.3:
            kraj = "KE"
        title = base if (not city or city.split("-")[0].lower() in base.lower()) else f"{base} – {city}"
        slug = slugify(title, 90)
        while slug in seen:
            slug += "-2"
        seen.add(slug)
        ot = norm_tokens(m["n"])
        H.append({"lat": lat, "lon": lon, "op": m["n"], "name": base, "site": "", "street": "", "addr": sid, "city": city,
                  "druh": "nemocnica", "odd": [], "kraj": kraj, "evuc": "", "pid": None, "mz": m, "okres": okres_of(city, okresy),
                  "lcd": [x for x in lcd if (lambda xt: xt and len(xt & ot) / len(xt) >= 0.8)(norm_tokens(x[1]))],
                  "title": title, "slug": slug, "path": f"/nemocnica/{slug}/", "extra": True})
        used_mz.add(m["n"])
    mz_rest = [m for m in mz if m["n"] not in used_mz]
    EXTRA_ROWS[:] = [[h["lat"], h["lon"], h["title"], h["addr"], "nemocnica v sieti MZ SR", "", "", None, h["path"]] for h in H[n_evuc:]]

    def spok_of(h):
        names = [h["mz"]["n"]] if h["mz"] else []
        names.append(h["op"])
        for row in SPOK.get("n") or []:
            if any(tok_match(row[0], nm) for nm in names):
                return row
        return None

    def evuc_url(h):
        return f"https://www.e-vuc.sk/index.html?page_id={h['pid']}"

    zdroj_mz = siet.get("zdroj") or MZ_SIET
    cak_k = cak.get("k", "")
    cak_src = cak.get("zdroj") if str(cak.get("zdroj", "")).startswith("http") else UDZS_CAK
    vos_k = (vos.get("vld") or {}).get("k", "")
    vos_src = next((v.get("zdroj") for v in vos.values() if str(v.get("zdroj", "")).startswith("http")),
                   "https://www.udzs-sk.sk/urad/udaje-o-vyhodnoteni-sieti-poskytovatelov-ambulantnej-starostlivosti-podla-zakona-c-578-2004-z-z/")

    links_box = f"""<section class="card">
    <h2>Kde si overiť termín a hodnotenie</h2>
    <ul class="plain nm-list">
      <li><a href="{NCZI}" rel="nofollow">Národný portál čakacích listín</a> <small>vaše poradie a čakanie na konkrétny výkon (NCZI)</small></li>
      <li><a href="{INEKO}" rel="nofollow">Kde sa liečiť (INEKO)</a> <small>nezávislé hodnotenie nemocníc; poradie nepreberáme</small></li>
      <li><a href="/cakacie-lehoty/">Čakanie na operáciu</a> <small>lehoty a práva pacienta</small></li>
      <li><a href="/kvalita-nemocnic/">Kvalita nemocníc</a> <small>úmrtnosť, reoperácie a nákazy podľa VšZP</small></li>
      <li><a href="/dostupnost-lekarov/">Dostupnosť lekárov v okresoch</a> <small>chýbajúce ambulancie podľa ÚDZS</small></li>
    </ul>
  </section>"""

    n = 0
    # --- indikátory kvality VšZP: priradenie pracovísk (IČO z e-VÚC, inak názov) ---
    KV = kvp.load(DATA)
    for h in H:
        ev_ = EVD.get(str(h.get("pid"))) if h.get("pid") else None
        h["kval"] = kvp.match(KV, (ev_ or {}).get("ico"), ([h["mz"]["n"]] if h["mz"] else []) + [h["op"]], h["city"],
                              h.get("site") or h.get("street"), tok_match)
    # --- stránky jednotlivých nemocníc ---
    titles = set()  # dve pracoviská s rovnakým názvom odlíši ulica
    for h in H:
        crumb_items = [("Domov", "/"), ("Nemocnice", "/nemocnice/"), (h["title"], None)]
        nav = f"https://www.google.com/maps/dir/?api=1&destination={h['lat']},{h['lon']}"
        odd = "".join(f"<li>{esc(o)}</li>" for o in h["odd"]) or "<li>Register oddelenia neuvádza.</li>"
        m = h["mz"]
        if m:
            lab, expl = KAT.get(m["kat"], (m["kat"], ""))
            siet_html = f"""<p><span class="tag zero">{esc(lab)}</span></p>
    <p>{esc(expl)} Nemocnica je zaradená do siete nemocníc rozhodnutím Ministerstva zdravotníctva SR.</p>
    <p><a class="btn-ghost nm-btn" href="{esc(m['pdf'])}" rel="nofollow">Rozhodnutie MZ SR (PDF)</a></p>
    <p class="hint">Zdroj: <a href="{esc(zdroj_mz)}" rel="nofollow">MZ SR – rozhodnutia o zaradení do siete nemocníc</a>, stav k {esc(skd(siet.get('kontrola') or N.get('datum', '')))}. Priradenie podľa názvu prevádzkovateľa.</p>"""
        else:
            siet_html = f"""<p>V zozname rozhodnutí MZ SR sme túto nemocnicu podľa názvu prevádzkovateľa nenašli. Nemusí to znamenať, že v sieti nie je – rozhodnutia sú vydané na prevádzkovateľa, ktorý môže mať iný názov.</p>
    <p class="hint">Zoznam: <a href="{esc(zdroj_mz)}" rel="nofollow">MZ SR – rozhodnutia o zaradení do siete nemocníc</a>.</p>"""
        if h["lcd"]:
            why = {"personál": "nedostatok personálu", "vybavenie": "materiálno-technické vybavenie"}
            li = "".join(f"<li>Dôvod <strong>{why.get(k, k)}</strong>: {num(v)} % zo všetkých {thous(cak.get('nad_lehotu', ''))} návrhov s prekročenou lehotou na Slovensku.</li>"
                         for k, _, v in h["lcd"])
            lcd_html = f"""<p>Úrad pre dohľad nad zdravotnou starostlivosťou uviedol túto nemocnicu medzi tými, kde sa k {esc(cak_k)} najčastejšie prekračovala lehota na plánovanú operáciu:</p>
    <ul>{li}</ul>"""
        else:
            lcd_html = f"<p>V poslednej analýze ÚDZS (k {esc(cak_k)}) nie je táto nemocnica medzi tými s najvyšším podielom prekročenej lehoty.</p>" if cak_k else ""
        cak_html = f"""<section class="card">
    <h2>Čakanie na plánovanú operáciu</h2>
    {lcd_html}
    <p>Čakanie v konkrétnej nemocnici a vaše poradie zistíte na <a href="{NCZI}" rel="nofollow">Národnom portáli čakacích listín</a> (s elektronickým občianskym preukazom) alebo vo svojej poisťovni. <strong>Termín si vždy overte priamo v nemocnici.</strong></p>
    {f'<p class="hint">Zdroj: <a href="{esc(cak_src)}" rel="nofollow">ÚDZS – analýza čakajúcich na plánovanú starostlivosť k {esc(cak_k)}</a>.</p>' if cak_k else ''}
  </section>"""
        ok_html = ""
        if h["okres"]:
            v = vld.get(h["okres"]) or {}
            ok_html = f"""<section class="card">
    <h2>Lekári v okrese {esc(h['okres'])}</h2>
    <p>Miera naplnenia siete všeobecných lekárov pre dospelých: <strong class="mono">{pct(v.get('miera'))}</strong>{f", chýba približne {num(v.get('chyba'))} ambulancií" if v.get('chyba') else ''} (ÚDZS k {esc(vos_k)}).</p>
    <p><a href="/dostupnost-lekarov/{okres_slug[h['okres']]}/">Dostupnosť lekárov v okrese {esc(h['okres'])}</a> · <a href="/kto-je-moj-lekar/">Kto je môj obvodný lekár</a></p>
  </section>"""
        others = [x for x in H if x["op"] == h["op"] and x is not h]
        oth = ""
        if others:
            oth = '<p class="chips">' + "".join(f'<a class="chip" href="{x["path"]}">{esc(x["site"] or x["city"])}</a>' for x in others[:12]) + "</p>"
        kraj_n = KRAJ_NAZOV.get(h["kraj"], "")
        eyebrow = " · ".join(x for x in (h["druh"].capitalize(), kraj_n) if x)
        v_ok = (vld.get(h["okres"]) or {}) if h["okres"] else {}
        lab_short = {"I": "I. úroveň", "II-V": "II. – V. úroveň", "P": "Partnerská", "S": "Špecializovaná"}.get((m or {}).get("kat"), "neuvedené")
        pr = PROG.get(m["n"]) if m else None
        if pr and pr.get("uroven"):
            lab_short = f"{ROM[pr['uroven']]} úroveň" + (" · partnerská" if m["kat"] == "P" else "")
        okol = OKOL.get(f"{h['lat']:.4f},{h['lon']:.4f}")
        zzs3 = sorted(((_dist((h["lat"], h["lon"]), z["g"]), z) for z in ZZS if z["typ"] != "VZZS"), key=lambda t: t[0])[:3]
        sp = spok_of(h)
        ev = EVD.get(str(h.get("pid"))) if h.get("pid") else None
        zm_h = [z for z in ZMENY if m and z["n"] == m["n"]]
        facts = (f'<div class="nm-facts"><div><span>Sieť nemocníc MZ SR</span><b>{esc(lab_short)}</b></div>'
                 + (f'<div><span>Medicínskych programov</span><b>{len(pr["prog"])}</b></div>' if pr and pr.get("prog") and not h["odd"] else f'<div><span>Oddelení v registri</span><b>{len(h["odd"]) or "–"}</b></div>')
                 + f'<div><span>Okres</span><b>{esc(h["okres"] or h["city"])}</b></div>'
                 f'<div><span>Všeobecní lekári v okrese</span><b class="nm-{lvl(v_ok.get("miera"))}">{pct(v_ok.get("miera")) if v_ok else "–"}</b>'
                 f'<small>miera naplnenia siete</small></div></div>')
        groups = odd_grouped(h["odd"])
        odd_html = "".join(f'<div class="nm-og {cls}"><h3>{esc(name)} <small>{len(items)}</small></h3><ul>{"".join(f"<li>{esc(o)}</li>" for o in items)}</ul></div>'
                           for name, cls, items in groups) or "<p>Register oddelenia neuvádza.</p>"
        if h.get("extra"):
            odd_card = f"""<section class="card"><h2>Oddelenia</h2><p>{"K tejto nemocnici nemáme pracovisko z registra samosprávneho kraja (e-VÚC), preto zoznam oddelení nemáme."} Rozsah starostlivosti určujú programy vyššie.</p>
    <p class="hint">Adresa je sídlo prevádzkovateľa z rozhodnutia MZ SR; poloha na mape podľa OpenStreetMap.</p></section>"""
        else:
            odd_card = f"""<section class="card">
    <h2>Oddelenia</h2>
    <div class="nm-ogs">{odd_html}</div>
    <p class="hint">Podľa registra zdravotníckych zariadení samosprávneho kraja (e-VÚC), stav k {esc(datum_reg)}. Rozdelenie do skupín je len pre prehľadnosť.</p>
  </section>"""
        reg_btn = f' <a class="btn-ghost nm-btn" href="{esc(evuc_url(h))}" rel="nofollow">Detail v registri</a>' if h.get("pid") else ""
        body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">{esc(eyebrow)}</p>
    <h1 class="page-h1">{esc(h['title'])}</h1>
    <p class="page-sub">{esc(h['addr'] or h['city'])}</p>
    <p class="nm-acts"><a class="cta nm-btn" href="{nav}" target="_blank" rel="noopener">Navigovať</a> <a class="btn-ghost nm-btn" href="/lekarne/?typ=nemocnice&amp;n={h['slug']}">Na mape</a>{reg_btn}</p>
    <!--art-->{aerial(h['lat'], h['lon'])}<!--/art-->
  </section>
  {facts}
  {zmeny_html(zm_h, esc)}
  {contact_html(ev, (okol or {}).get("osm"), (okol or {}).get("urg"), esc)}
  {f'<section class="card"><h2>Ďalšie pracoviská prevádzkovateľa</h2>{oth}</section>' if oth else ''}
  {prog_html(pr, esc)}
  {odd_card}
  {okolie_html(okol, zzs3, esc)}
  {near_html(h, AMB, ODB, LEK, LPM, APS, esc)}
  <section class="card">
    <h2>Sieť nemocníc</h2>
    {siet_html}
  </section>
  {spok_html(sp, SPOK.get("rok"), SPOK.get("zdroj", ""), esc)}
  {kvp.hospital_html(h["kval"], KV, esc, h["city"])}{kvp.CSS if h["kval"] else ""}
  {cak_html}
  {ok_html}
  {links_box}"""
        ld = [breadcrumb_ld(crumb_items), {
            "@context": "https://schema.org", "@type": "Hospital", "name": h["title"], "url": BASE + h["path"],
            "address": {"@type": "PostalAddress", "streetAddress": h["addr"].rsplit(",", 1)[0], "addressLocality": h["city"], "addressCountry": "SK"},
            "geo": {"@type": "GeoCoordinates", "latitude": h["lat"], "longitude": h["lon"]},
        }]
        _tel = (ev or {}).get("tel") or ((okol or {}).get("osm") or {}).get("tel")
        _web = (ev or {}).get("web") or ((okol or {}).get("osm") or {}).get("web")
        if _tel:
            ld[1]["telephone"] = re.split(r"[,;]", _tel)[0].strip()
        if _web:
            ld[1]["sameAs"] = _web if _web.startswith("http") else "https://" + _web
        title = f"{h['title']}{'' if town_in(h) else ' – ' + h['city']}"
        if title in titles and h.get("street") and h["street"] not in title:
            title += f", {h['street']}"
        if title in titles:
            title += f" ({h['addr']})"
        titles.add(title)
        desc = (f"{title}: adresa a navigácia, oddelenia"
                f"{', ' + KAT[m['kat']][0][:1].lower() + KAT[m['kat']][0][1:] + ' v sieti nemocníc' if m and m['kat'] in KAT else ''}, čakanie na operáciu a dostupnosť lekárov v okrese.")
        write(h["path"], page(f"{title}: oddelenia, adresa", desc, h["path"], body, ld))
        urls.append((h["path"], "0.4"))
        n += 1

    n += kvp.build_overview(c, KV, H)

    # --- /nemocnice/ ---
    by_kraj = {}
    for h in H:
        by_kraj.setdefault(h["kraj"], []).append(h)
    sections = []
    for k, _, kn in KRAJE:
        hs = sorted(by_kraj.get(k, []), key=lambda h: (h["city"], h["name"]))
        if not hs:
            if k == "KE":
                sections.append(f"""<section class="card" id="kraj-{k.lower()}"><h2>{kn}</h2>
    <p>Nemocnice Košického kraja z registra e-VÚC dopĺňame. Nemocnice z Košického kraja zaradené do siete sú v zozname rozhodnutí MZ SR nižšie.</p></section>""")
            continue
        def li(h):
            kat = (h["mz"] or {}).get("kat")
            cls = {"I": "k1", "II-V": "k2", "P": "kp", "S": "ks"}.get(kat, "k0")
            pr0 = PROG.get(h["mz"]["n"]) if h["mz"] else None
            lab0 = (f"{ROM[pr0['uroven']]} úroveň" + (" · partnerská" if kat == "P" else "")) if pr0 and pr0.get("uroven") else (KAT[kat][0] if kat in KAT else "")
            tag = f'<em class="nm-lv {cls}">{esc(lab0)}</em>' if lab0 else ""
            jis = any(re.search(r"JIS|OAIM|ARO|anestéz", o, re.I) for o in h["odd"])
            pr_ = PROG.get(h["mz"]["n"]) if h["mz"] else None
            pn = [p[0] for p in (pr_ or {}).get("prog", [])]
            urg = next((p for p in (pr_ or {}).get("prog", []) if re.search(r"urgentnej medic", p[0], re.I)), None)
            por = any(re.match(r"Pôrodnícky", x) for x in pn)
            odd_tag = f"<em>{odd_n(len(h['odd']))}</em>" if h["odd"] else ""
            extra_tags = (f'<em class="nm-urg">urgentný príjem {ROM.get(urg[1], "")}</em>' if urg else "") + ('<em class="nm-por">pôrodnica</em>' if por else "")
            q = esc(" ".join([h["title"], h["city"], " ".join(h["odd"]), " ".join(pn), "urgent urgentny prijem" if urg else "", "porodnica" if por else ""]).lower())
            return (f'<li data-q="{q}"><a class="nm-card" href="{h["path"]}"><span class="nm-ci">{IC_HOSP}</span>'
                    f'<span class="nm-ct"><b>{esc(h["title"])}</b><small>{esc(h["city"])}</small>'
                    f'<span class="nm-tags">{tag}{extra_tags}{odd_tag}{"<em>intenzívna starostlivosť</em>" if jis else ""}</span></span></a></li>')
        rows = "".join(li(h) for h in hs)
        sections.append(f'<details class="zero-group nm-kraj" id="kraj-{k.lower()}"><summary><span>{kn}</span><small>{len(hs)}</small></summary><ul class="nm-cards">{rows}</ul></details>')
    rest = ""
    if mz_rest:
        rr = "".join(f'<li>{esc(m["n"])} <small>{esc(KAT.get(m["kat"], (m["kat"],))[0])}</small> · <a href="{esc(m["pdf"])}" rel="nofollow">rozhodnutie (PDF)</a></li>'
                     for m in sorted(mz_rest, key=lambda m: m["n"]))
        rest = f"""<section class="card" id="siet-mz"><h2>Ďalšie nemocnice v sieti MZ SR</h2>
    <p>Nemocnice zo zoznamu rozhodnutí MZ SR, ku ktorým nemáme pracovisko z registra (najmä Košický kraj alebo iný názov prevádzkovateľa).</p>
    <ul class="plain nm-list">{rr}</ul></section>"""
    cnt = {k: sum(1 for m in mz if m["kat"] == k) for k in KAT}
    zm_box = ""
    if ZMENY:
        pth = {h["mz"]["n"]: h["path"] for h in H if h["mz"]}
        def zli(z):
            nm = f'<a href="{pth[z["n"]]}">{esc(z["n"])}</a>' if z["n"] in pth else esc(z["n"])
            return f'<li><b>{skd(z["d"])}</b> {nm}: {esc({"úroveň": "zmena úrovne", "programy": "zmena programov"}.get(z["typ"], z["typ"]))}</li>'
        li = "".join(zli(z) for z in ZMENY[-12:][::-1])
        zm_box = f'<section class="card nm-zmeny"><h2>Posledné zmeny v sieti nemocníc</h2><ul>{li}</ul><p class="hint">Zistené pri mesačnej kontrole rozhodnutí MZ SR (deň zistenia).</p></section>'
    zzs_box = ""
    if ZZS:
        from collections import Counter
        zc = Counter(z["typ"] for z in ZZS)
        chips = "".join(f'<li><b>{zc[t]}</b><span>{esc(ZZS_TYP.get(t, t))} <small>({esc(t)})</small></span></li>' for t in sorted(zc, key=lambda t: -zc[t]))
        zzs_box = f"""<section class="card nm-zzs" id="zachranky">
    <h2>Záchranná zdravotná služba</h2>
    <p>Na Slovensku je {sum(v for k, v in zc.items() if k != "VZZS")} staníc záchrannej zdravotnej služby a {zc.get("VZZS", 0)} staníc leteckej záchrannej služby. Pri ohrození života volajte <strong>155</strong> alebo 112 – záchranku vysiela operačné stredisko, stanica pacientov neprijíma.</p>
    <ul class="nm-zzsl">{chips}</ul>
    <p class="nm-acts"><a class="cta nm-btn" href="/lekarne/?typ=nemocnice&amp;zzs=1">Stanice na mape</a></p>
    <p class="hint">Zdroj: <a href="{esc(E.get("zzs_zdroj", ""))}" rel="nofollow">vyhláška MZ SR č. 116/2025 Z. z.</a> (sídla staníc, typy ambulancií a prevádzkový čas). Poloha je obec alebo jej časť podľa OpenStreetMap.</p>
  </section>"""
    jump = " ".join(f'<a class="chip" href="#kraj-{k.lower()}">{kn.replace(" kraj", "")}</a>' for k, _, kn in KRAJE)
    cak_line = ""
    if cak_k:
        cak_line = f"""<p>K {esc(cak_k)} čakalo na plánovanú operáciu <strong>{cak.get('pacienti', 0):,}</strong> pacientov, priemerne {cak.get('priemer', '–')} dní. Lehotu prekročilo {cak.get('nad_lehotu', 0):,} návrhov. <a href="/cakacie-lehoty/">Viac o čakaní</a>.</p>""".replace(",", " ")
    body = f"""{crumbs([("Domov", "/"), ("Nemocnice", None)])}
  <section class="intro">
    <p class="eyebrow">Nemocnice</p>
    <h1 class="page-h1">Nemocnice na Slovensku</h1>
    <p class="page-sub">Oddelenia, adresa, zaradenie do siete nemocníc a čakanie na operácie. Len úradné údaje so zdrojom – vlastné poradie nemocníc nerobíme.</p>
    <!--art-->{dotmap(H, PTS)}<p class="nm-mleg"><span class="k1">I. úroveň</span><span class="k2">II. – V.</span><span class="kp">partnerská</span><span class="ks">špecializovaná</span><span class="k0">ostatné</span></p><!--/art-->
  </section>
  <div class="nm-find"><input class="filter" type="search" id="nm-q" placeholder="Hľadať nemocnicu, mesto alebo oddelenie (napr. pôrodnica, Žilina)" aria-label="Hľadať nemocnicu"><p class="nm-res" id="nm-res" aria-live="polite"></p></div>
  <section class="card">
    <div class="stats3 big"><div><span>Pracovísk</span><b>{len(H)}</b></div><div><span>V sieti MZ SR</span><b>{len(mz)}</b></div><div><span>Čaká na operáciu</span><b>{f"{cak.get('pacienti', 0):,}".replace(",", " ") if cak_k else "–"}</b></div></div>
    {cak_line}
    <p class="hint">Sieť nemocníc: {cnt['I']} nemocníc I. úrovne, {cnt['II-V']} vyššej úrovne (II. – V.), {cnt['P']} partnerských a {cnt['S']} špecializovaných. Zdroje: register zdravotníckych zariadení e-VÚC (k {esc(datum_reg)}), <a href="{esc(zdroj_mz)}" rel="nofollow">MZ SR</a>, <a href="{esc(cak_src)}" rel="nofollow">ÚDZS</a>.</p>
    <p class="chips nm-jump">{jump}</p>
  </section>
  {"".join(sections)}
  {rest}
  {zm_box}
  {zzs_box}
  {links_box}"""
    write("/nemocnice/", page("Nemocnice na Slovensku – oddelenia, sieť nemocníc, čakanie na operáciu",
                              f"Zoznam {len(H)} nemocníc podľa krajov: oddelenia, adresa, úroveň v sieti nemocníc MZ SR a čakanie na plánované operácie podľa ÚDZS.",
                              "/nemocnice/", body, breadcrumb_ld([("Domov", "/"), ("Nemocnice", None)]), script=FIND_JS + c["FILTER_JS"]))
    urls.append(("/nemocnice/", "0.6"))
    n += 1

    # --- dostupnosť lekárov ---
    if vld:
        n += _dostupnost(c, vos, okres_slug, H, vos_src)
        (DATA.parent / "site" / "dostupnost.json").write_text(
            json.dumps(dostupnost_json(vos, okres_slug, AMB), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    return {h["pid"]: h["path"] for h in H}, cak


TYPY = [("vld", "Všeobecný lekár pre dospelých", "dospelí"), ("vldd", "Všeobecný lekár pre deti a dorast", "deti"),
        ("gyn", "Gynekológ", "gynekológ")]


def dostupnost_json(vos, okres_slug, amb):
    """Naplnenie siete ambulancií v okresoch (ÚDZS) pre mobilnú aplikáciu → /dostupnost.json.

    o: {okres: {s: slug, g: [lat, lon] okresného mesta alebo null, vld|vldd|gyn: [potrebné, v sieti, chýba, miera]}}
    Súradnice sú priemer ambulancií v okresnom meste, slúžia len na zoradenie okresov podľa vzdialenosti.
    """
    body = {}
    for r in amb:
        m = re.search(r"\d{3}\s?\d{2}\s+(.+)$", r[3])
        if m:
            body.setdefault(m.group(1).split("-")[0].strip(), []).append((r[0], r[1]))
    out = {}
    for o in sorted(okres_slug):
        pts = body.get(o)
        x = {"s": okres_slug[o], "g": [round(sum(p[i] for p in pts) / len(pts), 4) for i in (0, 1)] if pts else None}
        for t, _, _ in TYPY:
            d = ((vos.get(t) or {}).get("okresy") or {}).get(o)
            if d:
                x[t] = [d.get("opt"), d.get("amb"), d.get("chyba"), d.get("miera")]
        out[o] = x
    return {"k": (vos.get("vld") or {}).get("k", ""), "zdroj": "ÚDZS", "o": out}


def _dostupnost(c, vos, okres_slug, H, vos_src):
    esc, page, write, crumbs, breadcrumb_ld, urls = c["esc"], c["page"], c["write"], c["crumbs"], c["breadcrumb_ld"], c["urls"]
    k = (vos.get("vld") or {}).get("k", "")
    sas = (vos.get("sas") or {}).get("okresy") or {}
    vld = vos["vld"]["okresy"]
    n = 0
    expl = """<p>Úrad pre dohľad nad zdravotnou starostlivosťou (ÚDZS) každý rok porovnáva, koľko ambulancií by mal okres mať
    (<em>optimálna kapacita</em> podľa počtu poistencov) a koľko ich v ňom naozaj ordinuje. Jedna ambulancia = 35 ordinačných hodín
    týždenne u všeobecných lekárov, 30 hodín u gynekológov a špecialistov. <strong>Miera naplnenia</strong> pod 100 % znamená, že ambulancie chýbajú
    – nájsť lekára, ktorý vás prijme, môže byť ťažšie.</p>"""
    src = f'<p class="hint">Zdroj: <a href="{esc(vos_src)}" rel="nofollow">ÚDZS – vyhodnotenie verejnej optimálnej siete ambulancií</a>, stav k {esc(k)}. Pri gynekológoch a špecialistoch uvádzame najnižšiu mieru naplnenia z troch poisťovní. Bratislava a Košice sú spolu za všetky mestské okresy.</p>'

    def cell(d):
        if not d:
            return '<td class="mono">–</td>'
        ch = f'<small>chýba {num(d["chyba"])}</small>' if d.get("chyba") else ""
        p_ = max(0, min(100, round((d.get("miera") or 0) * 100)))
        return f'<td class="mono nm-{lvl(d.get("miera"))}">{pct(d.get("miera"))}<span class="nm-bar" style="--p:{p_}%"><i></i></span>{ch}</td>'

    secs = []
    for kk, _, kn in KRAJE:
        oks = sorted(o for o, d in vld.items() if d["kraj"] == kk)
        if not oks:
            continue
        rows = "".join(f'<tr><th scope="row"><a href="/dostupnost-lekarov/{okres_slug[o]}/">{esc(o)}</a></th>'
                       + "".join(cell((vos.get(t) or {}).get("okresy", {}).get(o)) for t, _, _ in TYPY) + "</tr>" for o in oks)
        secs.append(f"""<section class="card" id="kraj-{kk.lower()}"><h2>{kn}</h2>
    <div class="nm-tw"><table class="nm-t"><thead><tr><th scope="col">Okres</th><th scope="col">Dospelí</th><th scope="col">Deti</th><th scope="col">Gynek.</th></tr></thead>
    <tbody>{rows}</tbody></table></div></section>""")
    tot = {t: sum((d.get("chyba") or 0) for d in ((vos.get(t) or {}).get("okresy") or {}).values()) for t, _, _ in TYPY}
    nat = {}
    for t, _, _ in TYPY:
        ds = list(((vos.get(t) or {}).get("okresy") or {}).values())
        so, sa = sum(d.get("opt") or 0 for d in ds), sum(d.get("amb") or 0 for d in ds)
        nat[t] = sa / so if so else None
    jump = " ".join(f'<a class="chip" href="#kraj-{kk.lower()}">{kn.replace(" kraj", "")}</a>' for kk, _, kn in KRAJE)
    crumb_items = [("Domov", "/"), ("Dostupnosť lekárov", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Ambulancie v okresoch</p>
    <h1 class="page-h1">Dostupnosť lekárov v okresoch</h1>
    <p class="page-sub">Koľko všeobecných lekárov, pediatrov, gynekológov a špecialistov chýba vo vašom okrese podľa Úradu pre dohľad.</p>
    <!--art--><div class="nm-rings">{"".join(ring(nat[t], lab) for t, lab in (("vld", "dospelí"), ("vldd", "deti"), ("gyn", "gynekológ")) if nat.get(t) is not None)}</div><p class="nm-rcap">Slovensko spolu (súčet okresov) · miera naplnenia siete</p><!--/art-->
  </section>
  <section class="card">
    <div class="stats3 big"><div><span>Chýba – dospelí</span><b>{round(tot['vld'])}</b></div><div><span>Chýba – deti</span><b>{round(tot['vldd'])}</b></div><div><span>Chýba – gynek.</span><b>{round(tot['gyn'])}</b></div></div>
    {expl}
    <p class="hint">Stĺpce: všeobecný lekár pre dospelých, pre deti a dorast, gynekológ.</p>
    <p class="nm-legend"><span class="nm-lo">pod 80 %</span> <span class="nm-mid">80 – 99 %</span> <span class="nm-ok">100 % a viac</span></p>
    {src}
    <p class="chips nm-jump">{jump}</p>
  </section>
  {"".join(secs)}
  <section class="card">
    <h2>Hľadáte lekára?</h2>
    <ul class="plain nm-list">
      <li><a href="/kto-je-moj-lekar/">Kto je môj obvodný lekár</a> <small>zdravotné obvody podľa ulice</small></li>
      <li><a href="/lekarne/?typ=lekari">Ambulancie na mape</a> <small>s ordinačnými hodinami a neprítomnosťou</small></li>
      <li><a href="/nemocnice/">Nemocnice</a> <small>oddelenia a sieť nemocníc</small></li>
    </ul>
    <p class="hint">Ak vás žiadny všeobecný lekár nechce prijať, poisťovňa vám musí pomôcť nájsť lekára. Kontakty nájdete na stránke svojej poisťovne.</p>
  </section>"""
    write("/dostupnost-lekarov/", page("Dostupnosť lekárov v okresoch: kde chýbajú lekári",
                                       f"Miera naplnenia siete ambulancií v {len(vld)} okresoch podľa ÚDZS (k {k}): koľko chýba všeobecných lekárov, pediatrov, gynekológov a špecialistov.",
                                       "/dostupnost-lekarov/", body, breadcrumb_ld(crumb_items)))
    urls.append(("/dostupnost-lekarov/", "0.6"))
    n += 1

    for o, d0 in vld.items():
        kk = d0["kraj"]
        cards = ""
        for t, lab, _ in TYPY:
            d = (vos.get(t) or {}).get("okresy", {}).get(o)
            if not d:
                continue
            n63 = f'<li>Lekári vo veku 63+ rokov: <b class="mono">{pct(d.get("nad63"))}</b></li>' if d.get("nad63") is not None else ""
            cards += f"""<div class="nm-box nm-{lvl(d.get('miera'))}"><h3>{lab}</h3>{ring(d.get('miera'), 'naplnenie siete')}
      <ul class="plain"><li>Potrebných ambulancií: <b class="mono">{num(d.get('opt'))}</b></li><li>V sieti: <b class="mono">{num(d.get('amb'))}</b></li><li>Chýba: <b class="mono">{num(d.get('chyba'))}</b></li>{n63}</ul></div>"""
        sp = sorted(sas.get(o, []), key=lambda x: (x.get("miera") if x.get("miera") is not None else 9))
        sk = sorted(sas.get(f"kraj:{kk}", []), key=lambda x: (x.get("miera") if x.get("miera") is not None else 9))

        def sas_table(lst, cap):
            if not lst:
                return ""
            rows = "".join(f'<tr><th scope="row">{esc(x["druh"][0].upper() + x["druh"][1:])}</th><td class="mono nm-{lvl(x.get("miera"))}">{pct(x.get("miera"))}<span class="nm-bar" style="--p:{max(0, min(100, round((x.get("miera") or 0) * 100)))}%"><i></i></span></td>'
                           f'<td class="mono">{num(x.get("chyba")) if x.get("chyba") else "–"}</td></tr>' for x in lst)
            return f"""<div class="nm-tw"><table class="nm-t nm-sas"><caption>{cap}</caption><thead><tr><th scope="col">Ambulancia</th><th scope="col">Naplnenie</th><th scope="col">Chýba</th></tr></thead>
      <tbody>{rows}</tbody></table></div>"""
        miss = [x for x in sp + sk if x.get("chyba")]
        sas_html = ""
        if sp or sk:
            sas_html = f"""<section class="card">
    <h2>Špecialisti</h2>
    <p>{f"V okrese a kraji chýbajú ambulancie v {len(miss)} odboroch." if miss else "Sieť špecializovaných ambulancií je podľa ÚDZS naplnená."} Zoradené od najmenej naplnených.</p>
    {sas_table(sp, f"Okres {esc(o)}")}
    {sas_table(sk, f"Celý {KRAJ_NAZOV[kk]} (odbory, ktoré sa hodnotia za kraj)")}
  </section>"""
        hs = [h for h in H if h["okres"] == o]
        hosp = ""
        if hs:
            hosp = '<section class="card"><h2>Nemocnice v okrese</h2><ul class="plain nm-list">' + "".join(
                f'<li><a href="{h["path"]}">{esc(h["title"])}</a> <small>{esc(h["city"])}</small></li>' for h in hs) + "</ul></section>"
        crumb_items = [("Domov", "/"), ("Dostupnosť lekárov", "/dostupnost-lekarov/"), (f"Okres {o}", None)]
        title_o = "Bratislava (všetky okresy)" if o == "Bratislava" else ("Košice (všetky okresy)" if o == "Košice" else f"okres {o}")
        body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">{KRAJ_NAZOV[kk]}</p>
    <h1 class="page-h1">Dostupnosť lekárov: {esc(title_o)}</h1>
    <p class="page-sub">Koľko ambulancií by mal okres mať a koľko ich v ňom ordinuje – všeobecní lekári, pediatri, gynekológovia a špecialisti.</p>
    <!--art--><div class="nm-rings">{"".join(ring(((vos.get(t) or {}).get("okresy", {}).get(o) or {}).get("miera"), lab) for t, lab in (("vld", "dospelí"), ("vldd", "deti"), ("gyn", "gynekológ")))}</div><p class="nm-rcap">miera naplnenia siete v okrese</p><!--/art-->
  </section>
  <section class="card">
    <div class="nm-boxes">{cards}</div>
    {expl}
    {src}
  </section>
  {sas_html}
  {hosp}
  <section class="card">
    <h2>Hľadáte lekára?</h2>
    <ul class="plain nm-list">
      <li><a href="/kto-je-moj-lekar/">Kto je môj obvodný lekár</a> <small>zdravotné obvody podľa ulice</small></li>
      <li><a href="/lekarne/?typ=lekari">Ambulancie na mape</a></li>
      <li><a href="/dostupnost-lekarov/">Všetky okresy</a></li>
    </ul>
  </section>"""
        dv = d0
        write(f"/dostupnost-lekarov/{okres_slug[o]}/", page(
            f"Dostupnosť lekárov – {title_o}: chýbajúci lekári podľa ÚDZS",
            f"{title_o[0].upper() + title_o[1:]}: sieť všeobecných lekárov pre dospelých naplnená na {pct(dv.get('miera'))}, {chyba_txt(dv.get('chyba'))}. Pediatri, gynekológovia a špecialisti podľa ÚDZS k {k}.",
            f"/dostupnost-lekarov/{okres_slug[o]}/", body, breadcrumb_ld(crumb_items)))
        urls.append((f"/dostupnost-lekarov/{okres_slug[o]}/", "0.4"))
        n += 1
    return n
