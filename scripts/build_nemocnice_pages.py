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
import re
import unicodedata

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


def lvl(x):
    """CSS trieda podľa miery naplnenia (len vizuálne odlíšenie úradného čísla, nie hodnotenie)."""
    if x is None:
        return ""
    return "lo" if x < 0.8 else ("mid" if x < 1 else "ok")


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
    vld = (vos.get("vld") or {}).get("okresy") or {}
    okresy = set(vld)
    okres_slug = {o: slugify(o) for o in okresy}
    datum_reg = skd(L.get("datum", ""))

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
      <li><a href="/dostupnost-lekarov/">Dostupnosť lekárov v okresoch</a> <small>chýbajúce ambulancie podľa ÚDZS</small></li>
    </ul>
  </section>"""

    n = 0
    # --- stránky jednotlivých nemocníc ---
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
            oth = "<p>Ďalšie pracoviská prevádzkovateľa: " + ", ".join(f'<a href="{x["path"]}">{esc(x["site"] or x["city"])}</a>' for x in others[:12]) + "</p>"
        sub = " · ".join(x for x in (h["druh"].capitalize(), h["site"], h["city"], KRAJ_NAZOV.get(h["kraj"], "")) if x)
        body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Nemocnica</p>
    <h1 class="page-h1">{esc(h['title'])}</h1>
    <p class="page-sub">{esc(sub)}</p>
  </section>
  <section class="card">
    <h2>Adresa a navigácia</h2>
    <p>{esc(h['addr'])}</p>
    <p class="nm-acts"><a class="cta nm-btn" href="{nav}" target="_blank" rel="noopener">Navigovať</a> <a class="btn-ghost nm-btn" href="/lekarne/?typ=nemocnice">Nemocnice na mape</a> <a class="btn-ghost nm-btn" href="{esc(evuc_url(h))}" rel="nofollow">Detail v registri</a></p>
    {oth}
  </section>
  <section class="card">
    <h2>Oddelenia</h2>
    <ul class="nm-odd">{odd}</ul>
    <p class="hint">Podľa registra zdravotníckych zariadení samosprávneho kraja (e-VÚC), stav k {esc(datum_reg)}.</p>
  </section>
  <section class="card">
    <h2>Sieť nemocníc</h2>
    {siet_html}
  </section>
  {cak_html}
  {ok_html}
  {links_box}"""
        ld = [breadcrumb_ld(crumb_items), {
            "@context": "https://schema.org", "@type": "Hospital", "name": h["title"], "url": BASE + h["path"],
            "address": {"@type": "PostalAddress", "streetAddress": h["addr"].rsplit(",", 1)[0], "addressLocality": h["city"], "addressCountry": "SK"},
            "geo": {"@type": "GeoCoordinates", "latitude": h["lat"], "longitude": h["lon"]},
        }]
        desc = (f"{h['title']}, {h['city']}: adresa a navigácia, oddelenia"
                f"{', ' + KAT[m['kat']][0].lower() + ' v sieti nemocníc' if m and m['kat'] in KAT else ''}, čakanie na operáciu a dostupnosť lekárov v okrese.")
        write(h["path"], page(f"{h['title']}{'' if town_in(h) else ' – ' + h['city']}: oddelenia, adresa", desc, h["path"], body, ld))
        urls.append((h["path"], "0.4"))
        n += 1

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
    <p>Košický samosprávny kraj register nemocníc v systéme e-VÚC nezverejňuje. Nemocnice z Košického kraja zaradené do siete sú v zozname rozhodnutí MZ SR nižšie.</p></section>""")
            continue
        def li(h):
            site = ""
            tag = f' <span class="tag">{esc(KAT[h["mz"]["kat"]][0])}</span>' if h["mz"] and h["mz"]["kat"] in KAT else ""
            return f'<li><a href="{h["path"]}">{esc(h["title"])}</a> <small>{esc(h["city"])}{site}</small>{tag}</li>'
        rows = "".join(li(h) for h in hs)
        sections.append(f'<section class="card" id="kraj-{k.lower()}"><h2>{kn} <small class="nm-cnt">{len(hs)}</small></h2><ul class="plain nm-list">{rows}</ul></section>')
    rest = ""
    if mz_rest:
        rr = "".join(f'<li>{esc(m["n"])} <small>{esc(KAT.get(m["kat"], (m["kat"],))[0])}</small> · <a href="{esc(m["pdf"])}" rel="nofollow">rozhodnutie (PDF)</a></li>'
                     for m in sorted(mz_rest, key=lambda m: m["n"]))
        rest = f"""<section class="card" id="siet-mz"><h2>Ďalšie nemocnice v sieti MZ SR</h2>
    <p>Nemocnice zo zoznamu rozhodnutí MZ SR, ku ktorým nemáme pracovisko z registra (najmä Košický kraj alebo iný názov prevádzkovateľa).</p>
    <ul class="plain nm-list">{rr}</ul></section>"""
    cnt = {k: sum(1 for m in mz if m["kat"] == k) for k in KAT}
    jump = " ".join(f'<a class="chip" href="#kraj-{k.lower()}">{kn.replace(" kraj", "")}</a>' for k, _, kn in KRAJE)
    cak_line = ""
    if cak_k:
        cak_line = f"""<p>K {esc(cak_k)} čakalo na plánovanú operáciu <strong>{cak.get('pacienti', 0):,}</strong> pacientov, priemerne {cak.get('priemer', '–')} dní. Lehotu prekročilo {cak.get('nad_lehotu', 0):,} návrhov. <a href="/cakacie-lehoty/">Viac o čakaní</a>.</p>""".replace(",", " ")
    body = f"""{crumbs([("Domov", "/"), ("Nemocnice", None)])}
  <section class="intro">
    <p class="eyebrow">Nemocnice</p>
    <h1 class="page-h1">Nemocnice na Slovensku</h1>
    <p class="page-sub">Oddelenia, adresa, zaradenie do siete nemocníc a čakanie na operácie. Len úradné údaje so zdrojom – vlastné poradie nemocníc nerobíme.</p>
  </section>
  <section class="card">
    <div class="stats3 big"><div><span>Pracovísk</span><b>{len(H)}</b></div><div><span>V sieti MZ SR</span><b>{len(mz)}</b></div><div><span>Čaká na operáciu</span><b>{f"{cak.get('pacienti', 0):,}".replace(",", " ") if cak_k else "–"}</b></div></div>
    {cak_line}
    <p class="hint">Sieť nemocníc: {cnt['I']} nemocníc I. úrovne, {cnt['II-V']} vyššej úrovne (II. – V.), {cnt['P']} partnerských a {cnt['S']} špecializovaných. Zdroje: register zdravotníckych zariadení e-VÚC (k {esc(datum_reg)}), <a href="{esc(zdroj_mz)}" rel="nofollow">MZ SR</a>, <a href="{esc(cak_src)}" rel="nofollow">ÚDZS</a>.</p>
    <p class="chips nm-jump">{jump}</p>
  </section>
  {"".join(sections)}
  {rest}
  {links_box}"""
    write("/nemocnice/", page("Nemocnice na Slovensku – oddelenia, sieť nemocníc, čakanie na operáciu",
                              f"Zoznam {len(H)} nemocníc podľa krajov: oddelenia, adresa, úroveň v sieti nemocníc MZ SR a čakanie na plánované operácie podľa ÚDZS.",
                              "/nemocnice/", body, breadcrumb_ld([("Domov", "/"), ("Nemocnice", None)])))
    urls.append(("/nemocnice/", "0.6"))
    n += 1

    # --- dostupnosť lekárov ---
    if vld:
        n += _dostupnost(c, vos, okres_slug, H, vos_src)

    return {h["pid"]: h["path"] for h in H}, cak


TYPY = [("vld", "Všeobecný lekár pre dospelých", "dospelí"), ("vldd", "Všeobecný lekár pre deti a dorast", "deti"),
        ("gyn", "Gynekológ", "gynekológ")]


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
        return f'<td class="mono nm-{lvl(d.get("miera"))}">{pct(d.get("miera"))}{ch}</td>'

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
    jump = " ".join(f'<a class="chip" href="#kraj-{kk.lower()}">{kn.replace(" kraj", "")}</a>' for kk, _, kn in KRAJE)
    crumb_items = [("Domov", "/"), ("Dostupnosť lekárov", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Ambulancie v okresoch</p>
    <h1 class="page-h1">Dostupnosť lekárov v okresoch</h1>
    <p class="page-sub">Koľko všeobecných lekárov, pediatrov, gynekológov a špecialistov chýba vo vašom okrese podľa Úradu pre dohľad.</p>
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
    write("/dostupnost-lekarov/", page("Dostupnosť lekárov v okresoch – chýbajúci všeobecní lekári, pediatri, gynekológovia",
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
            cards += f"""<div class="nm-box nm-{lvl(d.get('miera'))}"><h3>{lab}</h3><p class="nm-big mono">{pct(d.get('miera'))}</p><p class="nm-cap">miera naplnenia siete</p>
      <ul class="plain"><li>Potrebných ambulancií: <b class="mono">{num(d.get('opt'))}</b></li><li>V sieti: <b class="mono">{num(d.get('amb'))}</b></li><li>Chýba: <b class="mono">{num(d.get('chyba'))}</b></li>{n63}</ul></div>"""
        sp = sorted(sas.get(o, []), key=lambda x: (x.get("miera") if x.get("miera") is not None else 9))
        sk = sorted(sas.get(f"kraj:{kk}", []), key=lambda x: (x.get("miera") if x.get("miera") is not None else 9))

        def sas_table(lst, cap):
            if not lst:
                return ""
            rows = "".join(f'<tr><th scope="row">{esc(x["druh"][0].upper() + x["druh"][1:])}</th><td class="mono nm-{lvl(x.get("miera"))}">{pct(x.get("miera"))}</td>'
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
            f"{title_o[0].upper() + title_o[1:]}: sieť všeobecných lekárov pre dospelých naplnená na {pct(dv.get('miera'))}, chýba {num(dv.get('chyba'))} ambulancií. Pediatri, gynekológovia a špecialisti podľa ÚDZS k {k}.",
            f"/dostupnost-lekarov/{okres_slug[o]}/", body, breadcrumb_ld(crumb_items)))
        urls.append((f"/dostupnost-lekarov/{okres_slug[o]}/", "0.4"))
        n += 1
    return n
