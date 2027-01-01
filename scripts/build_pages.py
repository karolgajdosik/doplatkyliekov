"""Vygeneruje statické podstránky webu doplatkyliekov.sk z dát v priečinku data/.

- /liek/<slug>/        každé balenie lieku: doplatok, alternatívy, história, zmena v budúcom mesiaci,
                       kto predpisuje, indikačné obmedzenia, výrobca, výpadky, ochranný limit
- /latka/<slug>/       všetky sily a balenia jednej účinnej látky
- /skupina/<atc>/      lieky podľa ATC skupiny (napr. „Betablokátory“)
- /skupiny/            prehľad ATC skupín
- /lieky/              abecedný zoznam účinných látok
- /zmeny/              zmeny doplatkov od budúceho mesiaca
- /vypadky/            lieky s hláseným prerušením dodávok
- /ochranny-limit/     vysvetlenie a kalkulačka ochranného limitu
- /404.html, /sitemap.xml, /assets/style.css

Používa iba štandardnú knižnicu Pythonu, takže beží aj ako build príkaz v Cloudflare Pages:
  python3 scripts/build_pages.py
"""
import datetime as dt
import importlib
import sys
import html
import json
import math
import re
import shutil
import unicodedata
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DATA = ROOT / "data"
BASE = "https://doplatkyliekov.sk"
GENERATED = ["hu", "uk", "lekarne", "hist", "na-vytlacenie", "vyhody-poistovni", "og", "ai", "asistent", "pristupnost", "choroby", "bez-doplatku", "statistiky", "liek", "latka", "lieky", "skupina", "skupiny", "zmeny", "vypadky", "ochranny-limit", "assets",
             "moje-lieky", "o-nas", "ako-pocitame", "kontakt", "podnet", "ochrana-sukromia", "podmienky-pouzivania", "clanky", "upozornenia", "data", "pre-lekarov", "vlozit", "index-doplatkov", "upozornenia-sukl", "pomocky", "dieteticke-potraviny", "kto-je-moj-lekar", "kupele", "cakacie-lehoty", "nemocnice", "nemocnica", "dostupnost-lekarov", "telo", "zubar", "kvalita-nemocnic", "liek-na-vynimku", "ockovanie",
             "vyhodnejsie-balenie", "prehliadky", "nove-ambulancie", "pozor-z-letaka", "kviz"]
OPERATOR = "IT Future s. r. o."      # prevádzkovateľ webu (od 27. 11. 2026), obchodné meno podľa registra
OPERATOR_INFO = ", so sídlom Černyševského 10, 851 01 Bratislava-Petržalka, IČO: 52966593"
# odborný garant obsahu (farmaceut): ("Meno Priezvisko", "PharmDr., farmaceut v lekárni …") – zatiaľ nie je
REVIEWER = None
CONTACT = "kontakt@doplatkyliekov.sk"  # presmerované cez Cloudflare Email Routing
SUKL_DB = "https://www.sukl.sk/rozsirene-vyhladavanie?search_type=drugs"
_SUKL_NAMES = None


def sukl_url(kod):
    """Stránka lieku na novom webe ŠÚKL (SPC, príbalový leták, oznamy): /<názov z registra>-<kód>.
    Pravidlo overené na 135 liekoch vrátane lomiek, desatinných čiarok, % a +; bez názvu vyhľadávanie podľa kódu."""
    global _SUKL_NAMES
    if _SUKL_NAMES is None:
        f = Path(__file__).resolve().parent.parent / "data" / "register.json"
        _SUKL_NAMES = json.loads(f.read_text(encoding="utf-8")).get("nazov", {}) if f.exists() else {}
    nm = _SUKL_NAMES.get(kod)
    if not nm:
        return f"{SUKL_DB}&drug_fulltext={kod}"
    s = unicodedata.normalize("NFD", nm.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[\s/]+", "-", s)
    s = re.sub(r"-+", "-", re.sub(r"[^a-z0-9.\-]", "", s)).strip("-")
    return f"https://www.sukl.sk/{s}-{kod.lower()}"
SUKL_VYPADKY = "https://www.sukl.sk/informacie-o-dostupnosti-liekov-na-trhu"
MESIACE = ["jan", "feb", "mar", "apr", "máj", "jún", "júl", "aug", "sep", "okt", "nov", "dec"]
MESIACE_GEN = ["januára", "februára", "marca", "apríla", "mája", "júna", "júla", "augusta", "septembra",
               "októbra", "novembra", "decembra"]


# ---------- pomocné funkcie ----------

def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def slugify(s, limit=60):
    s = re.sub(r"[^a-z0-9]+", "-", norm(s)).strip("-")
    return s[:limit].rstrip("-")


def product_slug(name, kod):
    # rovnaká logika je v site/index.html (funkcia productSlug)
    return f"{slugify(name)}-{slugify(kod)}"


def esc(s):
    return html.escape(str(s if s is not None else ""), quote=True)


def eur(n):
    if n is None:
        return "–"
    s = f"{n:,.2f}".replace(",", " ").replace(".", ",")
    return s + " €"


def type_label(t):
    if not t:
        return ""
    if t[0] == "O":
        return "Originál"
    if "B" in t:
        return "Biologický"
    if "G" in t:
        return "Generikum"
    return ""


def short_pack(pack):
    return re.sub(r"\s*\(.*$", "", pack or "").strip()


PACK_RE = re.compile(r"^(tbl|cps|drg|tob|lyo)[a-z .]*?\s(\d+)", re.I)


def pack_count(pack):
    """Počet tabliet/kapsúl v balení pre pevné perorálne lieky, inak None."""
    m = PACK_RE.match(pack or "")
    if not m:
        return None
    n = int(m.group(2))
    return n if 1 <= n <= 1000 else None


def unit_words(pack):
    """(jednotné číslo, genitív množného čísla) podľa liekovej formy."""
    f = (pack or "").split(" ")[0].lower()
    return {"tbl": ("tableta", "tabliet"), "cps": ("kapsula", "kapsúl"), "drg": ("dražé", "dražé")}.get(f, ("kus", "kusov"))


def lean_groups(groups):
    """Ľahké dáta pre prehliadač: [kód, názov, balenie, konečná cena, úhrada, doplatok, typ, započítateľný doplatok, kusov]."""
    return [{"a": g["a"], "s": g["s"], "f": g["f"],
             "i": [[it["kod"], it["name"], it["pack"], it["konc"], it["uzp"], it["dop"], it.get("typ"),
                    it.get("pdop"), pack_count(it["pack"])] for it in g["i"]]}
            for g in groups]


# ochorenia → ATC predpony (len orientačné zaradenie podľa ATC klasifikácie)
CONDITIONS = [
    ("vysoky-krvny-tlak", "vysoký krvný tlak", "Lieky na vysoký krvný tlak", ["C02", "C03", "C07", "C08", "C09"],
     "Lieky na liečbu vysokého krvného tlaku (hypertenzie) patria medzi najčastejšie predpisované lieky. Mnohé sa užívajú roky, preto sa rozdiel v doplatku výrazne prejaví."),
    ("cholesterol", "vysoký cholesterol", "Lieky na cholesterol", ["C10"],
     "Lieky na znižovanie cholesterolu a tukov v krvi, napríklad statíny a ezetimib, vrátane ich kombinácií."),
    ("cukrovka", "cukrovka", "Lieky na cukrovku", ["A10"],
     "Inzulíny a lieky na zníženie hladiny cukru v krvi pri cukrovke (diabetes mellitus)."),
    ("stitna-zlaza", "štítna žľaza", "Lieky na štítnu žľazu", ["H03"],
     "Lieky pri zníženej alebo zvýšenej činnosti štítnej žľazy. Pri týchto liekoch lekári neodporúčajú zbytočne striedať výrobcov."),
    ("riedenie-krvi", "riedenie krvi", "Lieky na riedenie krvi", ["B01"],
     "Lieky proti zrážaniu krvi (antikoagulanciá a antiagreganciá), napríklad po infarkte, mŕtvici alebo pri fibrilácii predsiení."),
    ("srdce", "choroby srdca", "Lieky na srdce", ["C01"],
     "Lieky pri srdcovom zlyhaní, poruchách rytmu a angíne pectoris."),
    ("astma-chochp", "astma a CHOCHP", "Lieky na astmu a CHOCHP", ["R03"],
     "Inhalačné a iné lieky pri astme a chronickej obštrukčnej chorobe pľúc."),
    ("alergia", "alergia", "Lieky na alergiu", ["R06", "R01AD", "S01G"],
     "Antihistaminiká, nosové spreje s kortikoidmi a očné kvapky pri alergii."),
    ("zaludok-reflux", "žalúdok a pálenie záhy", "Lieky na žalúdok a pálenie záhy", ["A02"],
     "Lieky znižujúce tvorbu žalúdočnej kyseliny, napríklad omeprazol či pantoprazol, pri refluxe a vredovej chorobe."),
    ("bolest-zapal", "bolesť a zápal", "Lieky na bolesť a zápal", ["M01A", "N02A", "N02B"],
     "Lieky proti bolesti a protizápalové lieky hradené poisťovňou."),
    ("migrena", "migréna", "Lieky na migrénu", ["N02C"],
     "Lieky na liečbu a predchádzanie záchvatov migrény."),
    ("depresia-uzkost", "depresia a úzkosť", "Lieky na depresiu a úzkosť", ["N06A", "N05B"],
     "Antidepresíva a lieky proti úzkosti."),
    ("spanok", "poruchy spánku", "Lieky na spanie", ["N05C"],
     "Hypnotiká a sedatíva hradené poisťovňou."),
    ("psychiatria", "psychózy", "Lieky na psychózy a bipolárnu poruchu", ["N05A"],
     "Antipsychotiká používané pri schizofrénii, bipolárnej poruche a ďalších ochoreniach."),
    ("epilepsia", "epilepsia", "Lieky na epilepsiu", ["N03"],
     "Antiepileptiká. Pri týchto liekoch je zámena výrobcu citlivá, vždy ju konzultujte s lekárom."),
    ("parkinson", "Parkinsonova choroba", "Lieky na Parkinsonovu chorobu", ["N04"],
     "Lieky zmierňujúce príznaky Parkinsonovej choroby."),
    ("demencia", "demencia", "Lieky na demenciu", ["N06D"],
     "Lieky pri Alzheimerovej chorobe a iných demenciách."),
    ("osteoporoza", "osteoporóza", "Lieky na osteoporózu", ["M05"],
     "Lieky posilňujúce kosti pri osteoporóze."),
    ("dna", "dna", "Lieky na dnu", ["M04"],
     "Lieky znižujúce kyselinu močovú a lieky pri záchvate dny."),
    ("prostata-mocovy-mechur", "prostata a močový mechúr", "Lieky na prostatu a močový mechúr", ["G04"],
     "Lieky pri zväčšenej prostate a pri hyperaktívnom močovom mechúre."),
    ("glaukom", "zelený zákal", "Lieky na zelený zákal (glaukóm)", ["S01E"],
     "Očné kvapky znižujúce vnútroočný tlak."),
    ("antibiotika", "infekcie", "Antibiotiká", ["J01"],
     "Antibiotiká na liečbu bakteriálnych infekcií hradené poisťovňou."),
    ("pohlavne-hormony", "hormonálna liečba", "Pohlavné hormóny", ["G03"],
     "Lieky s pohlavnými hormónmi hradené poisťovňou, napríklad pri hormonálnej substitučnej liečbe."),
]


COND_LABELS = {
    "C09": "ACE inhibítory a sartany", "M01A": "Nesteroidové protizápalové lieky", "N02A": "Opioidy",
    "N02B": "Iné lieky proti bolesti", "N02C": "Lieky na migrénu", "N06A": "Antidepresíva", "N05B": "Anxiolytiká",
    "N05C": "Hypnotiká a sedatíva", "N05A": "Antipsychotiká", "N06D": "Lieky na demenciu",
    "S01E": "Lieky na glaukóm", "R01AD": "Nosové spreje s kortikoidmi", "S01G": "Očné lieky pri alergii",
}


COND_HU = {  # maďarské výrazy pre hľadanie asistenta
    "vysoky-krvny-tlak": ["vérnyomás", "magas vérnyomás", "hipertónia"], "cholesterol": ["koleszterin"],
    "cukrovka": ["cukorbeteg", "cukorbetegség", "diabétesz", "inzulin"], "stitna-zlaza": ["pajzsmirigy"],
    "riedenie-krvi": ["vérhígító", "véralvadás"], "srdce": ["szív", "szívelégtelenség"], "astma-chochp": ["asztma", "copd"],
    "alergia": ["allergia", "allergiás"], "zaludok-reflux": ["gyomor", "gyomorégés", "reflux"], "bolest-zapal": ["fájdalom", "gyulladás", "fájdalomcsillapító"],
    "migrena": ["migrén"], "depresia-uzkost": ["depresszió", "szorongás"], "spanok": ["alvás", "altató", "álmatlanság"],
    "psychiatria": ["pszichózis", "skizofrénia", "bipoláris"], "epilepsia": ["epilepszia"], "parkinson": ["parkinson"],
    "demencia": ["demencia", "alzheimer"], "osteoporoza": ["csontritkulás", "oszteoporózis"], "dna": ["köszvény"],
    "prostata-mocovy-mechur": ["prosztata", "húgyhólyag"], "glaukom": ["zöldhályog", "glaukóma"], "antibiotika": ["antibiotikum", "fertőzés"],
    "pohlavne-hormony": ["hormon", "hormonpótlás"],
}

COND_UK = {  # ukrajinské výrazy pre hľadanie asistenta
    "vysoky-krvny-tlak": ["тиск", "гіпертонія", "гіпертензія"], "cholesterol": ["холестерин"],
    "cukrovka": ["діабет", "цукровий", "інсулін", "цукор"], "stitna-zlaza": ["щитовидн", "щитоподібн"],
    "riedenie-krvi": ["розрідження крові", "антикоагулянт", "згортання"], "srdce": ["серце", "серцев"], "astma-chochp": ["астма", "хозл"],
    "alergia": ["алергі"], "zaludok-reflux": ["шлунок", "печія", "рефлюкс"], "bolest-zapal": ["біль", "болю", "запален", "знеболювальн"],
    "migrena": ["мігрен"], "depresia-uzkost": ["депресі", "тривог"], "spanok": ["сон", "безсоння", "снодійн"],
    "psychiatria": ["психоз", "шизофрені", "біполярн"], "epilepsia": ["епілепсі"], "parkinson": ["паркінсон"],
    "demencia": ["деменці", "альцгеймер"], "osteoporoza": ["остеопороз"], "dna": ["подагр"],
    "prostata-mocovy-mechur": ["простат", "сечов"], "glaukom": ["глауком"], "antibiotika": ["антибіотик", "інфекці"],
    "pohlavne-hormony": ["гормон"],
}


def conditions_for(atc):
    return [c for c in CONDITIONS if any(atc.startswith(x) for x in c[3])]


def year_calc(p, cheapest):
    """Kalkulačka ročného doplatku (len pre tablety a kapsuly). Predvolený výpočet je v HTML, JS ho prepočíta."""
    ks = pack_count(p["pack"])
    if not ks or p["dop"] is None:
        return ""
    one, many = unit_words(p["pack"])
    best = cheapest if (cheapest and cheapest["dop"] is not None and p["dop"] - cheapest["dop"] > 0.005) else None
    year = 365 / ks * p["dop"]
    packs = 365 / ks
    best_html = ""
    if best:
        by = 365 / ks * best["dop"]
        best_html = (f'<p class="yc-best">S liekom <a href="/liek/{esc(best["slug"])}/">{esc(best["name"])}</a> by ste doplatili '
                     f'<b data-yc="best">{eur(by)}</b> ročne. Ušetríte <b class="save" data-yc="save">{eur(year - by)}</b> za rok.</p>')
    attrs = f'data-ks="{ks}" data-dop="{p["dop"]}"' + (f' data-best="{best["dop"]}"' if best else "")
    return f"""
  <section class="card year-calc" {attrs}>
    <h2>Koľko doplatíte za rok</h2>
    <label class="yc-dose">Koľko {esc(many)} užívate denne
      <span class="yc-input"><button type="button" data-step="-0.5" aria-label="Menej">−</button><input type="number" inputmode="decimal" min="0.25" max="20" step="0.25" value="1" aria-label="Počet denne"><button type="button" data-step="0.5" aria-label="Viac">+</button></span>
    </label>
    <p class="yc-out">Balenie ({ks} {esc(many if ks >= 5 else one)}) vám vydrží <b data-yc="days">{ks} dní</b>. Za rok spotrebujete približne <b data-yc="packs">{str(round(packs, 1)).removesuffix(".0").replace(".", ",")}</b> balenia a doplatíte <b class="big-num" data-yc="year">{eur(year)}</b>.</p>
    {best_html}
    <p class="hint">Orientačný výpočet pri nepretržitom užívaní 365 dní a dnešnom doplatku. Dávkovanie vždy určuje lekár.</p>
  </section>"""


def plural(n, one, few, many):
    if n == 1:
        return f"1 {one}"
    if 2 <= n <= 4:
        return f"{n} {few}"
    return f"{n} {many}"


def plural_lieky(n):
    return plural(n, "liek", "lieky", "liekov")


def sk_date(iso):
    y, m, d = (int(x) for x in iso[:10].split("-"))
    return f"{d}. {m}. {y}"


def sk_date_long(iso):
    y, m, d = (int(x) for x in iso[:10].split("-"))
    return f"{d}. {MESIACE_GEN[m - 1]} {y}"


def load(name, default=None):
    p = DATA / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


# ---------- šablóny ----------

# písma sú na vlastnom serveri (site/fonts, @font-face v style.css) – rýchlejšie a bez kontaktu s Google
FONTS = ('<link rel="preload" href="/fonts/inter-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>'
         '<link rel="preload" href="/fonts/space-grotesk-latin-wght-normal.woff2" as="font" type="font/woff2" crossorigin>'
         '<meta name="theme-color" content="#05070a">'
         '<link rel="manifest" href="/manifest.webmanifest">'
         '<link rel="apple-touch-icon" href="/icons/apple-touch-icon.png">'
         '<meta name="apple-mobile-web-app-capable" content="yes">'
         '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">'
         '<meta name="apple-mobile-web-app-title" content="Doplatky">')

CAPSULE = ('<svg class="capsule" width="40" height="22" viewBox="0 0 40 22" aria-hidden="true"><rect x="1" y="1" width="38" height="20" rx="10" '
           'fill="none" stroke="var(--accent)" stroke-width="2"/><path d="M11 1h9v20h-9a10 10 0 0 1 0-20z" fill="var(--accent)"/></svg>')

ICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' "
        "rx='8' fill='%2305070a'/%3E%3Crect x='4' y='10' width='24' height='12' rx='6' fill='none' stroke='%233df5b0' "
        "stroke-width='2.4'/%3E%3Cpath d='M10 10h6v12h-6a6 6 0 0 1 0-12z' fill='%233df5b0'/%3E%3C/svg%3E")


# ---------- spoločné rozloženie: hlavička, menu, zobrazenie, spodná lišta, pätička ----------

def _svg(d):
    return (f'<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true">{d}</svg>')


IC = {
    "search": _svg('<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>'),
    "mine": _svg('<path d="M6 3h12v18l-6-4.5L6 21z"/>'),
    "heart": _svg('<path d="M20.4 5.6a5 5 0 0 0-7.1 0L12 6.9l-1.3-1.3a5 5 0 0 0-7.1 7.1L12 21l8.4-8.3a5 5 0 0 0 0-7.1z"/><path d="M3.5 12h4l1.5-3 3 6 1.5-3h7"/>'),
    "shield": _svg('<path d="M12 3 4 6v6c0 4.5 3.4 8.3 8 9 4.6-.7 8-4.5 8-9V6z"/><path d="m9 12 2 2 4-4"/>'),
    "menu": _svg('<path d="M4 6h16M4 12h16M4 18h16"/>'),
    "trend": _svg('<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>'),
    "alert": _svg('<path d="M12 3 2 20h20z"/><path d="M12 10v4M12 17.5v.5"/>'),
    "zero": _svg('<circle cx="12" cy="12" r="9"/><path d="M9 12.5l2 2 4-4.5"/>'),
    "sun": _svg('<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>'),
    "moon": _svg('<path d="M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z"/>'),
    "auto": _svg('<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8M12 17v4"/>'),
    "spark": _svg('<path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/>'),
    "share": _svg('<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="m8.6 13.5 6.8 4M15.4 6.5l-6.8 4"/>'),
    "print": _svg('<path d="M6 9V3h12v6"/><rect x="3" y="9" width="18" height="8" rx="2"/><path d="M6 14h12v7H6z"/>'),
    "bell": _svg('<path d="M6 8a6 6 0 1 1 12 0c0 7 3 8 3 8H3s3-1 3-8"/><path d="M10 20a2 2 0 0 0 4 0"/>'),
    "pill": _svg('<path d="m10.5 20.5 10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7z"/><path d="m8.5 8.5 7 7"/>'),
    "map": _svg('<path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2z"/><path d="M9 4v14M15 6v14"/>'),
    "hosp": _svg('<path d="M4 21V5l8-3 8 3v16"/><path d="M10 9h4M12 7v4M9 21v-5h6v5"/>'),
    "tag": _svg('<path d="M3 12V4h8l10 10-8 8z"/><circle cx="7.5" cy="8.5" r="1.5"/>'),
    "flask": _svg('<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.8 3h10.4a2 2 0 0 0 1.8-3l-5-9V3"/><path d="M7.5 15h9"/>'),
    "grid": _svg('<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>'),
    "box": _svg('<path d="M3 7l9-4 9 4v10l-9 4-9-4z"/><path d="m3 7 9 4 9-4M12 11v10"/><path d="m15.5 14.5 3 3m0-3-3 3"/>'),
    "back": _svg('<path d="M9 14 4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/>'),
    "gift": _svg('<rect x="3" y="8" width="18" height="5" rx="1"/><path d="M5 13v8h14v-8M12 8v13"/><path d="M12 8S10.5 3 8 3.5 7 8 12 8zm0 0s1.5-5 4-4.5S17 8 12 8z"/>'),
    "aid": _svg('<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V4h6v3M12 10.5v6M9 13.5h6"/>'),
    "bottle": _svg('<path d="M10 2h4v3h-4zM9 5h6l1 3v12a2 2 0 0 1-2 2h-4a2 2 0 0 1-2-2V8z"/><path d="M8 12h8"/>'),
    "steth": _svg('<path d="M6 3v6a5 5 0 0 0 10 0V3"/><path d="M11 14v2a5 5 0 0 0 10 0v-1"/><circle cx="21" cy="12" r="2"/>'),
    "clock": _svg('<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>'),
    "home": _svg('<path d="M3 11 12 3l9 8v10H3z"/><path d="M10 21v-6h4v6"/>'),
    "tooth": _svg('<path d="M7 3c-2.5 0-4 2-4 4.5 0 3 1.5 4.5 2 7 .4 2.2.8 6.5 2.5 6.5s1.6-4.5 2.5-6.5c.4-.9 1.6-.9 2 0 .9 2 .8 6.5 2.5 6.5s2.1-4.3 2.5-6.5c.5-2.5 2-4 2-7C21 5 19.5 3 17 3c-2 0-3 1-5 1S9 3 7 3z"/>'),
    "drop": _svg('<path d="M12 3s7 7.5 7 12a7 7 0 0 1-14 0c0-4.5 7-12 7-12z"/>'),
    "cube": _svg('<path d="M12 2 3 7v10l9 5 9-5V7z"/><path d="m3 7 9 5 9-5M12 12v10"/>'),
}

# skript v <head>: použije uloženú voľbu zobrazenia ešte pred vykreslením (bez bliknutia).
# Prvý riadok: Cloudflare Web Analytics počíta aj zmenu adresy bez načítania stránky (filter, karta, #odkaz) ako nové zobrazenie.
# Beží pred ich skriptom a udalosť mu zastaví; prechody medzi stránkami sa počítajú ďalej.
PREFS_HEAD = ("<script>try{window.navigation&&navigation.addEventListener('navigate',function(e){if(e.destination.sameDocument)e.stopImmediatePropagation();});}catch(e){}"
              "(function(){var d=document.documentElement;d.dataset.theme='dark';d.dataset.fs='1';"
              "try{var s=JSON.parse(localStorage.getItem('zobrazenie.v1')||'{}');if(s.t)d.dataset.theme=s.t;"
              "if(s.f!=null)d.dataset.fs=s.f;if(s.c)d.dataset.contrast='high';if(s.m)d.dataset.motion='off';}catch(e){}var t=d.dataset.theme;"
              "d.dataset.eff=(t==='dark'||(t==='auto'&&window.matchMedia&&matchMedia('(prefers-color-scheme: dark)').matches))?'dark':'light';})();</script>")

# (adresa, názov, krátky názov na mobil, triedy: m = aj na mobile, x-960 / x-1100 = skryť pod danou šírkou)
NAV_TOP = [("/", "Vyhľadať", "", ""), ("/bez-doplatku/", "Bez doplatku", "Bez doplatku", "m"),
           ("/lekarne/", "Lekárne a lekári", "Lekárne", "m x-960"), ("/ochranny-limit/", "Ochranný limit", "Limit", "x-960"),
           ("/vyhody-poistovni/", "Výhody poisťovní", "", "x-1100")]

# Menu (15. 11. 2026): najprv 6 najpoužívanejších stránok ako dlaždice, potom dve skupiny, napokon zbalené
# stránky pre odborníkov a o webe. (skupina, položky, druh: top / list / fold)
MENU = [
    ("Najčastejšie", [("/", "Vyhľadať liek"), ("/moje-lieky/", "Moje lieky"), ("/bez-doplatku/", "Lieky bez doplatku"),
                      ("/lekarne/", "Mapa: lekárne, lekári, pohotovosti"), ("/nemocnice/", "Nemocnice"), ("/telo/", "3D telo")], "top"),
    ("Lieky a pomôcky", [("/choroby/", "Lieky podľa ochorenia"), ("/lieky/", "Účinné látky"), ("/skupiny/", "Lieky podľa skupín"),
                         ("/zmeny/", "Zmeny doplatkov"), ("/vyhodnejsie-balenie/", "Výhodnejšie balenie"), ("/pozor-z-letaka/", "Šoférovanie a alkohol pri liekoch"), ("/ochranny-limit/", "Ochranný limit – vrátenie doplatkov"), ("/liek-na-vynimku/", "Liek na výnimku"), ("/vyhody-poistovni/", "Výhody poisťovní"), ("/vypadky/", "Výpadky liekov"), ("/upozornenia-sukl/", "Stiahnuté lieky a oznamy ŠÚKL"),
                         ("/pomocky/", "Zdravotnícke pomôcky"), ("/dieteticke-potraviny/", "Dietetické potraviny"), ("/asistent/", "AI asistent"), ("/kviz/", "Kvíz Nočná lekáreň")], "list"),
    ("Lekári a zdravotníctvo", [("/kto-je-moj-lekar/", "Kto je môj obvodný lekár"), ("/nemocnice/", "Nemocnice"), ("/cakacie-lehoty/", "Čakanie na operáciu"), ("/kvalita-nemocnic/", "Kvalita nemocníc"),
                                ("/dostupnost-lekarov/", "Dostupnosť lekárov v okresoch"), ("/nove-ambulancie/", "Nové ambulancie"), ("/prehliadky/", "Prehliadky zadarmo podľa veku"), ("/zubar/", "Zubár: čo je hradené"), ("/ockovanie/", "Očkovanie"), ("/kupele/", "Kúpele"),
                                ("/upozornenia/sprava/", "Upozornenia e-mailom"), ("/clanky/", "Články a návody")], "list"),
    ("Pre lekárov a médiá", [("/pre-lekarov/", "Ťahák pre ambulancie"), ("/data/", "Dáta pre novinárov"), ("/index-doplatkov/", "Index doplatkov"),
                             ("/statistiky/", "Doplatky v číslach"), ("/vlozit/", "Kalkulačka na váš web"), ("/na-vytlacenie/", "Plagát a letáky na vytlačenie")], "fold"),
    ("O webe", [("/o-nas/", "O nás"), ("/ako-pocitame/", "Ako počítame"), ("/podnet/", "Nahlásiť podnet"), ("/kontakt/", "Kontakt"), ("/ochrana-sukromia/", "Ochrana súkromia"), ("/podmienky-pouzivania/", "Podmienky používania"),
                ("/pristupnost/", "Vyhlásenie o prístupnosti")], "fold"),
]


def _cur(href, path):
    if href == "/":
        return ' aria-current="page"' if path == "/" else ""
    return ' aria-current="page"' if path.startswith(href) else ""


# hlavná navigácia (7. 12. 2026, návrh II): štyri sekcie s podnadpisom, hľadanie, Moje lieky, Zobrazenie, Menu.
# Lieky otvárajú panel „lieky“ (na počítači rozbaľovacie menu, na mobile vysúvací panel).
LIEKY_PREFIX = ("/liek/", "/latka/", "/lieky/", "/skupina", "/choroby/", "/bez-doplatku/", "/zmeny/", "/vypadky/", "/upozornenia-sukl/",
                "/pomocky/", "/dieteticke-potraviny/", "/ochranny-limit/", "/liek-na-vynimku/", "/vyhody-poistovni/", "/asistent/", "/clanky/", "/vyhodnejsie-balenie/", "/pozor-z-letaka/")
MAIN_NAV = [("/lekarne/", "Mapa", "lekárne a lekári", "map", ("/lekarne/", "/kto-je-moj-lekar/")),
            ("/nemocnice/", "Nemocnice", "oddelenia a čakanie", "hosp", ("/nemocnic", "/cakacie-lehoty/", "/dostupnost-lekarov/", "/kupele/", "/zubar/", "/kvalita-nemocnic/", "/ockovanie/", "/prehliadky/", "/nove-ambulancie/")),
            ("/telo/", "3D telo", "podľa časti tela", "cube", ("/telo/",))]
# (skupina, [(adresa, názov, popis, ikona, kľúč živého čísla)])
LIEKY_MENU = [
    ("Doplatky", [("/", "Porovnať doplatok", "a nájsť lacnejšiu náhradu", "tag", "n"),
                  ("/vyhodnejsie-balenie/", "Výhodnejšie balenie", "malá alebo veľká krabička", "box", ""),
                  ("/bez-doplatku/", "Lieky bez doplatku", "za tieto neplatíte nič", "zero", "zero"),
                  ("/choroby/", "Lieky podľa ochorenia", "tlak, cukrovka, cholesterol…", "heart", "cond"),
                  ("/lieky/", "Účinné látky", "všetky lieky s rovnakou látkou", "flask", "subst"),
                  ("/skupiny/", "Lieky podľa skupín", "triedenie ATC", "grid", "")]),
    ("Zmeny a ušetrenie", [("/zmeny/", "Zmeny doplatkov", "čo zlacnelo a zdraželo", "trend", "zm"),
                           ("/vypadky/", "Výpadky liekov", "čo chýba v lekárňach", "box", "vyp"),
                           ("/upozornenia-sukl/", "Stiahnuté lieky", "oznamy ŠÚKL", "alert", "oz"),
                           ("/ochranny-limit/", "Vrátenie doplatkov", "ochranný limit", "back", ""),
                           ("/liek-na-vynimku/", "Liek na výnimku", "keď poisťovňa liek bežne nehradí", "pill", ""),
                           ("/vyhody-poistovni/", "Príspevky poisťovní", "čo preplatí VšZP, Dôvera, Union", "gift", "vyh")]),
    ("Aj mimo liekov", [("/pomocky/", "Zdravotnícke pomôcky", "glukomery, plienky, ortézy", "aid", "zp"),
                        ("/dieteticke-potraviny/", "Dietetické potraviny", "dojčenská a enterálna výživa", "bottle", "dp"),
                        ("/pozor-z-letaka/", "Šoférovanie a alkohol", "čo píše príbalový leták", "alert", ""),
                        ("/upozornenia/sprava/", "Upozornenia e-mailom", "keď sa zmení cena vášho lieku", "bell", "free"),
                        ("/asistent/", "Opýtať sa AI", "vlastnými slovami", "spark", "ai"),
                        ("/kviz/", "Kvíz Nočná lekáreň", "rozsvieťte osem regálov", "pill", "")]),
]
LP_CONDS = [("vysoky-krvny-tlak", "Tlak"), ("cholesterol", "Cholesterol"), ("cukrovka", "Cukrovka"), ("riedenie-krvi", "Riedenie krvi"),
            ("bolest-zapal", "Bolesť"), ("alergia", "Alergia"), ("astma-chochp", "Astma")]
LP_STATS = {}


def lp_stats():
    """Živé čísla pre panel Lieky; vypočíta ich main(), ďalšie skripty buildu ich načítajú zo site/assets/lp_stats.json."""
    if not LP_STATS:
        try:
            LP_STATS.update(json.loads((SITE / "assets" / "lp_stats.json").read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
    return LP_STATS


def sk_num(n):
    return f"{n:,}".replace(",", "\u00a0")


def _in(path, prefixes):
    return any(path.startswith(x) for x in prefixes)


def site_header(path):
    lieky_on = path == "/" or _in(path, LIEKY_PREFIX)
    items = [f'<button type="button" class="mn-item{" on" if lieky_on else ""}" data-open="lieky" aria-haspopup="dialog" aria-controls="lieky">'
             f'{IC["pill"]}<span class="mn-tx"><b class="mn-t">Lieky</b><span class="mn-s">doplatky a náhrady</span></span></button>']
    for h, t, sub, ic, pre in MAIN_NAV:
        cur = ' aria-current="page"' if _in(path, pre) else ""
        badge = '<span class="mn-new">BETA</span>' if h == "/telo/" else ""
        items.append(f'<a class="mn-item{" telo" if h == "/telo/" else ""}" href="{h}"{cur}>{IC[ic]}<span class="mn-tx"><b class="mn-t">{esc(t)}{badge}</b>'
                     f'<span class="mn-s">{esc(sub)}</span></span></a>')
    return f"""<a class="skip" href="#obsah">Preskočiť na obsah</a>
<header class="site-head v3">
  <div class="site-head-in">
    <a class="brand-link" href="/" aria-label="doplatkyliekov.sk – úvod">{CAPSULE}<span class="brand-name">doplatky<b>liekov</b>.sk</span></a>
    {social_icons()}
    <nav class="main-nav" aria-label="Hlavná navigácia">{"".join(items)}</nav>
    <a class="head-search" href="/#q" data-search aria-label="Hľadať liek (skratka Ctrl K alebo /)">{IC["search"]}<span class="hs-t">Hľadať liek…</span><kbd>Ctrl K</kbd></a>
    <a class="head-btn mine" href="/moje-lieky/"{_cur("/moje-lieky/", path)}>{IC["mine"]}<span class="lbl">Moje lieky</span><span data-mine-count hidden></span></a>
    <button type="button" class="head-btn disp" data-open="zobrazenie" aria-haspopup="dialog" aria-controls="zobrazenie" aria-label="Zobrazenie: farebný režim, veľkosť písma, režim pre slabozrakých" title="Zobrazenie: farebný režim, veľkosť písma, režim pre slabozrakých"><span class="aa" aria-hidden="true">Aa</span><span class="lbl">Zobrazenie</span></button>
    <button type="button" class="head-btn menu-btn" data-open="menu" aria-haspopup="dialog" aria-controls="menu" aria-label="Menu – všetky stránky">{IC["menu"]}<span class="lbl">Menu</span></button>
  </div>
</header>"""


def lieky_panel(path):
    st = lp_stats()
    cols = ""
    for gi, (g, items) in enumerate(LIEKY_MENU):
        lis = ""
        for h, t, d, ic, key in items:
            badge = st.get("b", {}).get(key, "") if key else ""
            bcls = " up" if key == "zm" else " warn" if key in ("vyp", "oz") else ""
            bd = f'<em class="lp-b{bcls}">{esc(badge)}</em>' if badge else ""
            lis += (f'<li><a href="{h}"{_cur(h, path) if h != "/" else ""}><span class="lp-ic">{IC[ic]}</span>'
                    f'<span class="lp-tx"><b>{esc(t)}</b><span>{bd}{esc(d)}</span></span></a></li>')
        cols += f'<section class="lp-g g{gi + 1}"><h3>{esc(g)}</h3><ul>{lis}</ul></section>'
    meta = st.get("meta", "")
    conds = "".join(f'<a href="/choroby/{c}/">{esc(n)}</a>' for c, n in LP_CONDS)
    hero = f"""<div class="lp-hero">
    <div class="lp-art" aria-hidden="true"><img src="/img3d/tablet-A.webp" alt="" width="200" height="150" loading="lazy" decoding="async"><img src="/img3d/capsule-C.webp" alt="" width="160" height="120" loading="lazy" decoding="async"></div>
    <p class="lp-kick">Porovnanie doplatkov</p>
    <h3 class="lp-h">Neplaťte za liek viac, než musíte</h3>
    <p class="lp-p">Rovnaká látka, sila aj balenie často stoja v lekárni o niekoľko eur menej.</p>
    <form class="lp-form" action="/" role="search"><label class="sr-only" for="lp-q">Názov lieku</label><input id="lp-q" name="q" type="search" placeholder="napr. Concor" autocomplete="off"><button type="submit">Porovnať</button></form>
    {f'<p class="lp-meta">{esc(meta)}</p>' if meta else ""}
  </div>"""
    return f"""<div class="sheet lieky-panel" id="lieky" role="dialog" aria-modal="true" aria-labelledby="lieky-h" hidden>
  <div class="sheet-head"><h2 id="lieky-h">Lieky</h2><button type="button" class="sheet-close" data-close aria-label="Zavrieť">×</button></div>
  <div class="lp-wrap">
  {hero}
  <nav class="lp-cols" aria-label="Lieky a doplatky">{cols}</nav>
  </div>
  <div class="lp-conds"><span>Lieky na</span>{conds}<a class="lp-all" href="/choroby/">všetky ochorenia →</a></div>
</div>"""


def site_panels(path):
    def lis(items):
        return "".join(f'<li><a href="{h}"{_cur(h, path) if h != "/" else ""}>{esc(t)}</a></li>' for h, t in items)
    groups = ""
    for g, items, kind in MENU:
        if kind == "top":
            groups += f'<section class="menu-top"><h3 class="sr-only">{esc(g)}</h3><ul>{lis(items)}</ul></section>'
        elif kind == "fold":
            groups += f'<details class="menu-fold"><summary>{esc(g)}</summary><ul>{lis(items)}</ul></details>'
        else:
            groups += f'<section><h3>{esc(g)}</h3><ul>{lis(items)}</ul></section>'

    return lieky_panel(path) + f"""<div class="sheet-backdrop" hidden data-close></div>
<div class="sheet" id="menu" role="dialog" aria-modal="true" aria-labelledby="menu-h" hidden>
  <div class="sheet-head"><h2 id="menu-h">Menu</h2><button type="button" class="sheet-close" data-close aria-label="Zavrieť menu">×</button></div>
  <button type="button" class="head-btn menu-display" data-open="zobrazenie"><span class="aa" aria-hidden="true">Aa</span>Zobrazenie: svetlý režim, písmo, pre slabozrakých</button>
  <nav class="menu-groups" aria-label="Všetky stránky">{groups}</nav>
  {social_links()}
</div>
<div class="sheet settings" id="zobrazenie" role="dialog" aria-modal="true" aria-labelledby="zob-h" hidden>
  <div class="sheet-head"><h2 id="zob-h">Zobrazenie</h2><button type="button" class="sheet-close" data-close aria-label="Zavrieť nastavenia zobrazenia">×</button></div>
  <fieldset class="set-group">
    <legend>Farebný režim</legend>
    <div class="seg">
      <label>{IC["moon"]}<input type="radio" name="theme" value="dark">Tmavý</label>
      <label>{IC["sun"]}<input type="radio" name="theme" value="light">Svetlý</label>
      <label>{IC["auto"]}<input type="radio" name="theme" value="auto">Podľa zariadenia</label>
    </div>
  </fieldset>
  <div class="set-group">
    <p class="set-label" id="fs-label">Veľkosť písma</p>
    <div class="fs-row" role="group" aria-labelledby="fs-label">
      <button type="button" class="minus" data-fs="-1" aria-label="Zmenšiť písmo">A−</button>
      <output id="fs-out" aria-live="polite">100 %</output>
      <button type="button" class="plus" data-fs="1" aria-label="Zväčšiť písmo">A+</button>
    </div>
  </div>
  <label class="switch">
    <strong>Režim pre slabozrakých</strong>
    <input type="checkbox" role="switch" id="set-contrast">
    <small>Vysoký kontrast, väčšie a čitateľnejšie písmo, podčiarknuté odkazy, bez animácií a priehľadných efektov.</small>
  </label>
  <label class="switch">
    <strong>Bez animácií</strong>
    <input type="checkbox" role="switch" id="set-motion">
    <small>Zastaví pohyblivé prvky: žiaru v pozadí, obiehajúci okraj a bežiaci pás úspor.</small>
  </label>
  <button type="button" class="set-reset" id="set-reset">Obnoviť pôvodné zobrazenie</button>
  <p class="set-note">Voľba sa uloží len v tomto prehliadači.</p>
</div>"""


def bottom_nav(path):
    lieky_on = path == "/" or _in(path, LIEKY_PREFIX)
    out = [f'<button type="button" data-open="lieky" aria-haspopup="dialog" aria-controls="lieky"{" class=on" if lieky_on else ""}>{IC["pill"]}<span>Lieky</span></button>']
    for h, t, sub, ic, pre in MAIN_NAV:
        cur = ' aria-current="page"' if _in(path, pre) else ""
        out.append(f'<a href="{h}"{cur}{" class=telo" if h == "/telo/" else ""}>{IC[ic]}<span>{esc(t)}</span></a>')
    out.append(f'<a href="/moje-lieky/"{_cur("/moje-lieky/", path)}>{IC["mine"]}<span data-mine-count hidden></span><span>Moje lieky</span></a>')
    return f'<nav class="bottom-nav" aria-label="Hlavná navigácia">{"".join(out)}</nav>'


# profily na sociálnych sieťach (číselná adresa stránky na Facebooku je trvalá, presmeruje na jej profil);
# rovnaké adresy sú v "sameAs" v templates/index.html
SOCIAL = [
    ("Facebook", "https://www.facebook.com/1525029374026036", _svg('<path d="M14 21v-7.5h3l.5-3.5H14V8c0-1.1.5-2 2-2h1.7V3.2C17.2 3.1 16.3 3 15.3 3 12.6 3 11 4.6 11 7.5V10H8v3.5h3V21"/>')),
    ("Instagram", "https://www.instagram.com/doplatkyliekov/", _svg('<rect x="3.5" y="3.5" width="17" height="17" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17" cy="7" r=".6"/>')),
]


def social_links(label="Sledujte nás"):
    """Odkazy na sociálne siete do pätičky a do menu."""
    links = "".join(f'<a href="{u}" rel="me noopener" target="_blank">{ic}{n}</a>' for n, u, ic in SOCIAL)
    return f'<div class="social"><span>{esc(label)}</span>{links}</div>'


def social_icons():
    """Len ikonky sociálnych sietí do hlavičky, hneď za logo."""
    links = "".join(f'<a href="{u}" rel="me noopener" target="_blank" title="{n}" aria-label="{n}">{ic}</a>' for n, u, ic in SOCIAL)
    return f'<div class="head-social">{links}</div>'


PODNET_JS = """<script>
(function () {
  var f = document.getElementById('pf'), stav = f.querySelector('.pf-stav'), tl = f.querySelector('.pf-tl'), text = document.getElementById('pf-text'), z = f.querySelector('.pf-z');
  var stranka = new URLSearchParams(location.hash.slice(1)).get('z') || '';
  if (/^\\/[\\w\\-./%]{1,200}$/.test(stranka)) { z.querySelector('b').textContent = stranka; z.hidden = false; }
  else if (stranka !== 'appka') stranka = '';
  z.querySelector('button').addEventListener('click', function () { stranka = ''; z.hidden = true; text.focus(); });
  f.addEventListener('submit', async function (e) {
    e.preventDefault();
    var d = Object.fromEntries([...new FormData(f)].map(function (x) { return [x[0], String(x[1]).trim()]; }));
    if (d.text.length < 5) { stav.textContent = 'Napíšte, prosím, aspoň pár slov.'; text.focus(); return; }
    tl.disabled = true; stav.textContent = 'Odosielam…';
    try {
      var r = await fetch('https://mestovcislach.sk/api/podnet', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(Object.assign(d, { stranka: stranka })) });
      stav.textContent = (await r.json()).sprava;
      if (r.ok) f.reset();
    } catch (x) { stav.textContent = 'Podnet sa neodoslal. Skúste to, prosím, neskôr alebo nám napíšte e-mail.'; }
    tl.disabled = false;
  });
})();
</script>"""


def podnet_pas(path):
    """Výzva na podnet na konci každej slovenskej stránky; #z= povie, ktorej stránky sa podnet týka."""
    if path == "/podnet/":
        return ""
    return (f'<aside class="podnet-pas" aria-label="Podnet na zlepšenie"><p><b>Čo máme zlepšiť?</b> Chýba tu niečo alebo niečo nesedí?</p>'
            f'<a class="btn-ghost" href="/podnet/#z={esc(path)}">Nahlásiť podnet</a></aside>')


def site_footer(platnost_html, alts=None):
    cols = "".join(
        f'<section><h2>{esc(g)}</h2><ul>' + "".join(f'<li><a href="{h}">{esc(t)}</a></li>' for h, t in items) + "</ul></section>"
        for g, items, _ in [MENU[1], MENU[2], MENU[3]])
    return f"""<footer>
    <nav class="foot-cols" aria-label="Ďalšie stránky">{cols}</nav>
    <p>Zdroj: Zoznam kategorizovaných liekov Ministerstva zdravotníctva SR, platný od {platnost_html}, a hlásenia o dodávkach liekov ŠÚKL. Ceny sú v eurách s DPH.</p>
    <p>Stránka slúži na informáciu, nie je reklamou na lieky a nenahrádza radu lekára ani lekárnika. Poradie liekov určuje výlučne výška doplatku.</p>
    {social_links()}
    <p><a href="{APPKA}" target="_blank" rel="noopener">Aplikácia Doplatky liekov pre Android v Google Play</a></p>
    <p>{lang_links(alts or alt_paths("root"), "sk")}</p>
  </footer>"""


# ---------- cudzojazyčné verzie (maďarská, ukrajinská) – texty v scripts/langs.py ----------
from langs import LANGS
from illus3d import figure as fig3d
from build_siroke import rozdel


def alt_paths(kind, slug=None):
    """Cesty jednej stránky vo všetkých jazykoch: {"sk": …, "hu": …, "uk": …}."""
    sk = {"root": "/", "drug": f"/liek/{slug}/", "ai": "/asistent/", "limit": "/ochranny-limit/"}[kind]
    out = {"sk": sk}
    for code, L in LANGS.items():
        out[code] = L[kind] + (f"{slug}/" if kind == "drug" else "") if kind != "root" else L["root"]
    return out


def hreflang_links(alts):
    return "".join(f'<link rel="alternate" hreflang="{c}" href="{esc(BASE + u)}">' for c, u in alts.items()) + \
        f'<link rel="alternate" hreflang="x-default" href="{esc(BASE + alts["sk"])}">'


def lang_links(alts, skip):
    """Odkazy na ostatné jazykové verzie do pätičky."""
    names = {"sk": "Slovenská verzia tejto stránky", **{c: L["self"] for c, L in LANGS.items()}}
    # preložené stránky liekov (vyše 9 tisíc) sú noindex; nofollow, aby Google nemíňal čas na ne namiesto slovenských
    nf = lambda u: ' rel="nofollow"' if re.match(r"^/(hu/gyogyszer|uk/liky)/.+", u) else ""
    return " · ".join(f'<a href="{esc(u)}" hreflang="{c}" lang="{c}"{nf(u)}>{esc(names[c])}</a>' for c, u in alts.items() if c != skip)


def site_header_l(L, path):
    root = L["root"]

    def nav_link(h, t, short, cls):
        label = f'<span class="l">{esc(t)}</span><span class="s">{esc(short)}</span>' if short else esc(t)
        return f'<a href="{h}"{_cur(h, path) if h != root else (" aria-current=\"page\"" if path == root else "")}{f" class=\"{cls}\"" if cls else ""}>{label}</a>'
    links = "".join(nav_link(*x) for x in L["nav_top"])
    return f"""<a class="skip" href="#obsah">{esc(L["skip"])}</a>
<header class="site-head">
  <div class="site-head-in">
    <a class="brand-link" href="{root}" aria-label="{esc(L["brand_aria"])}">{CAPSULE}<span class="brand-name">doplatky<b>liekov</b>.sk</span></a>
    {social_icons()}
    <nav class="top-nav" aria-label="{esc(L["nav_aria"])}">{links}</nav>
    <a class="head-btn mine" href="/moje-lieky/">{IC["mine"]}<span class="lbl">{esc(L["mine"])}</span><span data-mine-count hidden></span></a>
    <a class="head-btn ai-btn" href="{L["ai"]}"{_cur(L["ai"], path)} aria-label="{esc(L["ai_lbl"])}" title="{esc(L["ai_btn_title"])}">{IC["spark"]}<span class="lbl">{esc(L["ai_lbl"])}</span></a>
    <button type="button" class="head-btn theme-btn" data-theme-toggle aria-label="{esc(L["theme_aria"])}" title="{esc(L["theme_title"])}"><span class="to-light">{IC["sun"]}</span><span class="to-dark">{IC["moon"]}</span></button>
    <button type="button" class="head-btn disp" data-open="zobrazenie" aria-haspopup="dialog" aria-controls="zobrazenie" aria-label="{esc(L["disp_aria"])}" title="{esc(L["disp_title"])}"><span class="aa" aria-hidden="true">Aa</span><span class="lbl">{esc(L["disp_lbl"])}</span></button>
    <button type="button" class="head-btn menu-btn" data-open="menu" aria-haspopup="dialog" aria-controls="menu">{IC["menu"]}<span class="lbl">{esc(L["menu_lbl"])}</span></button>
  </div>
</header>"""


def site_panels_l(L, path):
    groups = "".join(
        f'<section><h3>{esc(g)}</h3><ul>' + "".join(f'<li><a href="{h}"{" aria-current=\"page\"" if h == path else ""}>{esc(t)}</a></li>' for h, t in items)
        + "</ul></section>" for g, items in L["menu"])
    return f"""<div class="sheet-backdrop" hidden data-close></div>
<div class="sheet" id="menu" role="dialog" aria-modal="true" aria-labelledby="menu-h" hidden>
  <div class="sheet-head"><h2 id="menu-h">{esc(L["menu_h"])}</h2><button type="button" class="sheet-close" data-close aria-label="{esc(L["menu_close"])}">×</button></div>
  <button type="button" class="head-btn menu-display" data-open="zobrazenie"><span class="aa" aria-hidden="true">Aa</span>{esc(L["menu_disp"])}</button>
  <nav class="menu-groups" aria-label="{esc(L["menu_all"])}">{groups}</nav>
  {social_links(L["follow"])}
</div>
<div class="sheet settings" id="zobrazenie" role="dialog" aria-modal="true" aria-labelledby="zob-h" hidden>
  <div class="sheet-head"><h2 id="zob-h">{esc(L["disp_h"])}</h2><button type="button" class="sheet-close" data-close aria-label="{esc(L["disp_close"])}">×</button></div>
  <fieldset class="set-group">
    <legend>{esc(L["theme_legend"])}</legend>
    <div class="seg">
      <label>{IC["moon"]}<input type="radio" name="theme" value="dark">{esc(L["t_dark"])}</label>
      <label>{IC["sun"]}<input type="radio" name="theme" value="light">{esc(L["t_light"])}</label>
      <label>{IC["auto"]}<input type="radio" name="theme" value="auto">{esc(L["t_auto"])}</label>
    </div>
  </fieldset>
  <div class="set-group">
    <p class="set-label" id="fs-label">{esc(L["fs"])}</p>
    <div class="fs-row" role="group" aria-labelledby="fs-label">
      <button type="button" class="minus" data-fs="-1" aria-label="{esc(L["fs_minus"])}">A−</button>
      <output id="fs-out" aria-live="polite">100 %</output>
      <button type="button" class="plus" data-fs="1" aria-label="{esc(L["fs_plus"])}">A+</button>
    </div>
  </div>
  <label class="switch">
    <strong>{esc(L["contrast"])}</strong>
    <input type="checkbox" role="switch" id="set-contrast">
    <small>{esc(L["contrast_desc"])}</small>
  </label>
  <label class="switch">
    <strong>{esc(L["motion"])}</strong>
    <input type="checkbox" role="switch" id="set-motion">
    <small>{esc(L["motion_desc"])}</small>
  </label>
  <button type="button" class="set-reset" id="set-reset">{esc(L["reset"])}</button>
  <p class="set-note">{esc(L["set_note"])}</p>
</div>"""


def bottom_nav_l(L, path):
    out = []
    for h, t, ic in L["bottom"]:
        badge = '<span data-mine-count hidden></span>' if ic == "mine" else ""
        cur = ' aria-current="page"' if (h == path or (h != L["root"] and path.startswith(h))) else ""
        out.append(f'<a href="{h}"{cur}>{IC[ic]}{badge}<span>{esc(t)}</span></a>')
    out.append(f'<button type="button" data-open="menu" aria-haspopup="dialog" aria-controls="menu">{IC["menu"]}<span>{esc(L["menu_lbl"])}</span></button>')
    return f'<nav class="bottom-nav" aria-label="{esc(L["bottom_aria"])}">{"".join(out)}</nav>'


def site_footer_l(L, platnost_html, alts):
    cols = "".join(
        f'<section><h2>{esc(g)}</h2><ul>' + "".join(f'<li><a href="{h}">{esc(t)}</a></li>' for h, t in items) + "</ul></section>"
        for g, items in L["menu"])
    return f"""<footer>
    <nav class="foot-cols" aria-label="{esc(L["foot_aria"])}">{cols}</nav>
    <p>{lang_links(alts, L["code"])}</p>
    <p>{L["foot_src"].format(platnost=platnost_html)}</p>
    <p>{esc(L["foot_disc"])}</p>
    {social_links(L["follow"])}
  </footer>"""


def page_l(L, title, description, path, body, alts, jsonld=None, script="", og=None, noindex=False):
    og_url = BASE + (og or "/og/default.jpg")
    url = BASE + path
    ld = f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>' if jsonld else ""
    body = rozdel(web_hero(path, body))
    return f"""<!doctype html>
<html lang="{L["code"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(url)}">
{'<meta name="robots" content="noindex,follow">' if noindex else hreflang_links(alts)}
<meta property="og:url" content="{esc(url)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:type" content="website">
<meta property="og:image" content="{esc(og_url)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:locale" content="{L["locale"]}">
<meta property="og:site_name" content="doplatkyliekov.sk">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{ICON}">
{PREFS_HEAD}
{FONTS}
<link rel="stylesheet" href="/style.css">
<link rel="stylesheet" href="/assets/pages.css">
{ld}
</head>
<body>
{site_header_l(L, path)}
<div class="wrap">
<main id="obsah">
{body}
</main>
  {site_footer_l(L, esc(PLATNOST), alts)}
</div>
{bottom_nav_l(L, path)}
{site_panels_l(L, path)}
<script src="/ui.js" defer></script>
<script src="/moje.js" defer></script>
{script}
</body>
</html>
"""


def crumbs_l(L, items):
    return crumbs(items).replace('aria-label="Navigácia"', f'aria-label="{esc(L["crumbs_aria"])}"')


def drug_page_l(L, c):
    """Stránka lieku v jazyku L; c = údaje pripravené pre slovenskú stránku."""
    import build_liek as bl
    p, g, items, cheapest, saving, pk = c["p"], c["g"], c["items"], c["cheapest"], c["saving"], c["pk"]
    D = L["drug"]
    rows = []
    for x in items:
        cls = "row" + (" sel" if x is p else "") + (" best" if cheapest and x["dop"] == cheapest["dop"] else "")
        tags = []
        tl = L["types"].get(type_label(x["typ"]), "")
        if tl:
            tags.append(f'<span class="tag">{tl}</span>')
        if cheapest and x["dop"] == cheapest["dop"] and len(items) > 1:
            tags.append(f'<span class="tag best">{L["tag_best"]}</span>')
        elif x["dop"] == 0:
            tags.append(f'<span class="tag zero">{L["tag_zero"]}</span>')
        if c["vyp"].get(x["kod"], {}).get("stav") in ("R", "Z"):
            tags.append(f'<span class="tag">{L["tag_vyp"]}</span>')
        nm = esc(x["name"]) if x is p else f'<a href="{D}{esc(x["slug"])}/">{esc(x["name"])}</a>'
        width = round(x["dop"] / c["max_dop"] * 100, 1)
        rows.append(f'<li class="{cls}"><div class="row-name">{nm}<span class="tags">{"".join(tags)}</span></div>'
                    f'<div class="row-dop">{eur(x["dop"])}</div><div class="row-pack">{esc(x["pack"])}</div>'
                    f'<div class="row-sub">{L["price_row"].format(eur(x["konc"]))}</div><div class="track"><i style="width:{width}%"></i></div></li>')
    if saving > 0.005:
        desc = L["desc_save"].format(name=p["name"], pk=pk, dop=eur(p["dop"]), cname=cheapest["name"], cdop=eur(cheapest["dop"]), save=eur(saving))
        clink = f'<a href="{D}{esc(cheapest["slug"])}/">{esc(cheapest["name"])}</a>'
        verdict = (f'<div class="verdict"><p>{L["verdict_save"].format(name=esc(p["name"]), dop=eur(p["dop"]), clink=clink, cdop=eur(cheapest["dop"]))}</p>'
                   f'<div class="big">−{eur(saving)}<small>{L["per_pack"]}</small></div>'
                   f'<p class="pharm-row"><small>{L["pharm_hint"]}</small></p></div>')
    elif len(items) > 1:
        desc = L["desc_cheap"].format(name=p["name"], pk=pk, dop=eur(p["dop"]), s=g["s"])
        verdict = f'<div class="verdict none"><p>{L["verdict_cheap"].format(name=esc(p["name"]), dop=eur(p["dop"]))}</p></div>'
    else:
        desc = L["desc_single"].format(name=p["name"], pk=pk, dop=eur(p["dop"]), konc=eur(p["konc"]), s=g["s"])
        verdict = f'<div class="verdict none"><p>{L["verdict_single"].format(name=esc(p["name"]))}</p></div>'
    upo = ""
    vstate, nxt, change = c["vstate"], c["nxt"], c["change"]
    if vstate and vstate.get("stav") in ("R", "Z", "PR", "PZ"):
        alts_av = [x for x in c["available"] if x is not p]
        extra = L["vyp_alt"].format(link=f'<a href="{D}{esc(alts_av[0]["slug"])}/">{esc(alts_av[0]["name"])}</a>', dop=eur(alts_av[0]["dop"])) if alts_av else ""
        upo += bl.skratka(L["vyp"][vstate["stav"]], L["vyp_text"].format(od=L["date"](vstate["od"]), extra=extra))
    if change and nxt:
        nd = L["date"](nxt["platnostIso"])
        if change["gone"]:
            upo += bl.skratka(L["gone_title"].format(nd=nd), L["gone_text"])
        elif change["diff"] is not None and abs(change["diff"]) >= 0.01:
            up = change["diff"] > 0
            upo += bl.skratka(L["change_title"].format(nd=nd, verb=L["up"] if up else L["down"], dop=eur(change["dop"])), L["change_now"].format(dop=eur(p["dop"])))
    hist = ""
    if c["chart"]:
        vals = [v for _, v in c["points"]]
        hist = f"""
  <section class="card">
    <h2>{L["hist_h"]}</h2>
    {c["chart"].replace('aria-label="Vývoj doplatku"', f'aria-label="{esc(L["chart_aria"])}"')}
    <div class="stats3">
      <div><span>{L["lo"]}</span><b>{eur(min(vals))}</b></div>
      <div><span>{L["hi"]}</span><b>{eur(max(vals))}</b></div>
      <div><span>{L["now"]}</span><b>{eur(vals[-1])}</b></div>
    </div>
  </section>"""
    facts = []
    if c["po"]:
        facts.append((L["f_who"], L["only_spec"].format(list=", ".join(c["odb"].get(x, x) for x in c["po"]))))
    elif "po" in p:
        facts.append((L["f_who"], L["any_doc"]))
    if c["io_flag"]:
        facts.append((L["f_io"], L["io_val"]))
    if p.get("gp"):
        facts.append((L["f_gp"], L["gp_val"]))
    if p.get("pdop") is not None:
        facts.append((L["f_lim"], L["lim_val"].format(pdop=eur(p["pdop"]), limit=L["limit"])))
    facts.append((L["f_subst"], f'{esc(g["s"])}, {esc(g["f"])}'))
    if p.get("drz"):
        facts.append((L["f_drz"], esc(c["drz_names"].get(p["drz"], p["drz"]))))
    facts.append((L["f_kod"], f'<span class="mono">{esc(p["kod"])}</span> · <span class="mono">{esc(g["a"])}</span>'))
    from urllib.parse import quote as _q
    ai = "".join(f'<a rel="nofollow" href="{L["ai"]}?kod={esc(p["kod"])}&amp;q={_q(q)}">{esc(q)}</a>' for q in L["qs"])
    notes = "".join(f'<div class="note"><h3>{esc(h)}</h3><p>{esc(t)}</p></div>' for h, t in L["notes"])
    tlac = ((pharm_button(p, cheapest, L["pharm_btn"]) if saving > 0.005 else "")
            + mine_button(p).replace("Pridať do Mojich liekov", L["mine_short"]))
    porovnanie = f"""
  <section class="slip">
    <div class="slip-head">
      <p class="eyebrow">{L["subst_eyebrow"]}</p>
      <h2>{esc(g['s'])}, {esc(g['f'])}</h2>
      <div class="slip-meta"><span class="mono">ATC {esc(g['a'])}</span><span class="mono">ŠÚKL {esc(p['kod'])}</span><span>{L["types"].get(type_label(p['typ']), L["type_default"])}</span></div>
    </div>
    <div class="prices">
      <div><span>{L["prices"][0]}</span><b class="dop">{eur(p['dop'])}</b></div>
      <div><span>{L["prices"][1]}</span><b>{eur(p['uzp'])}</b></div>
      <div><span>{L["prices"][2]}</span><b>{eur(p['konc'])}</b></div>
    </div>
    {verdict}
    <ul class="rows">{''.join(rows)}</ul>
    <p class="slip-foot">{L["slip_foot"].format(n=len(items))}</p>
  </section>"""
    o_lieku = f"""
  <section class="card">
    <h2>{L["about_h"]}</h2>
    <dl class="facts-dl">{"".join(f"<dt>{esc(k)}</dt><dd>{v}</dd>" for k, v in facts)}</dl>
  </section>"""
    o_lieku += fig3d(p['pack'], g['a'], note=L["illus_note"], alt=L["illus_note"] + " – " + p["name"])
    body = f"""{crumbs_l(L, [(L["home_lbl"], L["root"]), (g["s"], None)])}
  <section class="intro lk-h">
    <h1 class="page-h1">{esc(p['name'])}</h1>
    <p class="page-sub">{esc(g['s'])} <small>({esc(short_pack(p['pack']))})</small></p>
  </section>
{bl.hlava(p, items, cheapest, eur, tlac, upo, L["lk"], D)}
{bl.zalozky([("porovnanie", L["zal"][0], porovnanie), ("rok", L["zal"][1], hist), ("liek", L["zal"][2], o_lieku)], L["zal_aria"])}
  <section class="card ai-card">
    <h2>{IC["spark"]}{L["ai_h"]}</h2>
    <nav class="cond-chips" aria-label="{esc(L["ai_aria"])}">{ai}</nav>
    <p class="hint">{L["ai_hint"]}</p>
  </section>
  <section class="notes">
    {notes}
  </section>"""
    path = D + p["slug"] + "/"
    # noindex (8. 12. 2026): ~9 tisíc preložených šablónových stránok liekov po novembrovom core update ťahalo dole kvalitu webu;
    # stránky ostávajú pre ľudí (prepínač jazyka), Google indexuje len slovenské
    write(path, page_l(L, L["drug_title"].format(name=p["name"], pk=pk), desc, path, body, alt_paths("drug", p["slug"]), script=bl.SKRIPTY, og=c["og"], noindex=True))
    return path


MAPA_CSS = """.mapa-head{margin:4px 0 14px}
.mapa-h1{font-size:clamp(26px,5.2vw,38px);line-height:1.1;letter-spacing:-.02em;margin:0 0 6px}
.mapa-sub{margin:0;color:var(--muted);max-width:60ch}
.mapa{--cat:#087a5f;position:relative;height:max(500px,calc(100dvh - 210px));border-radius:22px;overflow:hidden;background:#e7eeea;box-shadow:0 1px 2px rgba(16,40,32,.08),0 18px 40px -22px rgba(16,40,32,.35);isolation:isolate;overflow:clip}
.mapa-map{position:absolute;inset:0;z-index:0;background:linear-gradient(135deg,#e9f0ec,#dfe8e3)}
.mapa-map:not(.vec) .leaflet-tile-pane{filter:saturate(.55) contrast(1.02) brightness(1.03)}
.mapa-map.fail::after{content:"Mapa sa nenačítala";position:absolute;inset:0;display:grid;place-items:center;color:var(--muted)}
.mapa .leaflet-control-attribution{font-size:11px;background:rgba(255,255,255,.75);border-radius:8px 0 0 0}
.mapa .leaflet-control-zoom{border:0!important;box-shadow:0 2px 10px rgba(16,40,32,.18);border-radius:14px;overflow:hidden;margin:0 14px 14px 0!important}
.mapa .leaflet-control-zoom a{width:44px;height:44px;line-height:44px;font-size:22px;color:var(--ink);border:0}
/* horná lišta: vyhľadávanie a kategórie */
.mapa-top{position:absolute;z-index:500;top:12px;left:12px;right:12px;display:grid;grid-template-columns:minmax(0,1fr);gap:10px;pointer-events:none}
.mapa-top>*{pointer-events:auto}
.mapa-search{position:relative;display:flex;align-items:center;gap:6px;background:#fff;border-radius:999px;padding:4px 4px 4px 16px;box-shadow:0 2px 6px rgba(16,40,32,.10),0 10px 28px -10px rgba(16,40,32,.35)}
.mapa-s-ic{color:var(--muted);flex:none}
.mapa-search input{flex:1;min-width:0;border:0!important;background:transparent;font:inherit;font-size:18px;padding:10px 4px;box-shadow:none!important;outline:none;color:#12211d}
.mapa-search:focus-within{box-shadow:0 0 0 3px color-mix(in srgb,var(--cat) 40%,transparent),0 10px 28px -10px rgba(16,40,32,.35)}
.mapa-loc{flex:none;width:46px;height:46px;min-height:46px!important;border-radius:50%;border:0!important;display:grid;place-items:center;background:var(--cat);color:#fff;cursor:pointer;padding:0}
.mapa-loc:focus-visible{outline:3px solid #12211d;outline-offset:2px}
.mapa-sug{position:absolute;left:0;right:0;top:calc(100% + 8px);margin:0;padding:6px;list-style:none;background:#fff;border-radius:18px;box-shadow:0 18px 40px -12px rgba(16,40,32,.4);max-height:50vh;overflow:auto;z-index:2}
.mapa-sug li{display:grid;gap:1px;padding:10px 12px;border-radius:12px;cursor:pointer;color:#12211d}
.mapa-sug li.act,.mapa-sug li:hover{background:#eef5f1}
.mapa-sug .sg-l{font-weight:600}
.mapa-sug .sg-s{font-size:15px;color:#566a63}
.mapa-sug .is-city .sg-l::before{content:"";display:inline-block;width:9px;height:9px;border-radius:50%;background:var(--cat);margin-right:8px;vertical-align:2px}
.mapa-sug .sg-none{color:#566a63;cursor:default}
.mapa-cats{display:flex;gap:8px;min-width:0;overflow-x:auto;scrollbar-width:none;padding:2px 2px 6px;margin:0 -12px;padding-left:12px;padding-right:12px}
.mapa-cats::-webkit-scrollbar{display:none}
.mapa-cat{flex:none;display:inline-flex;align-items:center;gap:8px;min-height:44px!important;padding:5px 14px 5px 5px!important;border-radius:999px;border:0!important;background:#fff;color:#12211d;font:inherit;font-size:16px;font-weight:600;cursor:pointer;box-shadow:0 2px 8px rgba(16,40,32,.16)}
.mapa-cap{display:inline-grid;place-items:center;width:44px;height:34px;border-radius:999px;background:linear-gradient(90deg,var(--c) 50%,color-mix(in srgb,var(--c) 18%,#fff) 50%);color:#fff}
.mapa-cap svg{margin-right:14px}
.mapa-n{font-weight:500;color:#566a63;font-variant-numeric:tabular-nums;font-size:15px}
.mapa-cat[aria-checked="true"]{background:var(--c);color:#fff}
.mapa-cat[aria-checked="true"] .mapa-n{color:#fff}
.mapa-cat[aria-checked="true"] .mapa-cap{background:linear-gradient(90deg,#fff 50%,rgba(255,255,255,.35) 50%);color:var(--c)}
.mapa-cat:focus-visible,.mapa-chip:focus-visible,.mapa-main:focus-visible,.mapa-btn:focus-visible,.mapa-grip:focus-visible{outline:3px solid #12211d;outline-offset:2px}
/* značky: kapsula */
.mapa-pin-wrap{background:none;border:0}
.mapa-pin{display:flex;width:44px;height:26px;border-radius:999px;overflow:hidden;box-shadow:0 0 0 2.5px #fff,0 4px 10px rgba(16,40,32,.35);transition:transform .15s ease;cursor:pointer}
.mapa-pin i{flex:1;display:grid;place-items:center;background:var(--c);color:#fff}
.mapa-pin em,.mapa-pin b{flex:1;display:grid;place-items:center;background:#fff;font-style:normal;font-weight:700;font-size:13px;color:var(--c)}
.mapa-pin em::after{content:"";width:7px;height:7px;border-radius:50%;background:#c3cec9}
.mapa-pin.open em::after{background:#1f9d55}
.mapa-pin:hover{transform:scale(1.12)}
.mapa-pin.sel{transform:scale(1.35);box-shadow:0 0 0 3px #fff,0 0 0 6px var(--c),0 8px 18px rgba(16,40,32,.4)}
.mapa-cl{display:grid;place-items:center;width:var(--s);height:var(--s);border-radius:50%;background:var(--c);color:#fff;font-weight:700;font-size:15px;box-shadow:0 0 0 4px color-mix(in srgb,var(--c) 30%,transparent),0 0 0 2px #fff inset,0 6px 14px rgba(16,40,32,.3);cursor:pointer;font-variant-numeric:tabular-nums}
.mapa-me{display:block;width:22px;height:22px;border-radius:50%;background:#1a73e8;border:3px solid #fff;box-shadow:0 0 0 8px rgba(26,115,232,.2),0 2px 6px rgba(0,0,0,.3)}
/* vysúvací panel */
.mapa-sheet{position:absolute;z-index:600;left:0;right:0;bottom:0;height:calc(100% - 58px);display:flex;flex-direction:column;background:#fff;color:#12211d;border-radius:22px 22px 0 0;box-shadow:0 -10px 30px -12px rgba(16,40,32,.35);transition:transform .32s cubic-bezier(.2,.8,.2,1);will-change:transform}
.mapa-sheet[data-state="peek"]{transform:translateY(calc(100% - 150px))}
.mapa-sheet[data-state="half"]{transform:translateY(45%)}
.mapa-sheet[data-state="full"]{transform:none}
.mapa-sheet.drag{transition:none}
.mapa-sheet-head{padding:4px 16px 10px;touch-action:none;cursor:grab;border-bottom:1px solid #e3ebe7}
.mapa-grip{display:block;width:100%;min-height:28px!important;border:0!important;background:none!important;padding:8px 0 6px!important;cursor:pointer}
.mapa-grip span{display:block;margin:0 auto;width:44px;height:5px;border-radius:9px;background:#c7d3ce}
.mapa-count{margin:0 0 8px;font-weight:700;font-size:18px}
.mapa-filters{display:flex;flex-wrap:wrap;gap:8px}
.mapa-ins{display:contents}
.mapa-ins[hidden]{display:none}
.mapa-odb select{font:inherit;font-size:16px;min-height:40px;max-width:100%;padding:6px 34px 6px 14px;border-radius:999px;border:1.5px solid #cfdad5;background:#fff;color:#12211d;cursor:pointer}
.mapa-odb{min-width:0;max-width:100%}
.mapa-odb[hidden],.mapa-chip[hidden]{display:none!important}
.mapa-chip{display:inline-flex;align-items:center;gap:7px;min-height:40px!important;padding:6px 14px!important;border-radius:999px;border:1.5px solid #cfdad5!important;background:#fff;color:#12211d;font:inherit;font-size:16px;font-weight:500;cursor:pointer}
.mapa-chip[aria-pressed="true"]{background:#12211d;border-color:#12211d!important;color:#fff}
.mapa-dot{width:9px;height:9px;border-radius:50%;background:#1f9d55}
.mapa-list{list-style:none;margin:0;padding:6px 10px 24px;overflow-y:auto;overscroll-behavior:contain;flex:1}
.mapa-item{border-radius:16px;padding:4px;margin:2px 0}
.mapa-item+.mapa-item{border-top:1px solid #edf2ef}
.mapa-item.sel{background:color-mix(in srgb,var(--c) 9%,#fff);border-top-color:transparent;box-shadow:inset 3px 0 0 var(--c)}
.mapa-main{display:grid;grid-template-columns:40px 1fr auto;gap:12px;align-items:start;width:100%;text-align:left;background:none!important;border:0!important;padding:10px 8px!important;min-height:0!important;color:inherit;font:inherit;cursor:pointer;border-radius:12px}
.mapa-ic{width:40px;height:40px;border-radius:12px;display:grid;place-items:center;background:color-mix(in srgb,var(--c) 14%,#fff);color:var(--c)}
.mapa-body{display:grid;gap:3px;min-width:0}
.mapa-name{font-weight:600;font-size:18px;line-height:1.25;overflow-wrap:anywhere}
.mapa-meta{display:flex;flex-wrap:wrap;gap:4px 10px;font-size:15px}
.mapa-kind{color:var(--c);font-weight:600}
.mapa-st.on{color:#13753e;font-weight:600}
.mapa-st.off{color:#a03a00}
.mapa-st.na{color:#566a63}
.mapa-addr{font-size:15px;color:#435650}
.mapa-dist{font-weight:700;font-variant-numeric:tabular-nums;white-space:nowrap;padding-top:2px}
.mapa-acts{display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding:0 8px 10px 60px}
.mapa-btn{display:inline-flex;align-items:center;min-height:40px;padding:6px 16px;border-radius:999px;border:1.5px solid #cfdad5;color:#12211d;text-decoration:none;font-weight:600;font-size:15px}
.mapa-btn.pri{background:var(--c);border-color:var(--c);color:#fff}
.mapa-hours{flex-basis:100%;font-size:15px}
.mapa-hours summary{cursor:pointer;color:#435650;padding:4px 0}
.mapa-hours pre{font:inherit;margin:4px 0 0;white-space:pre-line;color:#435650}
.mapa-empty{padding:18px 10px;color:#566a63}
.mapa-src{margin-top:12px}
@media (min-width:900px){
  .mapa{height:max(560px,calc(100dvh - 190px));width:min(1560px,calc(100vw - 64px));margin-left:calc(50% - min(780px,50vw - 32px))}
  .mapa-head,.mapa-src{max-width:none}
  .mapa-top{left:16px;top:16px;right:auto;width:400px}
  .mapa-cats{margin:0;padding:2px 0 6px;flex-wrap:wrap}
  .mapa-sheet{left:16px;right:auto;top:136px;bottom:16px;height:auto;width:400px;border-radius:20px;transform:none!important;box-shadow:0 2px 6px rgba(16,40,32,.1),0 18px 40px -16px rgba(16,40,32,.4)}
  .mapa-grip{display:none}
  .mapa-sheet-head{padding-top:14px;cursor:default}
}
@media (prefers-reduced-motion:reduce){.mapa-sheet,.mapa-pin{transition:none}}
:root[data-theme="dark"] .mapa-map:not(.vec) .leaflet-tile-pane{filter:invert(.92) hue-rotate(180deg) saturate(.5) brightness(.95)}
@media (prefers-color-scheme:dark){:root[data-theme="auto"] .mapa-map:not(.vec) .leaflet-tile-pane{filter:invert(.92) hue-rotate(180deg) saturate(.5) brightness(.95)}}
/* ---- panel mapy v2 (6. 12. 2026): na počítači stĺpec vedľa mapy, na mobile vysúvací panel; farby cez premenné ---- */
#lek-root{--p-bg:#fff;--p-ink:#0a0f1c;--p-muted:#4a5565;--p-line:#e2e7ee;--p-soft:#f2f5f8;--p-sel:#0a0f1c;--p-sel-ink:#fff;scroll-margin-top:84px}
:root[data-eff="dark"]:not([data-contrast]) #lek-root{--p-bg:#0b1016;--p-ink:#f2f5f7;--p-muted:#aeb7c4;--p-line:rgba(255,255,255,.09);--p-soft:rgba(255,255,255,.045);--p-sel:#3df5b0;--p-sel-ink:#04150e;background:#0b1016}
:root[data-contrast][data-eff="dark"] #lek-root{--p-bg:#000;--p-ink:#fff;--p-muted:#e6e6e6;--p-line:#8a8a8a;--p-soft:#111;--p-sel:#ffe600;--p-sel-ink:#000}
:root[data-contrast]:not([data-eff="dark"]) #lek-root{--p-muted:#222;--p-line:#555}
#lek-root .mapa-search,#lek-root .mapa-sug,#lek-root .mapa-sheet{background:var(--p-bg);color:var(--p-ink)}
#lek-root .mapa-search{border:1px solid var(--p-line);border-radius:14px;padding:3px 3px 3px 14px}
#lek-root .mapa-search input{color:var(--p-ink);font-size:16px;padding:9px 4px;background:transparent}
#lek-root .mapa-search input::placeholder{color:var(--p-muted)}
#lek-root .mapa-loc{width:40px;height:40px;min-height:40px!important;border-radius:11px}
#lek-root .mapa-sug{border:1px solid var(--p-line);border-radius:14px}
#lek-root .mapa-sug li{color:var(--p-ink)}
#lek-root .mapa-sug li.act,#lek-root .mapa-sug li:hover{background:var(--p-soft)}
#lek-root .mapa-sug .sg-s,#lek-root .mapa-sug .sg-none{color:var(--p-muted)}
/* kategórie */
#lek-root .mapa-cat{gap:8px;min-height:40px!important;padding:4px 12px 4px 4px!important;border-radius:12px;border:1px solid var(--p-line)!important;background:var(--p-bg);color:var(--p-ink);font-size:15px;font-weight:600;box-shadow:none}
#lek-root .mapa-cap{width:30px;height:30px;border-radius:9px;background:var(--c);color:#fff;flex:none}
#lek-root .mapa-cap svg{margin:0}
#lek-root .mapa-n{color:var(--p-muted);font-family:var(--font-mono,monospace);font-size:12px;font-weight:500}
#lek-root .mapa-cat:hover{background:var(--p-soft)}
#lek-root .mapa-cat[aria-checked="true"]{background:color-mix(in srgb,var(--c) 14%,var(--p-bg));border-color:var(--c)!important;color:var(--p-ink);box-shadow:inset 0 0 0 1px var(--c)}
#lek-root .mapa-cat[aria-checked="true"] .mapa-n{color:var(--p-ink)}
#lek-root .mapa-cat[aria-checked="true"] .mapa-cap{background:var(--c);color:#fff}
/* hlavička zoznamu */
#lek-root .mapa-sheet-head{border-bottom:1px solid var(--p-line);padding:2px 14px 10px}
#lek-root .mapa-count{font-size:15px;font-weight:600;margin:0 0 8px;color:var(--p-ink)}
#lek-root .mapa-filters{gap:6px}
#lek-root .mapa-chip{min-height:34px!important;padding:4px 12px!important;font-size:14px;border:1px solid var(--p-line)!important;background:var(--p-soft);color:var(--p-ink);border-radius:10px}
#lek-root .mapa-chip[aria-pressed="true"]{background:var(--p-sel);color:var(--p-sel-ink);border-color:var(--p-sel)!important}
#lek-root .mapa-odb select{min-height:34px;font-size:14px;border:1px solid var(--p-line);background:var(--p-soft);color:var(--p-ink);border-radius:10px;padding:4px 30px 4px 12px}
#lek-root .mapa-grip span{background:var(--p-line)}
/* zoznam: kompaktné riadky, tlačidlá len pri vybranom mieste */
#lek-root .mapa-list{padding:4px 8px 20px}
#lek-root .mapa-item{margin:0;padding:0;border-radius:12px}
#lek-root .mapa-item+.mapa-item{border-top:1px solid var(--p-line)}
#lek-root .mapa-item:hover{background:var(--p-soft)}
#lek-root .mapa-item.sel{background:color-mix(in srgb,var(--c) 12%,var(--p-bg));border-top-color:transparent;box-shadow:inset 3px 0 0 var(--c)}
#lek-root .mapa-item.sel+.mapa-item{border-top-color:transparent}
#lek-root .mapa-main{grid-template-columns:32px minmax(0,1fr) auto;gap:10px;padding:10px 8px!important}
#lek-root .mapa-ic{width:32px;height:32px;border-radius:9px;background:color-mix(in srgb,var(--c) 16%,var(--p-bg));color:var(--c)}
:root[data-eff="dark"]:not([data-contrast]) #lek-root .mapa-ic{color:color-mix(in srgb,var(--c) 50%,#fff)}
#lek-root .mapa-name{font-size:15.5px;line-height:1.3}
#lek-root .mapa-meta,#lek-root .mapa-addr{font-size:13.5px}
#lek-root .mapa-addr{color:var(--p-muted)}
#lek-root .mapa-kind{color:var(--p-muted);font-weight:500}
#lek-root .mapa-st.na{color:var(--p-muted)}
:root[data-eff="dark"]:not([data-contrast]) #lek-root .mapa-st.on{color:#3df5b0}
:root[data-eff="dark"]:not([data-contrast]) #lek-root .mapa-st.off{color:#ffb547}
#lek-root .mapa-dist{font-size:13.5px;font-family:var(--font-mono,monospace);color:var(--p-ink)}
#lek-root .mapa-acts{display:none;padding:0 8px 12px 50px;gap:6px}
#lek-root .mapa-item.sel .mapa-acts{display:flex}
#lek-root .mapa-btn{min-height:36px;padding:4px 14px;font-size:14px;border:1px solid var(--p-line);color:var(--p-ink);border-radius:10px}
#lek-root .mapa-btn.pri{background:var(--c);border-color:var(--c);color:#fff}
#lek-root .mapa-hours summary,#lek-root .mapa-hours pre,#lek-root .mapa-hours p{color:var(--p-muted);font-size:14px}
#lek-root .mapa-empty{color:var(--p-muted)}
#lek-root .mapa-cat:focus-visible,#lek-root .mapa-chip:focus-visible,#lek-root .mapa-main:focus-visible,#lek-root .mapa-btn:focus-visible,#lek-root .mapa-grip:focus-visible,#lek-root .mapa-loc:focus-visible{outline:3px solid var(--p-ink);outline-offset:2px}
/* mobil: celá výška obrazovky bez hornej a spodnej lišty, kategórie v jednom posuvnom riadku */
@media (max-width:899px){
  /* mobil (7. 12. 2026): krátka hlavička, mapa cez celú šírku medzi hornou a spodnou lištou, ovládanie len hore a dole */
  .crumbs:has(+.mapa-head){display:none}
  .mapa-head{margin:0 0 12px}
  .mapa-head .mapa-h1{font-size:clamp(24px,7vw,30px);line-height:1.1;margin:0 0 4px}
  .mapa-head .mapa-sub{font-size:15.5px;line-height:1.45;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
  #lek-root{width:auto;margin-left:calc(-1 * max(18px,env(safe-area-inset-left,0px)));margin-right:calc(-1 * max(18px,env(safe-area-inset-right,0px)));border-radius:0;height:max(440px,calc(100svh / var(--z,1) - 168px));scroll-margin-top:80px;border-top:1px solid var(--p-line);border-bottom:1px solid var(--p-line);box-shadow:none}
  #lek-root .mapa-top{top:10px;left:10px;right:10px;gap:8px}
  #lek-root .mapa-search{box-shadow:0 8px 24px -12px rgba(0,0,0,.5);padding:3px 3px 3px 14px}
  #lek-root .mapa-search input{font-size:17px;padding:8px 4px}
  #lek-root .mapa-loc{width:42px;height:42px;min-height:42px!important}
  #lek-root .mapa-cats{margin:0 -10px;padding:0 10px 4px;scroll-padding-inline:10px;gap:6px}
  #lek-root .mapa-cat{box-shadow:0 4px 14px -8px rgba(0,0,0,.45);min-height:40px!important;font-size:15px;padding:3px 12px 3px 3px!important}
  #lek-root .mapa-cap{width:38px;height:32px}
  #lek-root .mapa-cap svg{margin-right:12px}
  #lek-root .mapa-n{font-size:13.5px}
  #lek-root .mapa-sheet{border:1px solid var(--p-line);border-bottom:0;border-left:0;border-right:0;height:calc(100% - 60px);border-radius:18px 18px 0 0}
  #lek-root .mapa-sheet[data-state="peek"]{transform:translateY(calc(100% - var(--peek,118px)))}
  /* vybrané miesto: panel vyššie, bez počtu a filtrov, menšia fotka, aby bolo vidno kartu aj kúsok mapy */
  #lek-root .mapa-sheet[data-state="card"]{transform:translateY(32%)}
  #lek-root .mapa-sheet.is-sel .mapa-count,#lek-root .mapa-sheet.is-sel .mapa-filters{display:none}
  #lek-root .mapa-sheet.is-sel .mapa-ctx.is-sel{margin-bottom:2px}
  #lek-root .mapa-sheet .mc-air{height:84px}
  #lek-root .mapa-sheet-head{padding:0 14px 10px}
  #lek-root .mapa-grip{min-height:22px!important;padding:8px 0 8px!important}
  #lek-root .mapa-count{font-size:16.5px;margin:0 0 8px}
  #lek-root .mapa-filters{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin:0 -14px;padding:0 14px 2px}
  #lek-root .mapa-filters::-webkit-scrollbar{display:none}
  #lek-root .mapa-filters>*{flex:none}
  #lek-root .mapa-chip{min-height:38px!important;font-size:15px;padding:5px 12px!important;white-space:nowrap}
  #lek-root .mapa-odb select{min-height:38px;font-size:15px;max-width:70vw}
  /* prepínač Mapa/Satelit a popis zdroja vpravo nad zbaleným panelom; priblíženie prstami */
  #lek-root .leaflet-bottom{bottom:calc((var(--peek,118px) + 6px) * var(--z,1))}
  #lek-root .leaflet-control-zoom{display:none}
  #lek-root .leaflet-bottom.leaflet-right .mapa-layers{margin:0 10px 6px 0}
  #lek-root .mapa-layers button{min-height:32px;padding:3px 10px;font-size:13px}
  #lek-root .leaflet-control-attribution{font-size:10px;max-width:calc(100vw - 20px);text-align:right;line-height:1.35;border-radius:8px 0 0 0;margin:0!important}
}
#lek-root .mapa-search{box-sizing:border-box;width:100%;max-width:100%}
#lek-root .mapa-ctx{display:flex;align-items:center;gap:8px;margin:0 0 6px;font-size:15px;color:var(--p-ink)}
#lek-root .mapa-ctx svg{color:var(--cat);flex:none}
#lek-root .mapa-ctx span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
#lek-root .mapa-ctx-btn{flex:none;min-height:34px;padding:4px 10px;border-radius:10px;border:1px solid var(--p-line);background:transparent;color:var(--p-ink);font:inherit;font-size:13.5px;cursor:pointer}
#lek-root .mapa-ctx-btn:hover{border-color:var(--cat)}
#lek-root .mapa-here{display:block;width:100%;margin:2px 0 8px;min-height:40px;border-radius:10px;border:1px dashed var(--cat);background:color-mix(in srgb,var(--cat) 10%,transparent);color:var(--p-ink);font:inherit;font-size:14.5px;font-weight:600;cursor:pointer}
#lek-root .mapa-here[hidden],#lek-root .mapa-ctx[hidden]{display:none}
#lek-root .mapa-ctx.is-sel{padding:8px 10px;margin:0 0 8px;border-radius:12px;background:color-mix(in srgb,#ffb547 12%,transparent);border:1px solid color-mix(in srgb,#ffb547 45%,transparent)}
#lek-root .mapa-ctx.is-sel svg{color:#ffb547}
:root:not([data-eff="dark"]) #lek-root .mapa-ctx.is-sel svg{color:#a84b08}
/* očíslované miesta: rovnaké číslo v zozname aj na mape */
#lek-root .mapa-ic.num{background:var(--c);color:#fff;font:700 14px var(--font-mono,monospace)}
#lek-root .mapa-ic.is-sel{background:#ffb547;color:#1a1000}
#lek-root .mapa-tag-sel{align-self:start;font:600 11px var(--font-mono,monospace);letter-spacing:.06em;text-transform:uppercase;padding:3px 7px;border-radius:7px;background:#ffb547;color:#1a1000}
#lek-root .mapa-item.sel{background:color-mix(in srgb,#ffb547 12%,var(--p-bg));box-shadow:inset 3px 0 0 #ffb547}
.mapa-num{display:grid;place-items:center;width:30px;height:30px;border-radius:50%;background:var(--c);color:#fff;font:700 13.5px/1 "JetBrains Mono",ui-monospace,monospace;box-shadow:0 0 0 2.5px #fff,0 4px 10px rgba(0,0,0,.45);cursor:pointer;position:relative}
.mapa-num.open::after{content:"";position:absolute;right:-2px;top:-2px;width:10px;height:10px;border-radius:50%;background:#3df5b0;box-shadow:0 0 0 2px #05070a}
.mapa-num:hover{transform:scale(1.12)}
/* vybrané miesto: iná farba (jantárová) a pulzujúci kruh */
.mapa-pin.sel{transform:scale(1.4);box-shadow:0 0 0 3px #fff,0 0 0 7px #ffb547,0 8px 22px rgba(0,0,0,.5)!important}
.mapa-pin.sel i{background:#ffb547!important;color:#1a1000!important}
.mapa-pin.sel::before{content:"";position:absolute;inset:-12px;border-radius:999px;border:2px solid #ffb547;animation:mapaPulse 1.8s ease-out infinite;pointer-events:none}
.mapa-pin{position:relative;overflow:visible}
.mapa-pin i{border-radius:999px 0 0 999px}
.mapa-pin em,.mapa-pin b{border-radius:0 999px 999px 0}
@keyframes mapaPulse{0%{transform:scale(.8);opacity:.9}100%{transform:scale(1.6);opacity:0}}
@media (prefers-reduced-motion:reduce){.mapa-pin.sel::before{animation:none}}
:root[data-motion="off"] .mapa-pin.sel::before{animation:none}
/* karta vybraného miesta */
#lek-root .mapa-item.has-card{padding:0;margin:4px 0 10px;background:none;box-shadow:none;border-top:0}
#lek-root .mc{border-radius:16px;overflow:hidden;border:1px solid color-mix(in srgb,#ffb547 50%,var(--p-line));background:var(--p-bg);box-shadow:0 14px 34px -18px rgba(0,0,0,.6)}
#lek-root .mc-air{position:relative;height:150px;overflow:hidden;background:linear-gradient(135deg,color-mix(in srgb,var(--c) 35%,#0b1016),#0b1016)}
#lek-root .mc-tiles{position:absolute;left:50%;top:50%;width:768px;display:grid;grid-template-columns:repeat(3,256px)}
#lek-root .mc-tiles img{width:256px;height:256px;display:block}
#lek-root .mc-air::after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.15),transparent 40%,rgba(0,0,0,.35))}
#lek-root .mc-pin{position:absolute;left:50%;top:50%;width:22px;height:22px;margin:-11px 0 0 -11px;border-radius:50%;background:#ffb547;box-shadow:0 0 0 4px rgba(255,181,71,.35),0 0 0 2px #fff inset,0 4px 12px rgba(0,0,0,.5);z-index:1}
#lek-root .mc-kind,#lek-root .mc-dist{position:absolute;top:10px;z-index:1;font:600 11.5px var(--font-mono,monospace);letter-spacing:.06em;text-transform:uppercase;padding:4px 8px;border-radius:8px;background:rgba(5,7,10,.75);color:#fff}
#lek-root .mc-kind{left:10px}
#lek-root .mc-dist{right:10px;text-transform:none}
#lek-root .mc-body{padding:14px 16px 16px}
#lek-root .mc-name{margin:0 0 4px;font-size:20px;line-height:1.25;color:var(--p-ink)}
#lek-root .mc-sub{margin:0 0 4px;font-size:14px;color:var(--p-muted)}
#lek-root .mc-st{margin:2px 0 6px;font-size:15px;font-weight:600}
#lek-root .mc-st.on{color:#047857} #lek-root .mc-st.off{color:#a84b08} #lek-root .mc-st.na{color:var(--p-muted)}
:root[data-eff="dark"]:not([data-contrast]) #lek-root .mc-st.on{color:#3df5b0}
:root[data-eff="dark"]:not([data-contrast]) #lek-root .mc-st.off{color:#ffb547}
#lek-root .mc-adr{margin:0 0 12px;font-size:14.5px;color:var(--p-ink)}
#lek-root .mc-acts{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:6px}
#lek-root .mc-acts button.mapa-btn{background:transparent;font:inherit;font-size:14px;cursor:pointer}
#lek-root .mc-h{margin:14px 0 6px;font:500 11.5px var(--font-mono,monospace);letter-spacing:.1em;text-transform:uppercase;color:var(--p-muted)}
#lek-root .mc-week{width:100%;border-collapse:collapse;font-size:14px}
#lek-root .mc-week th{width:42px;text-align:left;font-weight:600;color:var(--p-muted);padding:3px 0}
#lek-root .mc-week td{padding:3px 0;color:var(--p-ink);font-variant-numeric:tabular-nums}
#lek-root .mc-week tr.today th,#lek-root .mc-week tr.today td{color:var(--p-ink);font-weight:700}
#lek-root .mc-week tr.today th::before{content:"";display:inline-block;width:6px;height:6px;border-radius:50%;background:#ffb547;margin:0 6px 1px -12px}
#lek-root .mc-duty{margin:0;padding-left:18px;font-size:14px;color:var(--p-ink)}
#lek-root .mc-odd{margin:0;font-size:14px;line-height:1.5;color:var(--p-ink)}
#lek-root .mc-note{margin:12px 0 0;font-size:13.5px;color:var(--p-muted)}
#lek-root .mc-fix{display:inline-block;margin-top:12px;font-size:13px;color:var(--p-muted)}
#lek-root .mc-dl{display:grid;grid-template-columns:minmax(110px,auto) 1fr;gap:4px 12px;margin:0 0 10px;font-size:14px}
#lek-root .mc-dl dt{color:var(--p-muted)}
#lek-root .mc-dl dd{margin:0;color:var(--p-ink);overflow-wrap:anywhere}
/* zväčšené písmo (zoom na body): mapová plocha musí mať zoom 1, inak Leaflet zle počíta stred, priblíženie a dotyky */
:root[data-fs="0"]{--z:.9} :root[data-fs="2"]{--z:1.15} :root[data-fs="3"]{--z:1.3} :root[data-fs="4"]{--z:1.5}
:root[data-contrast="high"]:not([data-fs="3"]):not([data-fs="4"]){--z:1.08}
#lek-root .mapa-map{zoom:calc(1 / var(--z,1))}
/* prepínač Mapa / Satelit */
.mapa-layers{display:flex;padding:3px;border-radius:12px;background:var(--p-bg,#fff);border:1px solid var(--p-line,#ddd);box-shadow:0 6px 18px -8px rgba(0,0,0,.5)}
.mapa-layers button{min-height:36px;padding:4px 12px;border:0;border-radius:9px;background:transparent;color:var(--p-ink,#111);font:600 14px Inter,system-ui,sans-serif;cursor:pointer}
.mapa-layers button[aria-pressed="true"]{background:var(--cat,#087a5f);color:#fff}
:root[data-eff="dark"]:not([data-contrast]) .mapa-layers button[aria-pressed="true"]{color:#04150e;background:#3df5b0}
.mapa-layers button:focus-visible{outline:3px solid var(--p-ink,#111);outline-offset:1px}
#lek-root .mapa-nh{color:var(--p-muted);font-size:12.5px}
#lek-root .mapa-start{padding:16px 10px 8px;list-style:none}
#lek-root .mapa-start .ms-h{margin:0 0 4px;font-size:18px;font-weight:700;color:var(--p-ink)}
#lek-root .mapa-start .ms-t{margin:0 0 12px;font-size:14.5px;line-height:1.5;color:var(--p-muted)}
#lek-root .mapa-start .ms-me{width:100%;justify-content:center;min-height:44px;--c:#087a5f;font-weight:600}
:root[data-eff="dark"]:not([data-contrast]) #lek-root .mapa-start .ms-me{background:#3df5b0;border-color:#3df5b0;color:#04150e}
#lek-root .mapa-start .ms-l{margin:16px 0 8px;font:500 11.5px var(--font-mono,monospace);letter-spacing:.1em;text-transform:uppercase;color:var(--p-muted)}
#lek-root .ms-mesta{display:flex;flex-wrap:wrap;gap:6px}
#lek-root .ms-more{display:inline-block;margin-top:14px;font-size:14.5px}
/* počítač: panel 380 px vľavo, mapa vpravo – nič neprekrýva mapu */
@media (min-width:900px){
  #lek-root{display:grid;grid-template-columns:380px minmax(0,1fr);grid-template-rows:auto minmax(0,1fr);height:max(560px,calc(100dvh - 110px));border:1px solid var(--p-line);background:var(--p-bg)}
  #lek-root .mapa-map{position:relative;inset:auto;grid-column:2;grid-row:1/3;min-height:0;border-left:1px solid var(--p-line)}
  #lek-root .mapa-top{position:relative;inset:auto;width:auto;grid-column:1;grid-row:1;gap:12px;padding:14px 14px 12px;z-index:700}
  #lek-root .mapa-cats{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:6px;margin:0;padding:0;overflow:visible}
  #lek-root .mapa-cat{grid-column:span 3}
  #lek-root .mapa-cat:nth-child(n+5){grid-column:span 4}
  #lek-root .mapa-cat{flex-direction:column;justify-content:center;gap:3px;padding:8px 2px 6px!important;min-height:0!important;font-size:12.5px;min-width:0}
  #lek-root .mapa-cl-t{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  #lek-root .mapa-n{font-size:11px;line-height:1}
  #lek-root .mapa-sheet{position:relative;inset:auto;top:auto!important;width:auto;height:auto;grid-column:1;grid-row:2;min-height:0;border-radius:0;box-shadow:none;border:0;border-top:1px solid var(--p-line);transform:none!important}
  #lek-root .mapa-sheet-head{padding-top:12px}
}
"""

EXTRA_CSS = """
/* doplnky štýlu pre podstránky; základ je v /style.css */
.crumbs { display: flex; flex-wrap: wrap; gap: 6px 10px; font-size: 16px; color: var(--muted); align-items: center; }
.crumbs a { color: var(--muted); text-decoration: none; }
.crumbs a:hover { color: var(--accent); }
.crumbs span[aria-hidden] { color: var(--faint); }
.page-h1 { font-size: clamp(30px, 6.6vw, 48px); line-height: 1.08; font-weight: 700; }
.page-sub { color: var(--muted); max-width: 62ch; font-size: 19px; }
.intro { display: grid; gap: 12px; }
.row-name a { color: var(--ink); text-decoration: none; }
.row-name a:hover { color: var(--accent); }
.row { cursor: default; }
.prices { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); border-bottom: 1px solid var(--line); }
.prices div { padding: 18px 24px; display: grid; gap: 6px; min-width: 0; }
.prices div + div { border-left: 1px solid var(--line); }
.prices span { font-family: var(--font-mono); font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .14em; }
.prices b { font-family: var(--font-mono); font-weight: 600; font-size: 24px; letter-spacing: -0.02em; white-space: nowrap; }
.prices b.dop { color: var(--save); text-shadow: 0 0 22px rgba(255, 150, 60, 0.35); }
.prices .you { background: color-mix(in srgb, var(--save) 8%, transparent); }
.prices .you b { font-size: 1.25em; }
.alert-card.compact { border: 2px solid var(--accent); }
.alert-card.compact .page-sub { font-size: 17px; }
.cta { display: inline-flex; align-items: center; gap: 10px; font-weight: 600; text-decoration: none; color: var(--accent); border: 1px solid var(--line-strong); border-radius: 999px; padding: 10px 18px; background: var(--surface); justify-self: start; }
.cta:hover { border-color: var(--accent); box-shadow: 0 0 22px -6px var(--glow); }
.purpose { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; font-size: 17px; }
.purpose .eyebrow { margin-right: 4px; }
.purpose a { text-decoration: none; border: 1px solid var(--line-strong); border-radius: 999px; padding: 5px 13px; color: var(--ink); background: var(--surface); }
.purpose a:hover { border-color: var(--accent); color: var(--accent); }
.alert { display: grid; gap: 6px; padding: 18px 20px 18px 22px; border-radius: var(--r); border: 1px solid var(--line); background: var(--surface); position: relative; overflow: hidden; }
.alert::before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 3px; background: var(--muted); }
.alert strong { font-family: var(--font-display); font-size: 19px; font-weight: 600; letter-spacing: -0.01em; line-height: 1.35; }
.alert p { font-size: 18px; color: var(--muted); }
.alert.warn { background: var(--save-soft); border-color: rgba(255, 178, 107, 0.25); }
.alert.warn::before { background: var(--save); box-shadow: 0 0 14px var(--save); }
.alert.warn strong { color: var(--save); }
.alert.good { background: var(--accent-soft); border-color: var(--line-strong); }
.alert.good::before { background: var(--accent); box-shadow: 0 0 14px var(--glow); }
.alert.good strong { color: var(--accent); }
.card { padding: 24px; display: grid; gap: 18px; }
.card h2 { font-size: 21px; font-weight: 600; }
.card .hint, .hint { font-size: 16px; color: var(--muted); }
.facts-dl { display: grid; grid-template-columns: minmax(0, 12em) minmax(0, 1fr); gap: 0 20px; margin: 0; }
.facts-dl dt, .facts-dl dd { padding: 12px 0; border-top: 1px solid var(--line); }
.facts-dl dt:first-of-type, .facts-dl dd:first-of-type { border-top: 0; padding-top: 0; }
.facts-dl dt { color: var(--muted); font-size: 17px; }
.facts-dl dd { margin: 0; min-width: 0; overflow-wrap: anywhere; font-weight: 500; }
.facts-dl dd small { display: block; color: var(--muted); font-size: 16px; margin-top: 4px; font-weight: 400; line-height: 1.5; }
details.io { border: 1px solid var(--line); border-radius: var(--r); padding: 14px 16px; background: var(--accent-soft); }
details.io + details.io { margin-top: -6px; }
details.io summary { cursor: pointer; font-weight: 500; color: var(--ink); line-height: 1.5; }
details.io summary .io-n { display: inline-block; margin-right: 6px; font-weight: 600; color: var(--accent); }
.io-sum { margin: 0 0 14px; line-height: 1.6; }
.io-sum strong { font-weight: 600; }
details.io p { white-space: pre-line; font-size: 17px; margin-top: 10px; color: var(--ink); line-height: 1.6; }
details.io .code { display: block; margin-top: 8px; font-family: var(--font-mono); font-size: 14px; color: var(--muted); }
.chart { width: 100%; max-width: 560px; height: auto; display: block; overflow: visible; }
.chart text { font-family: var(--font-mono); font-size: 18px; fill: var(--muted); }
@media (min-width: 641px) { .chart text { font-size: 14px; } }
.chart .grid { stroke: var(--line); stroke-width: 1; }
.chart .line { fill: none; stroke: var(--accent); stroke-width: 3; stroke-linejoin: round; stroke-linecap: round; filter: drop-shadow(0 0 6px var(--glow)); }
.chart .area { fill: var(--accent-soft); }
.chart .dot { fill: var(--bg); stroke: var(--accent); stroke-width: 2; }
.chart .dot.end { fill: var(--accent); filter: drop-shadow(0 0 6px var(--glow)); }
.chart .next { fill: none; stroke: var(--save); stroke-width: 3; stroke-dasharray: 6 6; }
.chart .dot.nx { fill: var(--save); stroke: var(--save); }
.stats3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.stats3 div { display: grid; gap: 4px; padding: 12px 14px; border: 1px solid var(--line); border-radius: 12px; min-width: 0; }
.stats3 span { font-family: var(--font-mono); color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: .12em; }
.stats3 b { font-family: var(--font-mono); font-weight: 600; font-size: 18px; overflow-wrap: anywhere; }
.glist { list-style: none; margin: 0; padding: 0; display: grid; gap: 10px; }
.glist li { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r); padding: 16px 18px; display: grid; gap: 8px; min-width: 0; }
.card .glist li { background: transparent; }
.glist h3 { font-size: 19px; font-weight: 600; }
.glist .gline { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 4px 16px; font-size: 18px; align-items: baseline; }
.glist .gline + .gline { border-top: 1px solid var(--line); padding-top: 8px; }
.glist .gline a { min-width: 0; overflow-wrap: anywhere; text-decoration: none; color: var(--ink); font-weight: 500; }
.glist .gline a:hover { color: var(--accent); }
.glist .gline .mono { white-space: nowrap; font-weight: 600; }
.lek-typ { border: 0; padding: 0; margin: 0 0 12px; display: flex; flex-wrap: wrap; gap: 8px; }
.lek-typ .chip { cursor: pointer; display: inline-flex; align-items: center; gap: 6px; }
.lek-typ .chip:has(input:checked) { background: var(--accent); color: #fff; border-color: var(--accent); }
.lek-typ input { accent-color: var(--accent); }
.glist .gline .zn { min-width: 0; overflow-wrap: anywhere; font-weight: 500; }
.glist .gline .zn .tag { margin-left: 6px; vertical-align: middle; white-space: nowrap; }
ul.plain { list-style: none; margin: 8px 0; padding: 0; display: grid; gap: 8px; }
ul.plain small { color: var(--muted); }
.lbl { display: block; font-weight: 600; margin-bottom: 8px; }
.glist .gline small { grid-column: 1 / -1; color: var(--muted); font-size: 16px; line-height: 1.5; }
.glist .gline small a { color: var(--accent); font-weight: 500; }
.glist .save { color: var(--save); font-weight: 600; font-size: 16px; }
.glist .up { color: var(--save); }
.glist .down { color: var(--accent); }
.az { display: flex; flex-wrap: wrap; gap: 8px; }
.az a { font-family: var(--font-mono); min-width: 38px; text-align: center; padding: 6px 10px; border: 1px solid var(--line-strong); border-radius: 10px; text-decoration: none; color: var(--ink); background: var(--surface); }
.az a:hover { border-color: var(--accent); color: var(--accent); box-shadow: 0 0 16px -6px var(--glow); }
.letter { display: grid; gap: 12px; scroll-margin-top: 16px; }
.letter h2 { font-size: 22px; }
.letter h2 a { color: var(--ink); text-decoration: none; }
.letter h2 a:hover { color: var(--accent); }
.cols { columns: 2 240px; column-gap: 28px; margin: 0; padding: 0; list-style: none; }
.cols li { break-inside: avoid; padding: 6px 0; border-bottom: 1px solid var(--line); }
.cols li a { text-decoration: none; color: var(--ink); }
.cols li a:hover { color: var(--accent); }
.cols small { color: var(--faint); font-family: var(--font-mono); margin-left: 6px; }
.ltable { width: 100%; border-collapse: collapse; font-size: 18px; }
.ltable th, .ltable td { text-align: left; padding: 12px 10px; border-bottom: 1px solid var(--line); vertical-align: top; }
.ltable th { font-family: var(--font-mono); font-size: 11px; text-transform: uppercase; letter-spacing: .12em; color: var(--muted); font-weight: 500; }
.ltable td.num { font-family: var(--font-mono); white-space: nowrap; color: var(--accent); font-weight: 600; }
.scroll { overflow-x: auto; }
.calc { display: grid; gap: 18px; }
.calc label { display: grid; gap: 8px; font-weight: 600; font-size: 18px; }
.calc select, .calc input { font: inherit; font-weight: 400; font-size: 19px; color: var(--ink); background: var(--raise); border: 1px solid var(--line-strong); border-radius: 12px; padding: 12px 14px; width: 100%; max-width: 460px; }
.calc select:focus-visible, .calc input:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.calc .result { padding: 18px 20px; border-radius: var(--r); background: var(--accent-soft); border: 1px solid var(--line-strong); font-size: 19px; line-height: 1.55; }
.calc .result b { font-family: var(--font-mono); color: var(--accent); font-size: 20px; }
.prose { display: grid; gap: 14px; max-width: 65ch; }
.prose h2 { font-size: 22px; font-weight: 600; margin-top: 12px; }
.prose ul { margin: 0; padding-left: 22px; display: grid; gap: 8px; }
.prose li::marker { color: var(--accent); }
@media (max-width: 640px) {
  .prices { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .prices div { padding: 12px 10px; gap: 4px; }
  .prices b { font-size: 19px; white-space: normal; }
  .prices span { font-size: 10px; letter-spacing: .08em; }
  .prices div + div { border-left: 0; border-top: 1px solid var(--line); }
  .facts-dl { grid-template-columns: 1fr; }
  .facts-dl dt { padding-bottom: 2px; }
  .facts-dl dd { border-top: 0; padding-top: 0; }
  .facts-dl dt:first-of-type { padding-top: 0; }
  .card { padding: 20px 18px; }
  .stats3 { grid-template-columns: 1fr 1fr; }
  .stats3 div:last-child { grid-column: 1 / -1; }
}
[hidden] { display: none !important; }
.mine-tools .danger { color: var(--save); border-color: var(--save); }
.mine-tools .danger.armed { background: var(--save); color: var(--bg); }
/* ročný doplatok */
.year-calc .yc-dose { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px 16px; font-weight: 600; }
.yc-input { display: inline-flex; align-items: center; border: 1px solid var(--line-strong); border-radius: 999px; overflow: hidden; background: var(--raise); }
.yc-input button { font: inherit; font-size: 20px; width: 44px; height: 42px; border: 0; background: transparent; color: var(--ink); cursor: pointer; }
.yc-input button:hover { background: var(--accent-soft); color: var(--accent); }
.yc-input input { width: 64px; height: 42px; border: 0; background: transparent; color: var(--ink); text-align: center; font-family: var(--font-mono); font-size: 20px; font-weight: 600; -moz-appearance: textfield; }
.yc-input input::-webkit-inner-spin-button, .yc-input input::-webkit-outer-spin-button { -webkit-appearance: none; margin: 0; }
.yc-out { font-size: 19px; line-height: 1.7; }
.yc-out b { font-family: var(--font-mono); font-weight: 600; }
.yc-out .big-num { color: var(--save); font-size: 22px; }
.yc-best { padding: 14px 16px; border-radius: var(--r); background: var(--accent-soft); border: 1px solid var(--line-strong); line-height: 1.6; }
.yc-best b { font-family: var(--font-mono); }
.yc-best .save { color: var(--accent); font-size: 21px; }
.purpose a.cond { border-color: rgba(255, 178, 107, .35); }
.purpose a.cond:hover { border-color: var(--save); color: var(--save); }
.stats3.big b { font-size: 26px; color: var(--accent); }
.card h2 small.mono { font-size: 14px; color: var(--faint); font-weight: 400; margin-left: 6px; }
.cond-list a { border-left: 3px solid var(--accent); }
/* lieky bez doplatku */
.filter { font: inherit; font-size: 19px; color: var(--ink); background: var(--raise); border: 1px solid var(--line-strong); border-radius: 999px; padding: 14px 20px; width: 100%; }
.filter:focus-visible { outline: none; border-color: var(--accent); box-shadow: 0 0 0 4px var(--accent-soft); }
.zero-group { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg); padding: 0 18px; }
.zero-group summary { cursor: pointer; display: flex; justify-content: space-between; gap: 12px; align-items: baseline; padding: 18px 0; font-weight: 600; font-size: 19px; list-style: none; }
.zero-group summary::-webkit-details-marker { display: none; }
.zero-group summary::before { content: "+"; font-family: var(--font-mono); color: var(--accent); margin-right: 10px; }
.zero-group[open] summary::before { content: "−"; }
.zero-group summary span { flex: 1; }
.zero-group summary small { color: var(--muted); font-weight: 400; font-size: 16px; white-space: nowrap; }
.zero-group .glist { padding-bottom: 18px; }
.zero-group .glist li { background: transparent; }
/* tracker ochranného limitu */
.tr-quarter { display: flex; align-items: center; justify-content: center; gap: 16px; font-family: var(--font-display); font-size: 20px; }
.tr-quarter button, .tr-row button, .mine-tools button, .shared-banner button, .install-card button { font: inherit; font-size: 18px; font-weight: 600; cursor: pointer; border-radius: 999px; border: 1px solid var(--line-strong); background: var(--raise); color: var(--ink); padding: 10px 18px; }
.tr-quarter button { width: 44px; height: 44px; padding: 0; font-size: 22px; }
.tr-quarter button:hover, .mine-tools button:hover { border-color: var(--accent); color: var(--accent); }
.tr-row button[type=submit], .shared-banner button, .install-card button { background: var(--accent); color: var(--accent-ink); border-color: transparent; }
.tr-row button[disabled] { opacity: .45; cursor: not-allowed; }
.tr-add { display: grid; gap: 12px; position: relative; }
.tr-add label { display: grid; gap: 6px; font-weight: 600; font-size: 17px; }
.tr-add input { font: inherit; font-weight: 400; font-size: 19px; color: var(--ink); background: var(--raise); border: 1px solid var(--line-strong); border-radius: 12px; padding: 12px 14px; min-width: 0; color-scheme: dark; }
.tr-add input:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.tr-row { display: grid; grid-template-columns: 100px minmax(0, 1fr) auto; gap: 12px; align-items: end; }
.tr-results { list-style: none; margin: 0; padding: 6px; display: grid; gap: 2px; background: var(--surface-solid); border: 1px solid var(--line-strong); border-radius: var(--r); max-height: 320px; overflow: auto; }
.tr-results button { width: 100%; text-align: left; font: inherit; color: var(--ink); background: transparent; border: 0; border-radius: 10px; padding: 10px 12px; display: grid; gap: 2px; cursor: pointer; }
.tr-results button:hover { background: var(--accent-soft); }
.tr-results small { color: var(--muted); font-size: 15px; }
.tr-none, .tr-empty { color: var(--muted); padding: 10px 12px; }
.tr-picked { font-size: 16px; color: var(--accent); min-height: 1.4em; }
.tr-more { font-size: 17px; color: var(--muted); }
.linkish { font: inherit; background: none; border: 0; padding: 0; color: var(--accent); text-decoration: underline; text-underline-offset: 3px; cursor: pointer; }
.tr-list li { grid-template-columns: minmax(0, 1fr) auto; align-items: start; gap: 12px; }
.tr-name { min-width: 0; overflow-wrap: anywhere; font-weight: 500; }
.tr-sum { display: grid; gap: 8px; padding: 18px 20px; border-radius: var(--r); background: var(--accent-soft); border: 1px solid var(--line-strong); font-size: 19px; line-height: 1.55; }
.tr-sum b { font-family: var(--font-mono); color: var(--accent); font-size: 21px; }
.tr-sum b.save { color: var(--save); }
/* Moje lieky: dávkovanie, nástroje, zdieľanie, inštalácia */
.mine-dose { grid-column: 1 / -1; display: flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; font-size: 16px; color: var(--muted); }
.mine-dose input { width: 64px; font: inherit; font-family: var(--font-mono); font-size: 17px; color: var(--ink); background: var(--raise); border: 1px solid var(--line-strong); border-radius: 8px; padding: 4px 8px; margin: 0 4px; }
.mine-year { color: var(--muted); }
.mine-tools { display: flex; flex-wrap: wrap; gap: 10px 14px; align-items: center; }
.mine-tools a { font-size: 17px; }
.mine-tools .form-msg { flex-basis: 100%; }
.shared-banner { border-color: var(--save); margin-bottom: 18px; }
.shared-banner .linkish { margin-left: 8px; }
.install-card { border-color: var(--line-strong); }
.print-only { display: none; }
@media (max-width: 560px) {
  .tr-row { grid-template-columns: 90px minmax(0, 1fr); }
  .tr-row button { grid-column: 1 / -1; }
  .stats3.big b { font-size: 20px; }
}
@media print {
  :root { --ink: #000; --muted: #333; --accent: #000; --save: #000; }
  body { background: #fff !important; color: #000; font-size: 12pt; }
  body::before, body::after, .topbar, .crumbs, footer, .mine-tools, .install-card, .mine-btn, .card:has(.alert-form),
  body:has(#moje-root) .intro, #moje-root > .mine-summary, #moje-root > ul, .shared-banner { display: none !important; }
  .card, .slip, .glist li { background: #fff !important; border-color: #bbb !important; box-shadow: none !important; }
  .wrap { max-width: none; gap: 12px; }
  .print-only { display: block; }
  .print-only, .print-only * { color: #000 !important; text-shadow: none !important; }
  table.print-only { display: table; }
  .print-head { display: grid; gap: 4px; margin-bottom: 12px; }
  .print-head b { font-size: 18pt; }
  .print-table { width: 100%; border-collapse: collapse; font-size: 10.5pt; }
  .print-table th, .print-table td { border: 1px solid #999; padding: 6px 8px; text-align: left; vertical-align: top; }
  .print-table th { background: #eee; }
  .print-note { margin-top: 14px; font-size: 10.5pt; }
}
"""


BOOKMARK = ('<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true">'
            '<path d="M6 3h12v18l-6-4.5L6 21z"/></svg>')


def pharm_button(p, alt, label="Ukázať v lekárni"):
    """Tlačidlo, ktoré na celej obrazovke ukáže lacnejšiu náhradu lekárnikovi (spracuje moje.js)."""
    return (f'<button type="button" class="pharm-btn" data-pharm data-name="{esc(alt["name"])}" data-kod="{esc(alt["kod"])}" '
            f'data-pack="{esc(alt["pack"])}" data-dop="{esc(eur(alt["dop"]))}" data-orig="{esc(p["name"])}" data-origdop="{esc(eur(p["dop"]))}">'
            f'{PHARM_IC}<span>{esc(label)}</span></button>')


PHARM_IC = ('<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
            'stroke-linejoin="round" aria-hidden="true"><rect x="6" y="2" width="12" height="20" rx="2.5"/><path d="M12 7v6M9 10h6M10 18h4"/></svg>')


def mine_button(p):
    return (f'<button type="button" class="mine-btn" data-kod="{esc(p["kod"])}" data-name="{esc(p["name"])}" '
            f'data-slug="{esc(p["slug"])}" aria-pressed="false">{BOOKMARK}<span class="mine-label">Pridať do Mojich liekov</span></button>')


def alert_form(kod=None, heading="Upozorníme vás na zmenu", compact=False):
    data_kod = f' data-kod="{esc(kod)}"' if kod else ""
    lead = ("Jeden e-mail, len keď sa doplatok tohto lieku zmení, keď má výpadok alebo keď pribudne lacnejšia náhrada. Bez reklamy."
            if compact else "Pošleme vám e-mail, len keď sa zmení doplatok vašich liekov, keď výrobca ohlási výpadok alebo keď pribudne lacnejšia alternatíva. Bez reklamy, odhlásiť sa dá jedným kliknutím.")
    return f"""
  <section class="card alert-card{' compact' if compact else ''}" id="upozornenie">
    <h2>{IC["bell"] if compact and "bell" in IC else ""}{esc(heading)}</h2>
    <p class="page-sub">{lead}</p>
    <form class="alert-form"{data_kod} novalidate>
      <div class="fields">
        <label class="hp" aria-hidden="true">Web <input name="web" tabindex="-1" autocomplete="off"></label>
        <input type="email" name="email" id="alert-email" autocomplete="email" placeholder="vas@email.sk" aria-label="E-mailová adresa" required>
        <button type="submit">Chcem upozornenia</button>
      </div>
      <label class="consent"><input type="checkbox" name="consent" id="alert-consent"> <span>Súhlasím so spracovaním e-mailu a zoznamu mojich liekov na zasielanie upozornení podľa <a href="/ochrana-sukromia/">zásad ochrany súkromia</a>.</span></label>
      <label class="consent"><input type="checkbox" name="digest"> <span>Raz mesačne mi pošlite aj krátky prehľad, čo zlacnie, zdražie a má výpadok (nepovinné).</span></label>
      <p class="form-msg" aria-live="polite"></p>
    </form>
    <p class="hint">Už dostávate upozornenia? <a href="/upozornenia/sprava/">Upraviť alebo zrušiť upozornenia</a></p>
  </section>"""


def letak_card(p):
    return f"""
  <section class="card letak-card">
    <h2>{IC["spark"]}Príbalový leták zrozumiteľne</h2>
    <p class="page-sub">Na čo sa liek používa, ako ho užívať, kedy nie a na aké vedľajšie účinky si dať pozor. Zhrnutie z oficiálneho letáka pripraví umelá inteligencia.</p>
    <div class="mine-tools"><button type="button" data-letak="{esc(p['kod'])}">Zhrnúť príbalový leták</button></div>
    <div class="letak-out" aria-live="polite" hidden></div>
    <p class="hint">Zhrnutie môže byť nepresné a nenahrádza leták ani radu lekára či lekárnika. Celé znenie nájdete v balení lieku a na <a href="{esc(sukl_url(p['kod']))}" rel="nofollow">stránke lieku v databáze ŠÚKL</a>.</p>
  </section>"""


def ai_card(p):
    from urllib.parse import quote
    qs = ["Je k tomuto lieku lacnejšia alternatíva?", "Koľko sa mi započíta do ochranného limitu?", "Kto mi ho môže predpísať?"]
    links = "".join(f'<a rel="nofollow" href="/asistent/?kod={esc(p["kod"])}&amp;q={quote(q)}">{esc(q)}</a>' for q in qs)
    return f"""
  <section class="card ai-card">
    <h2>{IC["spark"]}Opýtajte sa AI asistenta</h2>
    <nav class="cond-chips" aria-label="Otázky pre asistenta">{links}</nav>
    <p class="hint">Odpovedá umelá inteligencia z údajov tohto webu. Nenahrádza lekára ani lekárnika.</p>
  </section>"""


def extract_css():
    from build_nemocnice_pages import CSS as NM_CSS
    from build_telo import CSS as TELO_CSS
    import build_balenie, build_kviz, build_liek, build_nove_ambulancie, build_pozor, build_prehliadky, build_siroke, build_zmeny3d  # noqa: E401
    return EXTRA_CSS + NM_CSS + TELO_CSS + build_balenie.CSS + build_prehliadky.CSS + build_nove_ambulancie.CSS + build_pozor.CSS + build_liek.CSS + build_kviz.CSS + build_zmeny3d.CSS + build_siroke.CSS


PLATNOST = ""
BUILD_ISO = dt.date.today().isoformat()  # dátum zostavenia = posledná aktualizácia stránok


# Ochranný limit (§ 87a zákona č. 363/2011 Z. z.): limity 0 €, 12 € a 30 € za štvrťrok sú pevné, menia sa len hranice nulového limitu:
# dôchodok do 60 % a štvrťročný príjem do 180 % priemernej mesačnej mzdy v hospodárstve SR (ŠÚ SR) za rok, ktorý dva roky predchádza.
# Na nový rok stačí doplniť jeden riadok (priemerná mzda vychádza začiatkom marca). scripts/kontrola_zoznamov.py upozorní, keď chýba,
# a skontroluje, že tabuľka PMMZ vo functions/api/asistent.js má rovnaké čísla.
# deň poslednej úpravy textov alebo šablóny na všetkých stránkach (lastmod v mape stránok); pri väčšej úprave posunúť
STRANKY_UPRAVENE = "2026-12-30"

PMMZ = {
    2026: 1524.00,  # priemerná mzda za rok 2024
    2027: 1620.00,  # priemerná mzda za rok 2025 (ŠÚ SR 3. 3. 2026); hranice 972,00 € a 2 916,00 €
}


def limit_rok(d=None):
    """Rok, ktorého sumy limitu platia v daný deň (posledný známy, ak nový rok ešte nie je v PMMZ)."""
    y = (d or dt.date.today()).year
    return y if y in PMMZ else max(r for r in PMMZ if r <= y) if any(r <= y for r in PMMZ) else min(PMMZ)


def limit_hranice(rok):
    """(hranica mesačného dôchodku, hranica štvrťročného príjmu) ako text, napr. ("914,40", "2 743,20")."""
    m = PMMZ[rok]
    return eur(round(m * 0.6, 2))[:-2], eur(round(m * 1.8, 2))[:-2]


LIMIT_ROK = limit_rok()  # rok, pre ktorý platia sumy na stránke /ochranny-limit/ (od 1. 1. sa prepne sám)
LIM_MES, LIM_STV = limit_hranice(LIMIT_ROK)


def limit_year_note():
    """V decembri upozorní na sumy na nový rok: ak sú známe, ukáže ich; inak napíše, že ich doplníme."""
    t = dt.date.today()
    if t.month != 12 and t.year <= LIMIT_ROK:
        return ""
    ny = t.year + 1 if t.month == 12 else t.year
    if ny in PMMZ and ny != LIMIT_ROK:
        m, q = limit_hranice(ny)
        return (f'<div class="alert warn" role="status"><strong>Od 1. 1. {ny} platia nové hranice</strong><p>Nulový limit budú mať dôchodcovia '
                f'a ľudia s preukazom ŤZP s dôchodkom do <strong>{m} €</strong> mesačne a celkovým príjmom do <strong>{q} €</strong> za štvrťrok '
                f'(teraz {LIM_MES} € a {LIM_STV} €). Limity 0 €, 12 € a 30 € sa nemenia. Rozhoduje váš príjem k 1. dňu štvrťroka, '
                f'takže nové hranice platia už pre doplatky za 1. štvrťrok {ny}.</p></div>')
    if ny not in PMMZ:
        return (f'<div class="alert warn" role="status"><strong>Sumy limitu na rok {ny}</strong><p>Od 1. 1. {ny} sa hranice limitu menia, '
                f'pretože závisia od priemernej mzdy. Nižšie sú sumy na rok {LIMIT_ROK}; nové doplníme hneď, ako budú známe.</p></div>')
    return ""


def lim_l(txt):
    """Preložené stránky limitu (scripts/langs.py) majú sumy na rok 2026: nahradí ich sumami na LIMIT_ROK."""
    hu_suf = "as es es as es ös os es as es".split()[LIMIT_ROK % 10]  # maďarská prípona roka (2026-os, 2027-es)
    return (txt.replace("2026-os", f"{LIMIT_ROK}-{hu_suf}").replace("2026", str(LIMIT_ROK))
            .replace("914,40", LIM_MES).replace("2 743,20", LIM_STV))


def year_save(saving):
    """Ročná úspora s výberom počtu balení mesačne (½, 1, 2, 3). Bez JavaScriptu ostane text pre jedno balenie (ui.js prepočíta)."""
    opts = "".join(f'<label><input type="radio" name="ys" value="{v}"{" checked" if v == "1" else ""}><span>{t}</span></label>'
                   for v, t in (("0.5", "½"), ("1", "1"), ("2", "2"), ("3", "3")))
    return (f'<div class="year-save" data-save="{saving:.2f}"><fieldset class="ys-pick"><legend>Balení mesačne</legend>{opts}</fieldset>'
            f'<p aria-live="polite"><span data-ys-txt>Ak užívate jedno balenie mesačne</span>, ušetríte <strong><span data-ys>{eur(saving * 12)}</span> ročne</strong>.</p></div>')


def price_ring(p, label="platíte vy"):
    """Prstenec: akú časť ceny v lekárni doplácate (dizajn Nočný pulz). Dekorácia, čísla sú vedľa v texte."""
    if not p.get("konc") or p.get("dop") is None:
        return ""
    share = max(0, min(100, round(100 * p["dop"] / p["konc"])))
    return f'<span class="ring" style="--p:{share}" aria-hidden="true"><b>{share} %</b><small>{esc(label)}</small></span>'


def is_chronic(g):
    """Lieky na dlhodobé užívanie (tablety, kapsuly ústami; bez antiinfektív a liekov proti bolesti) – pri nich dáva zmysel ročná úspora."""
    return g["f"].startswith("p.o.") and not re.match(r"^(J|N02|M01A|A07|P)", g["a"] or "")


def share_row(p, cheapest, saving):
    """Tlačidlá Poslať rodine (navigator.share, inak WhatsApp/SMS/e-mail/kopírovať) a Vytlačiť pre lekára (ui.js)."""
    url = f"{BASE}/liek/{p['slug']}/"
    text = (f"Za {p['name']} sa dopláca {eur(p['dop'])}. {cheapest['name']} s rovnakou látkou stojí {eur(cheapest['dop'])}, "
            f"úspora {eur(saving)} na balení. Opýtaj sa lekára na zámenu:")
    return (f'<div class="share-row"><button type="button" class="btn-ghost" data-share data-text="{esc(text)}" data-url="{esc(url)}">'
            f'{IC.get("share", "")}Poslať rodine</button>'
            f'<button type="button" class="btn-ghost" data-print-doc>{IC.get("print", "")}Vytlačiť pre lekára</button></div>')


def print_doc(p, g, items, od):
    """Jedna strana A4 pre lekára: liek pacienta a lieky s rovnakou látkou, silou a balením (len pri tlači)."""
    rows = "".join(
        f'<tr{" class=me" if x["kod"] == p["kod"] else ""}><td>{esc(x["name"])}<br><small>{esc(x["pack"])} · kód ŠÚKL {esc(x["kod"])}</small></td>'
        f'<td>{esc(type_label(x["typ"]) or "")}</td><td class="n">{eur(x["dop"])}</td></tr>' for x in items[:12])
    return f"""
  <section class="print-doc" aria-hidden="true">
    <p class="pd-brand">doplatkyliekov.sk · porovnanie doplatkov pre lekára</p>
    <h2>{esc(g['s'])}, {esc(g['f'])}</h2>
    <p>Pacient užíva <strong>{esc(p['name'])}</strong> ({esc(p['pack'])}), doplatok <strong>{eur(p['dop'])}</strong> za balenie.
    Lieky v tabuľke majú rovnakú účinnú látku, silu a veľkosť balenia (ATC {esc(g['a'])}).</p>
    <table><thead><tr><th>Liek</th><th>Typ</th><th class="n">Doplatok</th></tr></thead><tbody>{rows}</tbody></table>
    <p class="pd-ask">Prosím o posúdenie, či je možná zámena za liek s nižším doplatkom.</p>
    <p class="pd-note">O zámene rozhoduje lekár alebo lekárnik. Doplatok je maximálny, lekáreň ho môže znížiť.
    Zdroj: Zoznam kategorizovaných liekov MZ SR platný od {esc(od)}. Vytlačené z {BASE}/liek/{esc(p['slug'])}/</p>
  </section>"""


def feedback_box(kod):
    """Pomohlo vám to? Anonymné áno/nie (functions/api/hodnotenie.js), raz za liek a prehliadač."""
    return (f'<section class="card feedback" data-feedback="{esc(kod)}"><p class="fb-q">Pomohla vám táto stránka?</p>'
            '<div class="fb-btns"><button type="button" class="btn-ghost" data-v="ano">Áno</button>'
            '<button type="button" class="btn-ghost" data-v="nie">Nie</button></div>'
            '<p class="fb-thanks" hidden>Ďakujeme. Ak vám niečo chýbalo, napíšte nám na <a href="mailto:kontakt@doplatkyliekov.sk">kontakt@doplatkyliekov.sk</a>.</p></section>')


def brand_of(name):
    """Obchodný názov lieku bez sily a liekovej formy: „Eliquis 5 mg filmom obalené tablety“ → „Eliquis“."""
    m = re.match(r"^(.*?)(?=\s\d|\s*\d+\s*x|$)", name or "")
    b = (m.group(1) if m else "").strip(" ,-")
    return b or (name or "").split(" ")[0]


def faq_block(qa, heading="Časté otázky"):
    """Viditeľné otázky a odpovede (.faq) + FAQPage JSON-LD s rovnakým textom. qa: [(otázka, odpoveď ako HTML)]."""
    html_ = (f'  <section class="faq-wrap"><h2>{esc(heading)}</h2><div class="faq">'
             + "".join(f"<details><summary>{esc(q)}</summary><p>{a}</p></details>" for q, a in qa) + "</div></section>")
    ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": html.unescape(re.sub(r"<[^>]+>", "", a))}} for q, a in qa]}
    return html_, ld


def drug_title(p, pk, cheapest, saving):
    """Krátky titulok do výsledkov Googlu (do ~60 znakov): názov so silou, počet kusov, doplatok, cena alebo náhrada.
    Ľudia hľadajú „<liek> cena“, „<liek> doplatok“ a „<liek> náhrada“ (Search Console, 11/2026)."""
    nm = p["name"]
    m = re.match(r"^(.*?\d[\d,.]*\s*(?:mg/ml|mg/g|IU/ml|mmol/ml|mikrogramov|mikrogramy|mcg|µg|ug|mg|ml|IU|g|%|j\.|U)(?![a-zá-ž])(?:\s*/\s*[\d,.]+\s*(?:mg|g|µg|ml|dávka|h))*)", nm)
    short = (m.group(1) if m and len(m.group(1)) >= 4 else nm).strip(" ,")
    if len(short) > 38:
        short = short[:38].rsplit(" ", 1)[0]
    cnt = re.search(r"(\d+)\s*x", pk or "")
    head = f"{short}, {cnt.group(1)} ks" if cnt and cnt.group(1) != "1" else short
    if saving > 0.005:
        tail = "náhrada bez doplatku" if (cheapest["dop"] or 0) < 0.005 else f"náhrada za {eur(cheapest['dop'])}"
        return f"{head}: doplatok {eur(p['dop'])}, {tail}"
    if p.get("konc") and (p["dop"] or 0) < 0.005:
        return f"{head}: bez doplatku, cena {eur(p['konc'])}"
    return f"{head}: doplatok {eur(p['dop'])}, cena {eur(p['konc'])}" if p.get("konc") else f"{head}: doplatok {eur(p['dop'])}"


# Podstránky sekcie Lieky (7. 12. 2026): farebná úvodná karta s 3D liekmi a hlavným číslom + navigácia v rámci skupiny.
# adresa → (dva 3D obrázky, kľúč čísla z LP_STATS, popis čísla)
SEC_ART = {
    "/bez-doplatku/": (("tablet-A", "capsule-C"), "zero", "liekov bez doplatku"),
    "/choroby/": (("pen-C", "inhaler-R"), "cond", "ochorení a oblastí"),
    "/lieky/": (("vial-J", "drops-B"), "subst", "účinných látok"),
    "/skupiny/": (("other-G", "capsule-A"), "n", "hradených liekov"),
    "/zmeny/": (("other-A", "tablet-R"), "zm", "zlacnie ↓ · zdražie ↑"),
    "/vypadky/": (("other-D", "bottle-R"), "vyp", "liekov s výpadkom"),
    "/upozornenia-sukl/": (("vial-S", "eye-S"), "oz", "za posledné 3 mesiace"),
    "/ochranny-limit/": (("other-A", "tablet-A"), "", ""),
    "/liek-na-vynimku/": (("capsule-L", "vial-B"), "", ""),
    "/vyhody-poistovni/": (("capsule-A", "pen-A"), "vyh", "príspevok na doplatky"),
    "/pomocky/": (("other-M", "patch-G"), "zp", "pomôcok v zozname"),
    "/dieteticke-potraviny/": (("bottle-N", "sachet-N"), "dp", "potravín v zozname"),
    "/upozornenia/sprava/": (("other-V", "patch-G"), "", ""),
}
SEC_ART.update({
    "/nemocnice/": (None, "", ""), "/dostupnost-lekarov/": (None, "", ""), "/cakacie-lehoty/": (None, "", ""),
    "/kto-je-moj-lekar/": (("other-V", "pen-G"), "", ""), "/kupele/": (("drops-R", "bottle-B"), "", ""),
    "/zubar/": (None, "", ""),
    "/kvalita-nemocnic/": (None, "", ""),
    "/ockovanie/": (("vial-B", "pen-G"), "", ""),
    "/prehliadky/": (None, "", ""), "/nove-ambulancie/": (None, "", ""), "/vyhodnejsie-balenie/": (None, "", ""), "/pozor-z-letaka/": (None, "", ""),
})
HOSP_MENU = ("Nemocnice a lekári", [("/nemocnice/", "Nemocnice", "", "hosp", ""), ("/dostupnost-lekarov/", "Dostupnosť lekárov", "", "steth", ""),
                                    ("/cakacie-lehoty/", "Čakanie na operáciu", "", "clock", ""), ("/kvalita-nemocnic/", "Kvalita nemocníc", "", "grid", ""), ("/kto-je-moj-lekar/", "Obvodný lekár", "", "home", ""),
                                    ("/zubar/", "Zubár", "", "tooth", ""), ("/ockovanie/", "Očkovanie", "", "aid", ""), ("/prehliadky/", "Prehliadky podľa veku", "", "shield", ""), ("/nove-ambulancie/", "Nové ambulancie", "", "steth", ""), ("/kupele/", "Kúpele", "", "drop", ""), ("/lekarne/?typ=nemocnice", "Nemocnice na mape", "", "map", "")])
SEC_ART.update({"/asistent/": (("sachet-V", "capsule-N"), "", ""), "/kvalita-nemocnic/": (("other-V", "vial-G"), "", ""),
                "/prehliadky/": (("bottle-L", "other-A"), "", ""), "/pozor-z-letaka/": (("tablet-V", "bottle-P"), "", "")})
# Stránky mimo sekcií Lieky a Nemocnice (30. 12. 2026): rovnaká úvodná karta, užšia kvôli čítaniu.
# adresa → (dva 3D obrázky, farba g1 – g4, skupina navigácie z WEB_MENU alebo None)
WEB_MENU = {
    "cisla": ("Čísla a články", [("/index-doplatkov/", "Index doplatkov", "trend"), ("/statistiky/", "Štatistiky", "grid"), ("/clanky/", "Články", "tag")]),
    "tlac": ("Na stiahnutie", [("/pre-lekarov/", "Ťahák pre ambulancie", "steth"), ("/na-vytlacenie/", "Plagát a letáky", "tag"),
                               ("/vlozit/", "Kalkulačka na váš web", "grid"), ("/data/", "Dáta pre novinárov", "box")]),
    "web": ("O webe", [("/o-nas/", "O nás", "heart"), ("/ako-pocitame/", "Ako počítame", "grid"), ("/kontakt/", "Kontakt", "bell"), ("/podnet/", "Podnet", "spark"),
                       ("/ochrana-sukromia/", "Súkromie", "shield"), ("/podmienky-pouzivania/", "Podmienky", "tag"), ("/pristupnost/", "Prístupnosť", "aid")]),
}
WEB_ART = {
    "/index-doplatkov/": (("other-A", "capsule-A"), 1, "cisla"), "/statistiky/": (("tablet-C", "bottle-J"), 1, "cisla"), "/clanky/": (("sachet-J", "tablet-J"), 1, "cisla"),
    "/pre-lekarov/": (("other-V", "vial-B"), 4, "tlac"), "/na-vytlacenie/": (("other-G", "tablet-G"), 4, "tlac"), "/vlozit/": (("other-M", "capsule-M"), 4, "tlac"), "/data/": (("bottle-N", "capsule-N"), 4, "tlac"),
    "/o-nas/": (("capsule-A", "tablet-A"), 1, "web"), "/ako-pocitame/": (("other-D", "tablet-D"), 1, "web"), "/kontakt/": (("inhaler-R", "drops-R"), 1, "web"), "/podnet/": (("bottle-R", "capsule-R"), 1, "web"),
    "/ochrana-sukromia/": (("vial-C", "tablet-C"), 1, "web"), "/podmienky-pouzivania/": (("sachet-A", "tablet-A"), 1, "web"), "/pristupnost/": (("eye-S", "bottle-B"), 1, "web"),
    "/moje-lieky/": (("bottle-A", "tablet-R"), 1, None), "/upozornenia/": (("other-V", "patch-G"), 3, None), "/404": (("capsule-C", "tablet-N"), 2, None),
    "/co-sa-meni-od-1-januara": (("other-A", "tablet-R"), 2, None),
    "/hu/": (("capsule-A", "tablet-A"), 1, None), "/uk/": (("capsule-A", "tablet-A"), 1, None),
}
SEC_ALIAS = {"/skupina/": "/skupiny/", "/nemocnica/": "/nemocnice/"}
CUR_ATTR = ' aria-current="page"'
COND_ART = {"cukrovka": "/img3d/pen-A.webp", "astma-chochp": "/img3d/inhaler-R.webp", "alergia": "/img3d/nasal-R.webp", "glaukom": "/img3d/eye-S.webp",
            "riedenie-krvi": "/img3d/vial-B.webp", "bolest-zapal": "/img3d/tube-D.webp", "osteoporoza": "/img3d/tablet-M.webp", "migrena": "/img3d/capsule-N.webp",
            "zaludok-reflux": "/img3d/sachet-A.webp", "stitna-zlaza": "/img3d/tablet-H.webp", "spanok": "/img3d/drops-N.webp", "dna": "/img3d/capsule-M.webp"}


def art3d(letter, kinds=("tablet", "capsule", "vial", "bottle", "pen", "sachet")):
    for k in kinds:
        if (SITE / "img3d" / f"{k}-{letter}.webp").exists() or (ROOT / "site" / "img3d" / f"{k}-{letter}.webp").exists():
            return f"/img3d/{k}-{letter}.webp"
    return "/img3d/tablet-A.webp"


FILTER_JS = """<script>
(function () {
  var inp = document.querySelector('input[data-filter]');
  function otvor() { var d = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1))); if (d && d.tagName === 'DETAILS') { d.open = true; d.scrollIntoView(); } }
  window.addEventListener('hashchange', otvor); otvor();
  document.addEventListener('click', function (e) { var a = e.target.closest('a[href^="#"]'); if (a && a.hash === location.hash) otvor(); });
  if (!inp) return;
  function n(s) { return s.normalize('NFD').replace(/[\\u0300-\\u036f]/g, '').toLowerCase(); }
  inp.addEventListener('input', function () {
    var q = n(inp.value.trim());
    document.querySelectorAll('.zero-group').forEach(function (d) {
      var any = false;
      d.querySelectorAll('li').forEach(function (li) { var ok = !q || n(li.textContent).indexOf(q) >= 0; li.hidden = !ok; any = any || ok; });
      d.hidden = !any; if (q) d.open = any;
    });
  });
})();
</script>"""


def zvysok(rows, n=10):
    """Dlhý zoznam: prvých n riadkov, ostatné po ťuknutí (v HTML sú všetky)."""
    if len(rows) <= n + 3:
        return f'<ul class="glist">{"".join(rows)}</ul>'
    return (f'<ul class="glist">{"".join(rows[:n])}</ul><details class="zvysok"><summary>Zobraziť ďalších {len(rows) - n}</summary>'
            f'<ul class="glist">{"".join(rows[n:])}</ul></details>')


def web_hero(path, body):
    """Úvodná karta pre ostatné stránky (WEB_ART); stránky lieku, látky a kvízu majú vlastný úvod."""
    key = next((k for k in WEB_ART if path.startswith(k)), None)
    m = re.search(r'<section class="intro( no-print)?">(.*?)</section>', body, re.S)
    if not key or not m or "page-h1" not in m.group(2):
        return body
    imgs, gi, menu = WEB_ART[key]
    art = "".join(f'<img src="/img3d/{x}.webp" alt="" width="{w}" height="{h}" decoding="async">' for x, w, h in zip(imgs, (240, 180), (180, 135)))
    nav = ""
    if menu:
        nazov, items = WEB_MENU[menu]
        nav = (f'<nav class="sec-nav g{gi}{m.group(1) or ""}" aria-label="{esc(nazov)}">'
               + "".join(f'<a href="{h}"{CUR_ATTR if h == path else ""}>{IC[ic]}<span>{esc(t)}</span></a>' for h, t, ic in items) + "</nav>")
    hero = f'<section class="intro sec-hero sub web g{gi}{m.group(1) or ""}"><div class="sh-tx">{m.group(2)}</div><div class="sh-art" aria-hidden="true">{art}</div></section>{nav}'
    return body[:m.start()] + hero + body[m.end():]


def sec_hero(path, body):
    key = next((k for k in sorted(SEC_ART, key=len, reverse=True) if path.startswith(k)), None)
    if not key:
        key = next((v for a, v in SEC_ALIAS.items() if path.startswith(a)), None)
    if not key:
        return web_hero(path, body)
    if '<section class="intro">' not in body:
        return body
    groups = LIEKY_MENU + [HOSP_MENU]
    gi, item = next(((gi, it) for gi, (_, its) in enumerate(groups) for it in its if it[0] == key), (0, None))
    if not item:
        return body
    imgs, skey, slabel = SEC_ART[key]
    top = path == key
    i = body.index('<section class="intro">')
    j = body.index("</section>", i)
    inner = body[i + len('<section class="intro">'):j]
    custom = ""
    if "<!--art-->" in inner:  # vlastný obrázok stránky (mapa, letecký pohľad, ukazovatele)
        a, b = inner.index("<!--art-->"), inner.index("<!--/art-->")
        custom, inner = inner[a + 10:b], inner[:a] + inner[b + 11:]
    if custom:
        art = f'<div class="sh-art custom" aria-hidden="true">{custom}</div>'
    elif imgs:
        val = lp_stats().get("b", {}).get(skey, "") if (skey and top) else ""
        stat = f'<div class="sh-stat"><b>{esc(val)}</b><span>{esc(slabel)}</span></div>' if val else ""
        art = (f'<div class="sh-art" aria-hidden="true"><span class="sh-ic">{IC[item[3]]}</span>'
               f'<img src="/img3d/{imgs[0]}.webp" alt="" width="240" height="180" decoding="async">'
               f'<img src="/img3d/{imgs[1]}.webp" alt="" width="180" height="135" decoding="async" loading="lazy">{stat}</div>')
    else:
        art = f'<div class="sh-art" aria-hidden="true"><span class="sh-ic">{IC[item[3]]}</span></div>'
    g, items = groups[gi]
    chips = "".join(f'<a href="{h}"{CUR_ATTR if h == key else ""}>{IC[ic]}<span>{esc(t)}</span></a>'
                    for h, t, d, ic, k in items if h != "/")
    more = ('<button type="button" class="sec-more" data-open="lieky" aria-haspopup="dialog" aria-controls="lieky">Všetko o liekoch</button>'
            if gi < len(LIEKY_MENU) else "")
    nav = f'<nav class="sec-nav g{gi + 1}" aria-label="{esc(g)}">{chips}{more}</nav>'
    hero = f'<section class="intro sec-hero g{gi + 1}{" sub" if not top else ""}{" has-custom" if custom else ""}"><div class="sh-tx">{inner}</div>{art}</section>{nav}'
    return body[:i] + hero + body[j + len("</section>"):]


def page(title, description, path, body, jsonld=None, script="", og=None, alts=None, hreflang=True):
    og_url = BASE + (og or "/og/default.jpg")
    url = BASE + path
    ld = f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>' if jsonld else ""
    body = rozdel(sec_hero(path, body))
    return f"""<!doctype html>
<html lang="sk">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(url)}">
{hreflang_links(alts) if alts and hreflang else ""}
<meta property="og:url" content="{esc(url)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:type" content="website">
<meta property="og:image" content="{esc(og_url)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:locale" content="sk_SK">
<meta property="og:site_name" content="doplatkyliekov.sk">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{ICON}">
{PREFS_HEAD}
{FONTS}
<link rel="stylesheet" href="/style.css">
<link rel="stylesheet" href="/assets/pages.css">
{ld}
</head>
<body>
{site_header(path)}
<div class="wrap">
<main id="obsah">
{body}
</main>
  {podnet_pas(path)}
  {site_footer(esc(PLATNOST), alts)}
</div>
{bottom_nav(path)}
{site_panels(path)}
<script src="/ui.js" defer></script>
<script src="/moje.js" defer></script>
{script}
</body>
</html>
"""


def crumbs(items):
    parts = []
    for i, (lbl, href) in enumerate(items):
        if i:
            parts.append('<span aria-hidden="true">›</span>')
        parts.append(f'<a href="{esc(href)}">{esc(lbl)}</a>' if href else f"<span>{esc(lbl)}</span>")
    return f'  <nav class="crumbs" aria-label="Navigácia">{"".join(parts)}</nav>'


def breadcrumb_ld(items):
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": lbl, **({"item": BASE + href} if href else {})}
            for i, (lbl, href) in enumerate(items)
        ],
    }


NOTES = """
  <section class="notes">
    <div class="note">
      <h3>Ako vymeniť liek</h3>
      <p>Opýtajte sa lekárnika na lacnejšiu alternatívu. Môže vám ju vydať, ak lekár na recepte nevyznačil, že liek sa nesmie zamieňať. Pri pochybnostiach sa poraďte s lekárom.</p>
    </div>
    <div class="note">
      <h3>Čo znamená doplatok</h3>
      <p>Je to maximálna suma, ktorú zaplatíte v lekárni. Zvyšok konečnej ceny hradí zdravotná poisťovňa. Lekáreň vám môže dať zľavu, takže zaplatíte aj menej.</p>
    </div>
  </section>"""


ASSET_VER = {}  # verzie štýlov a skriptov podľa obsahu, aby prehliadač ani aplikácia nepoužili starú verziu


MINIFY = ("style.css", "assets/pages.css", "hladaj.js", "ceny.js", "ui.js", "moje.js", "limit.js", "sprava.js", "asistent.js", "foto.js", "moje2.js", "sync.js", "qr.js", "lekarne.js", "pomocky.js", "obvod.js", "telo.js", "videa.js", "scena.js", "liek.js", "kviz.js", "zmeny.js")


def minify_assets():
    """Zmenší štýly a skripty v site/ priamo na mieste – len pri nasadení na Cloudflare (CF_PAGES).
    Lokálne --minify PREPÍŠE zdrojové súbory v gite; potom ich treba vrátiť: git checkout -- site/*.js site/style.css"""
    import os
    if not (os.environ.get("CF_PAGES") or "--minify" in sys.argv):
        return
    try:
        import rcssmin
        import rjsmin
    except ImportError:
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--user", "rcssmin==1.2.1", "rjsmin==1.2.4"], timeout=180, check=False)
        importlib.invalidate_caches()
        import site as _site
        sys.path.append(_site.getusersitepackages())
        try:
            rcssmin = importlib.import_module("rcssmin")
            rjsmin = importlib.import_module("rjsmin")
        except ImportError:
            print("Minifikácia vynechaná (chýba rcssmin/rjsmin).")
            return
    before = after = 0
    for name in MINIFY:
        f = SITE / name
        if not f.exists():
            continue
        src = f.read_text(encoding="utf-8")
        out = rcssmin.cssmin(src) if name.endswith(".css") else rjsmin.jsmin(src)
        before += len(src.encode()); after += len(out.encode())
        f.write_text(out, encoding="utf-8")
    print(f"Minifikácia: {before // 1024} kB → {after // 1024} kB")


def inline_home_css():
    """Úvodné stránky dostanú hlavný štýl priamo do HTML – prvé vykreslenie nečaká na ďalší súbor."""
    css = (SITE / "style.css").read_text(encoding="utf-8").replace("</style", "<\\/style")
    link = f'<link rel="stylesheet" href="/style.css?v={ASSET_VER["/style.css"]}">'
    for f in (SITE / "index.html", SITE / "hu" / "index.html", SITE / "uk" / "index.html"):
        if f.exists():
            t = f.read_text(encoding="utf-8")
            assert link in t, f"{f}: chýba odkaz na style.css"
            f.write_text(t.replace(link, "<style>" + css + "</style>"), encoding="utf-8")


def compute_versions():
    import hashlib
    for name in ("style.css", "assets/pages.css", "hladaj.js", "ceny.js", "ui.js", "moje.js", "limit.js", "sprava.js", "asistent.js", "foto.js", "moje2.js", "sync.js", "qr.js", "lekarne.js", "pomocky.js", "obvod.js", "telo.js", "videa.js", "scena.js", "liek.js", "kviz.js", "zmeny.js"):
        f = SITE / name
        if f.exists():
            ASSET_VER["/" + name] = hashlib.sha1(f.read_bytes()).hexdigest()[:10]


APPKA = "https://play.google.com/store/apps/details?id=sk.doplatkyliekov.app"
SIPKA = _svg('<path d="M12 4v11M7 10.5l5 5 5-5M5 20h14"/>')


def appka_html():
    """Pozvánka na mobilnú appku na úvode. Obrazovky sú skutočné, názvy liekov sú na nich rozmazané. Po schválení v App Store doplniť aj iPhone."""
    return f"""<section class="section appka" id="appka">
    <div class="appka-text">
      <p class="eyebrow">Novinka</p>
      <h2>Doplatky liekov aj v mobile</h2>
      <p>Odfotíte krabičku alebo recept a uvidíte doplatok aj lacnejší liek s rovnakou látkou. Nájdete lekára, lekáreň či nemocnicu v okolí a vypočítate si, či vám má poisťovňa niečo vrátiť.</p>
      <p class="appka-znaky"><span>Zadarmo</span><span>Bez reklám</span><span>Bez registrácie</span></p>
      <a class="appka-btn" href="{APPKA}" target="_blank" rel="noopener">{SIPKA}Stiahnuť v Google Play</a>
      <small>Zatiaľ pre telefóny s Androidom.</small>
    </div>
    <div class="appka-tel" aria-hidden="true"><img src="/img3d/appka-lekari.webp" alt="" width="480" height="1091" loading="lazy"><img src="/img3d/appka-domov.webp" alt="" width="480" height="1091" loading="lazy"></div>
  </section>"""


def videa_html():
    """Krátke videá na úvode (slovensky). Zoznam a súbory dopĺňa mestovcislach/socialne/kreslene/na_web.py, čas zobrazenia stráži videa.js."""
    f = ROOT / "data" / "videa.json"
    videa = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    if not videa:
        return ""
    karty = "".join(
        f'<button type="button" hidden data-od="{esc(v["od"])}" data-video="/videa/{esc(v["id"])}.mp4" data-nazov="{esc(v["nazov"])}" aria-label="Prehrať video: {esc(v["nazov"])}">'
        f'<span class="obal"><img alt="" width="540" height="960" data-src="/videa/{esc(v["id"])}.jpg"><span class="hraj"><svg width="24" height="24" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 4.5v15l12-7.5z"/></svg></span>'
        f'<span class="cas">{v["dlzka"] // 60}:{v["dlzka"] % 60:02d}</span></span><b>{esc(v["nazov"])}</b></button>' for v in videa)
    return f"""<section class="section" id="videa" hidden>
    <div>
      <p class="eyebrow">Krátke videá</p>
      <h2>Lieky za minútu</h2>
    </div>
    <div class="videa-pas">{karty}</div>
    <dialog class="video-okno" id="video-okno"><button type="button" aria-label="Zavrieť video"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg></button><p role="status"></p><video controls playsinline preload="none"><track kind="captions" srclang="sk" label="Slovenčina"></video></dialog>
    <script src="/videa.js" defer></script>
  </section>"""


def versioned(html_text):
    for url, v in ASSET_VER.items():
        attr = "href" if url.endswith(".css") else "src"
        html_text = html_text.replace(f'{attr}="{url}"', f'{attr}="{url}?v={v}"')
    return html_text


def write(path, content):
    content = versioned(content)
    out = SITE / path.strip("/")
    if path.endswith("/"):
        out.mkdir(parents=True, exist_ok=True)
        out = out / "index.html"
    else:
        out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8")


# ---------- graf histórie ----------

def history_chart(points, next_point=None, unit=" €", aria="Vývoj doplatku", zero=True):
    """points: [(iso, hodnota)], next_point: (iso, hodnota) alebo None. Vráti inline SVG."""
    if len(points) < 2:
        return ""
    allp = points + ([next_point] if next_point else [])
    W, H, L, R, T, B = 400, 200, 54, 14, 14, 34  # malé súradnice = čitateľné popisy aj na mobile
    n = len(allp)
    vmax = max(v for _, v in allp)
    raw = max(1.0, vmax * 1.1) / 4  # 4 dieliky s okrúhlymi hodnotami
    mag = 10 ** math.floor(math.log10(raw))
    tick = next(m * mag for m in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10) if m * mag >= raw)
    top = tick * 4

    def x(i):
        return L + (W - L - R) * (i / (n - 1))

    def y(v):
        return T + (H - T - B) * (1 - v / top)

    parts = [f'<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-label="{esc(aria)}">']
    ticks = 4
    for k in range(ticks + 1):
        v = top * k / ticks
        yy = y(v)
        parts.append(f'<line class="grid" x1="{L}" x2="{W - R}" y1="{yy:.1f}" y2="{yy:.1f}"/>')
        lbl = f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")
        if v >= 1000:
            lbl = f"{v:,.0f}".replace(",", " ")
        parts.append(f'<text x="{L - 6}" y="{yy + 5:.1f}" text-anchor="end">{lbl}{unit}</text>')
    xs = [x(i) for i in range(len(points))]
    ys = [y(v) for _, v in points]
    line = " ".join(f"{a:.1f},{b:.1f}" for a, b in zip(xs, ys))
    area = f"{xs[0]:.1f},{y(0):.1f} " + line + f" {xs[-1]:.1f},{y(0):.1f}"
    parts.append(f'<polygon class="area" points="{area}"/>')
    parts.append(f'<polyline class="line" points="{line}"/>')
    # popisy osi x: prvý, posledný a každý január
    min_gap = (W - L - R) * 0.2  # popisy januárov nesmú zasahovať do prvého a posledného
    for i, (iso, _) in enumerate(allp):
        yr, mo = int(iso[:4]), int(iso[5:7])
        edge = i == 0 or i == n - 1
        if edge or (mo == 1 and x(i) - x(0) >= min_gap and x(n - 1) - x(i) >= min_gap):
            anchor = "start" if i == 0 else "end" if i == n - 1 else "middle"
            parts.append(f'<text x="{x(i):.1f}" y="{H - 6}" text-anchor="{anchor}">{MESIACE[mo - 1]} {yr}</text>')
    for i, (a, b) in enumerate(zip(xs, ys)):
        if i == len(xs) - 1:
            parts.append(f'<circle class="dot end" cx="{a:.1f}" cy="{b:.1f}" r="4.5"/>')
    if next_point:
        nx, ny = x(n - 1), y(next_point[1])
        parts.append(f'<polyline class="next" points="{xs[-1]:.1f},{ys[-1]:.1f} {nx:.1f},{ny:.1f}"/>')
        parts.append(f'<circle class="dot nx" cx="{nx:.1f}" cy="{ny:.1f}" r="4.5"/>')
    parts.append("</svg>")
    return "".join(parts)


# ---------- generovanie ----------

MESIACE_SLUG = ["januar", "februar", "marec", "april", "maj", "jun", "jul", "august", "september", "oktober", "november", "december"]


def build():
    global PLATNOST
    full = load("full.json")
    if full is None:  # záložný režim: len základné dáta
        lean = json.loads((SITE / "data.json").read_text(encoding="utf-8"))
        full = {"platnost": lean["platnost"], "platnostIso": lean.get("platnostIso"), "groups": [
            {"a": g["a"], "s": g["s"], "f": g["f"], "i": [
                {"kod": i[0], "name": i[1], "pack": i[2], "konc": i[3], "uzp": i[4], "dop": i[5], "typ": i[6]}
                for i in g["i"]]} for g in lean["groups"]]}
    ref = load("ref.json", {}) or {}
    pil_map = load("pil_map.json", {}) or {}
    nxt = load("next.json")
    vyp_all = load("vypadky.json", {}) or {}
    vyp = vyp_all.get("lieky", {})
    # staré hlásenia bez obnovenia dodávok považujeme za neaktuálne (držitelia často obnovenie nenahlásia)
    cutoff = (dt.date.today() - dt.timedelta(days=730)).isoformat()
    vyp = {k: v for k, v in vyp.items() if v.get("od", "") >= cutoff}
    PLATNOST = full.get("platnost", "")
    cur_iso = full.get("platnostIso") or ""
    lastmod = cur_iso or None
    groups = full["groups"]
    atc_names = ref.get("atc", {})
    drz_names = ref.get("drz", {})
    staty = ref.get("staty", {})
    odb = ref.get("odbornosti", {})
    io_texts = ref.get("io", {})
    io_kod = ref.get("io_kod", {})

    # história cien
    hist_files = sorted((DATA / "history").glob("*.json")) if (DATA / "history").exists() else []
    history = []  # [(iso, {kod: [konc, uzp, dop]})]
    for f in hist_files:
        history.append((f.stem + "-01", json.loads(f.read_text(encoding="utf-8"))))
    history = [h for h in history if not cur_iso or h[0] <= cur_iso]

    if load("full.json") is not None:  # ľahké dáta pre vyhľadávač, Moje lieky a tracker limitu
        (SITE / "data.json").write_text(json.dumps({"platnost": full.get("platnost"), "platnostIso": full.get("platnostIso"),
                                                    "groups": lean_groups(groups)}, ensure_ascii=False, separators=(",", ":")),
                                        encoding="utf-8")
    for d in GENERATED:
        shutil.rmtree(SITE / d, ignore_errors=True)
    (SITE / "assets").mkdir(parents=True)
    (SITE / "assets" / "pages.css").write_text(extract_css(), encoding="utf-8")
    minify_assets()
    compute_versions()

    # produkty, látky, skupiny
    by_subst = defaultdict(list)
    products = []
    used = set()
    for g in groups:
        for p in g["i"]:
            slug = product_slug(p["name"], p["kod"])
            base, n = slug, 2
            while slug in used:
                slug = f"{base}-{n}"
                n += 1
            used.add(slug)
            p["slug"] = slug
            products.append((g, p))
        by_subst[g["s"]].append(g)
    by_kod = {p["kod"]: (g, p) for g, p in products}
    drug_titles = set()  # aby dva lieky nemali vo výsledkoch Googlu rovnaký titulok
    # oznamy ŠÚKL: stiahnutia z trhu a bezpečnostné oznamy (scripts/build_sukl.py → data/sukl_oznamy.json)
    import build_oznamy
    sukl_oz = load("sukl_oznamy.json", {}) or {}
    oz_recalls, oz_dhpc = build_oznamy.match(sukl_oz, products)

    subst_slug = {}
    for s in by_subst:
        sl = slugify(s, 80) or "latka"
        while sl in subst_slug.values():
            sl += "-x"
        subst_slug[s] = sl

    # register ŠÚKL: spôsob výdaja pre naše lieky a nehradené registrované lieky pre vyhľadávanie (/neh.json)
    reg = load("register.json", {}) or {}
    reg_vydaj = reg.get("vydaj", {})
    if reg.get("neh"):
        atc_slug = {}
        for g in groups:
            atc_slug.setdefault(g["a"], subst_slug.get(g["s"]))
        (SITE / "neh.json").write_text(json.dumps(
            {"d": reg.get("datum", ""), "i": [[n, v, l, atc_slug.get(a) or atc_slug.get(a[:5]) or ""] for n, v, l, a in reg["neh"]]},
            ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    def atc_chain(code):
        """[(kód, názov)] pre ATC úroveň 1 a 2, ktoré máme v číselníku."""
        out = []
        for k in (code[:1], code[:3]):
            if k in atc_names:
                out.append((k, atc_names[k]))
        return out

    urls = [("/", "1.0"), ("/lieky/", "0.6"), ("/skupiny/", "0.6"), ("/zmeny/", "0.7"),
            ("/vypadky/", "0.7"), ("/ochranny-limit/", "0.7")]

    def sorted_items(g):
        return sorted([x for x in g["i"] if x["dop"] is not None], key=lambda x: (x["dop"], norm(x["name"])))

    def next_change(p):
        if not nxt:
            return None
        np_ = nxt["prices"].get(p["kod"])
        if np_ is None:
            return {"gone": True}
        return {"gone": False, "konc": np_[0], "uzp": np_[1], "dop": np_[2],
                "diff": None if (np_[2] is None or p["dop"] is None) else round(np_[2] - p["dop"], 2)}

    def io_gist(t):
        """Prvá veta podmienky úhrady ako krátky názov (celý text je po rozbalení)."""
        t = re.sub(r"\s+", " ", t or "").strip()
        t = re.sub(r"^Hraden(?:ú liečbu môže|á liečba sa môže) indikovať:?\s*(?:(?:[a-z]\)|\d+\.)\s*)?", "", t, flags=re.I)
        m = re.match(r"(.{20,160}?[^\d\s][.;])\s", t)
        g_ = m.group(1)[:-1] if m else t[:140]
        if not m and len(t) > 140:
            g_ = g_.rsplit(" ", 1)[0] + "…"
        return g_[:1].upper() + g_[1:]

    def io_alt_note(p, items, cheapest, saving):
        """Platia rovnaké podmienky úhrady aj pre lacnejšiu náhradu?"""
        if not cheapest or saving <= 0.005:
            return ""
        a, b = io_kod.get(p["kod"], []), io_kod.get(cheapest["kod"], [])
        nm = esc(cheapest["name"])
        if sorted(a) == sorted(b) and (p.get("io", "") == cheapest.get("io", "")):
            return f" <strong>Pre lacnejšiu náhradu {nm} platia rovnaké podmienky úhrady.</strong>"
        return (f" <strong>Lacnejšia náhrada {nm} má v zozname iné podmienky úhrady</strong>, pred zámenou sa poraďte s lekárom.")

    def next_verdict(p, g, change):
        """Riadok do verdiktu a otázka do FAQ podľa už zverejneného nového zoznamu (napr. januárového).
        Zobrazí sa len vtedy, keď sa doplatok lieku alebo najlacnejšia náhrada v skupine zmení."""
        if not nxt or not change:
            return "", None
        nd = sk_date_long(nxt["platnostIso"])
        now_items = sorted_items(g)
        new_items = []
        for x in g["i"]:
            np_ = nxt["prices"].get(x["kod"])
            if np_ and np_[2] is not None:
                new_items.append((np_[2], norm(x["name"]), x))
        new_items.sort(key=lambda t: (t[0], t[1]))
        ncheap = new_items[0] if new_items else None
        ccheap = now_items[0] if now_items else None
        moved = bool(ncheap and ccheap and abs(ncheap[0] - ccheap["dop"]) >= 0.01)
        lnk = lambda x: f'<a href="/liek/{esc(x["slug"])}/">{esc(x["name"])}</a>'
        if change["gone"]:
            if not ncheap:
                return "", (f"Bude {p['name']} hradený aj od {nd}?",
                            f"Nie. V novom zozname hradených liekov, ktorý platí od {nd}, {esc(p['name'])} nie je a nie je tam ani iný liek "
                            f"s rovnakou látkou, silou a balením. Poraďte sa s lekárom o inej liečbe.")
            txt = (f"liek v zozname hradených liekov nebude. Hradená náhrada s rovnakou látkou, silou a balením: "
                   f"{lnk(ncheap[2])} s doplatkom {eur(ncheap[0])}.")
            return (f'<p class="nv"><b>Od {nd}</b> {txt}</p>',
                    (f"Bude {p['name']} hradený aj od {nd}?", f"Nie. Od {nd} {txt}"))
        pn = change["dop"]
        if pn is None or (abs(change["diff"] or 0) < 0.01 and not moved):
            return "", None
        if ncheap and pn - ncheap[0] > 0.005:
            body = (f"doplatok za {esc(p['name'])} bude {eur(pn)}. Najlacnejšia náhrada bude {lnk(ncheap[2])} "
                    f"za {eur(ncheap[0])}, teda o {eur(pn - ncheap[0])} menej na balení.")
        else:
            body = f"doplatok za {esc(p['name'])} bude {eur(pn)} a liek bude patriť medzi najlacnejšie v tejto skupine."
        q = (f"Zmení sa doplatok za {p['name']} od {nd}?",
             ("Áno. Podľa nového zoznamu ministerstva, ktorý už bol zverejnený, " if abs(change["diff"] or 0) >= 0.01
              else "Doplatok za tento liek ostane rovnaký, mení sa však najlacnejšia náhrada. Od {nd} ".format(nd=nd)) + body)
        return f'<p class="nv"><b>Od {nd}</b> {body}</p>', q

    # živé čísla pre panel Lieky (lieky_panel); ukladajú sa aj pre ďalšie skripty buildu
    _zero = sum(1 for _, p in products if p["dop"] == 0)
    _vyp = sum(1 for _, p in products if vyp.get(p["kod"], {}).get("stav") in ("R", "Z"))
    _b = {"n": sk_num(len(products)), "zero": sk_num(_zero), "cond": str(len(CONDITIONS)), "subst": sk_num(len(by_subst)),
          "vyp": sk_num(_vyp) if _vyp else "", "vyh": "až 450 €", "free": "zadarmo", "ai": "nové"}
    if nxt:
        _up = _dn = 0
        for _, p in products:
            c = next_change(p)
            if c and not c["gone"] and c["diff"]:
                _up += c["diff"] > 0
                _dn += c["diff"] < 0
        if _up or _dn:
            _b["zm"] = f"{_dn}↓ {_up}↑"
    try:
        _cut = (dt.date.today() - dt.timedelta(days=90)).isoformat()
        _noz = sum(1 for o in (sukl_oz.get("stiahnutia") or []) if str(o.get("date", "")) >= _cut)
        if _noz:
            _b["oz"] = f"{_noz} nové"
    except AttributeError:
        pass
    for _k, _f in (("zp", "zp.json"), ("dp", "dp.json")):
        _d = load(_f, {}) or {}
        if _d.get("pocet"):
            _b[_k] = sk_num(_d["pocet"])
    LP_STATS.clear()
    LP_STATS.update({"b": _b, "meta": f"{sk_num(len(products))} hradených liekov · {sk_num(_zero)} bez doplatku · zoznam od {sk_date(cur_iso) if cur_iso else PLATNOST}"})
    (SITE / "assets" / "lp_stats.json").write_text(json.dumps(LP_STATS, ensure_ascii=False), encoding="utf-8")

    def vyp_text(state):
        if not state:
            return None
        s, od = state["stav"], sk_date(state["od"])
        return {"R": ("Prerušené dodávky", f"Držiteľ registrácie ohlásil prerušenie dodávok od {od}. Liek môže byť v lekárňach nedostupný."),
                "Z": ("Ukončené dodávky", f"Držiteľ registrácie ohlásil ukončenie dodávok od {od}."),
                "PR": ("Ohlásené prerušenie dodávok", f"Držiteľ registrácie ohlásil prerušenie dodávok od {od}."),
                "PZ": ("Ohlásené ukončenie dodávok", f"Držiteľ registrácie ohlásil ukončenie dodávok od {od}.")}.get(s)

    import build_balenie as bb
    import build_liek as bl
    import build_pozor as bp
    bal_rows = bb.porovnania(groups, vyp, is_chronic)
    bal_kod = {k: r_ for r_ in bal_rows for k in r_["kody"]}
    pozor = load("pil_pozor.json", {}) or {}

    # --- stránky liekov ---
    for g, p in products:
        items = sorted_items(g)
        cheapest = items[0] if items else None
        available = [x for x in items if vyp.get(x["kod"], {}).get("stav") not in ("R", "Z")]
        max_dop = max([x["dop"] for x in items] + [0.01])
        saving = (p["dop"] - cheapest["dop"]) if (cheapest and p["dop"] is not None) else 0
        s_url = f"/latka/{subst_slug[g['s']]}/"
        path = f"/liek/{p['slug']}/"
        pk = short_pack(p["pack"])
        chain = atc_chain(g["a"])
        change = next_change(p)
        vstate = vyp.get(p["kod"])
        vt = vyp_text(vstate)

        if saving > 0.005:
            desc = (f"{p['name']} ({pk}): cena {eur(p['konc'])}, doplatok {eur(p['dop'])}. Lacnejšia náhrada s rovnakou látkou: "
                    f"{cheapest['name']} za {eur(cheapest['dop'])}. Ušetríte {eur(saving)} na balení.")
            verdict = (f'<div class="verdict"><p>Za <strong>{esc(p["name"])}</strong> doplácate {eur(p["dop"])}. '
                       f'Najlacnejšia alternatíva s rovnakou látkou, silou a balením je '
                       f'<strong><a href="/liek/{esc(cheapest["slug"])}/">{esc(cheapest["name"])}</a></strong> za {eur(cheapest["dop"])}.</p>'
                       f'<div class="big">−{eur(saving)}<small>na jednom balení</small></div>'
                       + (year_save(saving) if is_chronic(g) else "")
                       + share_row(p, cheapest, saving) + '</div>')
        elif len(items) > 1:
            desc = (f"{p['name']} ({pk}): cena {eur(p['konc'])}, doplatok {eur(p['dop'])}. Patrí medzi najlacnejšie lieky s látkou "
                    f"{g['s']} v tejto sile a balení. Porovnanie {plural_lieky(len(items))}.")
            verdict = (f'<div class="verdict none"><p><strong>{esc(p["name"])}</strong> už patrí medzi najlacnejšie lieky '
                       f'v tejto skupine. Doplatok {eur(p["dop"])}.</p></div>')
        else:
            desc = (f"{p['name']} ({pk}): doplatok {eur(p['dop'])}, cena v lekárni {eur(p['konc'])}, "
                    f"poisťovňa hradí {eur(p['uzp'])}. Účinná látka: {g['s']}.")
            verdict = (f'<div class="verdict none"><p><strong>{esc(p["name"])}</strong> nemá v zozname inú verziu '
                       f's rovnakou látkou, silou a balením. Pozrite si <a href="{s_url}">iné sily a balenia látky {esc(g["s"])}</a>.</p></div>')
        if chain:
            desc += f" Skupina: {chain[-1][1]}."

        # nový zoznam už zverejnený: verdikt aj na ďalší mesiac (najlacnejšia náhrada sa môže zmeniť)
        nv_html, nv_qa = next_verdict(p, g, change)
        if nv_html:
            cut = next((verdict.find(m) for m in ('<div class="year-save"', '<div class="share-row"') if m in verdict), -1)
            verdict = verdict[:cut] + nv_html + verdict[cut:] if cut > 0 else verdict[:-len("</div>")] + nv_html + "</div>"

        # časté otázky: odpovedajú presne na dopyty „<liek> cena“, „<liek> doplatok“, „<liek> náhrada“
        qa = [(f"Koľko stojí {p['name']} v lekárni?",
               f"Cena v lekárni je {eur(p['konc'])} ({esc(pk)}). Zdravotná poisťovňa hradí {eur(p['uzp'])}, "
               f"vy doplatíte najviac {eur(p['dop'])}. Údaje sú zo zoznamu kategorizovaných liekov platného od {esc(PLATNOST)}.")]
        if saving > 0.005:
            qa.append((f"Existuje lacnejšia náhrada za {brand_of(p['name'])}?",
                       f"Áno. Najlacnejší liek s rovnakou látkou ({esc(g['s'])}), silou a balením je "
                       f'<a href="/liek/{esc(cheapest["slug"])}/">{esc(cheapest["name"])}</a> s doplatkom {eur(cheapest["dop"])}. '
                       f"Ušetríte {eur(saving)} na jednom balení."))
            qa.append(("Môže mi lekárnik vydať lacnejší liek namiesto predpísaného?",
                       "Áno, ak lekár na recepte nevyznačil, že liek sa nesmie zamieňať. Opýtajte sa lekárnika na verziu "
                       "s rovnakou látkou a nižším doplatkom. Pri pochybnostiach sa poraďte s lekárom."))
        elif len(items) > 1:
            qa.append((f"Existuje lacnejšia náhrada za {brand_of(p['name'])}?",
                       f"Nie. {esc(p['name'])} už patrí medzi lieky s najnižším doplatkom ({eur(p['dop'])}) "
                       f"spomedzi {plural_lieky(len(items))} s látkou {esc(g['s'])} v tejto sile a balení."))
        else:
            qa.append((f"Existuje náhrada za {brand_of(p['name'])}?",
                       f"V zozname hradených liekov nie je iný liek s látkou {esc(g['s'])} v rovnakej sile a balení. "
                       f'Pozrite <a href="{s_url}">iné sily a balenia</a> alebo sa poraďte s lekárom.'))
        if nv_qa:
            qa.append(nv_qa)
        faq_html, faq_ld = faq_block(qa)

        rows = []
        for x in items:
            cls = "row" + (" sel" if x is p else "") + (" best" if cheapest and x["dop"] == cheapest["dop"] else "")
            tags = []
            tl = type_label(x["typ"])
            if tl:
                tags.append(f'<span class="tag">{tl}</span>')
            if cheapest and x["dop"] == cheapest["dop"] and len(items) > 1:
                tags.append('<span class="tag best">Najnižší</span>')
            elif x["dop"] == 0:
                tags.append('<span class="tag zero">Bez doplatku</span>')
            if vyp.get(x["kod"], {}).get("stav") in ("R", "Z"):
                tags.append('<span class="tag">Výpadok</span>')
            name = esc(x["name"]) if x is p else f'<a href="/liek/{esc(x["slug"])}/">{esc(x["name"])}</a>'
            width = round(x["dop"] / max_dop * 100, 1)
            rows.append(
                f'<li class="{cls}"><div class="row-name">{name}<span class="tags">{"".join(tags)}</span></div>'
                f'<div class="row-dop">{eur(x["dop"])}</div><div class="row-pack">{esc(x["pack"])}</div>'
                f'<div class="row-sub">cena {eur(x["konc"])}</div>'
                f'<div class="track"><i style="width:{width}%"></i></div></li>')

        # upozornenia
        alerts, upo = [], ""
        if vt:
            extra = ""
            alts = [x for x in available if x is not p]
            if alts:
                a0 = alts[0]
                extra = (f' Dostupná alternatíva s rovnakou látkou: <a href="/liek/{esc(a0["slug"])}/">{esc(a0["name"])}</a> '
                         f'(doplatok {eur(a0["dop"])}).')
            upo += bl.skratka(f'{vt[0]} od {sk_date(vstate["od"])}', f'{esc(vt[1])}{extra} Zdroj: <a href="{SUKL_VYPADKY}" rel="nofollow">hlásenia ŠÚKL</a>.')
        if change and nxt:
            nd = sk_date_long(nxt["platnostIso"])
            if change["gone"]:
                upo += bl.skratka(f'Od {nd} liek v zozname hradených liekov nie je', 'Poisťovňa ho od tohto dátumu nemusí hradiť. Poraďte sa s lekárom o náhrade.')
            elif change["diff"] is not None and abs(change["diff"]) >= 0.01:
                up = change["diff"] > 0
                upo += bl.skratka(f'Od {nd} doplatok {"stúpne" if up else "klesne"} na {eur(change["dop"])}',
                                  f'Dnes {eur(p["dop"])}, {"o " + eur(abs(change["diff"])) + (" viac" if up else " menej")} na balení. '
                                  f'Údaj je z nového zoznamu ministerstva, ktorý už bol zverejnený.')
        for r in oz_recalls.get(p["kod"], [])[:2]:
            alerts.insert(0, build_oznamy.recall_alert(r, esc))
        for d_ in oz_dhpc.get(p["kod"], [])[:2]:
            alerts.append(build_oznamy.dhpc_alert(d_, esc))
        alerts_html = "\n    ".join(alerts)

        # história
        points = []
        for iso, prices in history:
            v = prices.get(p["kod"])
            if v and v[2] is not None:
                points.append((iso, v[2]))
        next_point = None
        if change and not change["gone"] and change["dop"] is not None and nxt:
            next_point = (nxt["platnostIso"], change["dop"])
        chart = history_chart(points, next_point)
        hist_html = ""
        if chart:
            vals = [v for _, v in points]
            first_iso = points[0][0]
            hist_html = f"""
  <section class="card">
    <h2>Vývoj doplatku</h2>
    {chart}
    <div class="stats3">
      <div><span>Najnižší</span><b>{eur(min(vals))}</b></div>
      <div><span>Najvyšší</span><b>{eur(max(vals))}</b></div>
      <div><span>Od {MESIACE[int(first_iso[5:7]) - 1]} {first_iso[:4]}</span><b>{eur(vals[0])} → {eur(vals[-1])}</b></div>
    </div>
    <p class="hint">Maximálny doplatok podľa mesačných zoznamov ministerstva{', prerušovaná čiara ukazuje doplatok od ' + sk_date(nxt['platnostIso']) if next_point else ''}.</p>
  </section>"""

        # predpis a úhrada
        facts = []
        po = p.get("po") or []
        if po:
            names = [odb.get(c, c) for c in po]
            facts.append(("Kto môže predpísať", "Len lekár so špecializáciou: " + ", ".join(names) +
                          "<small>Preskripčné obmedzenie podľa zoznamu ministerstva. Všeobecný lekár ho môže predpísať "
                          "spravidla len na odporúčanie špecialistu.</small>"))
        elif "kod" in p and "po" in p:
            facts.append(("Kto môže predpísať", "Ktorýkoľvek lekár, aj všeobecný<small>Liek nemá preskripčné obmedzenie.</small>"))
        vy = reg_vydaj.get(p["kod"])
        if vy == "F":
            facts.append(("Výdaj", "Aj bez lekárskeho predpisu<small>Bez receptu zaplatíte v lekárni plnú cenu. "
                          "S receptom poisťovňa uhradí svoju časť. Podľa registra liekov ŠÚKL.</small>"))
        elif vy == "Rx":
            facts.append(("Výdaj", "Na lekársky predpis s obmedzením predpisovania<small>Podľa registra liekov ŠÚKL.</small>"))
        elif vy in ("R", "Rb"):
            facts.append(("Výdaj", "Len na lekársky predpis<small>Podľa registra liekov ŠÚKL.</small>"))
        io_flag = p.get("io", "")
        if io_flag:
            zp = "ZP" in io_flag
            facts.append(("Indikačné obmedzenie", "Áno, poisťovňa ho hradí len pri určených ochoreniach" +
                          ("<small>Úhrada navyše vyžaduje predchádzajúci súhlas zdravotnej poisťovne.</small>" if zp else
                           "<small>Podmienky úhrady nájdete nižšie.</small>")
                          + '<small>Ak podmienky nespĺňate, lekár môže požiadať o <a href="/liek-na-vynimku/">úhradu na výnimku</a>.</small>'))
        if p.get("gp"):
            facts.append(("Predpis", "Lekár predpisuje názvom účinnej látky<small>V lekárni si tak môžete vybrať "
                          "ktorýkoľvek liek s touto látkou, napríklad ten s najnižším doplatkom.</small>"))
        if p.get("olpl"):
            facts.append(("Osobitný recept", "Predpisuje sa na recept so šikmým modrým pruhom"
                          "<small>Liek obsahuje omamnú alebo psychotropnú látku.</small>"))
        su = p.get("su", "")
        if su in ("A", "AS"):
            facts.append(("Spôsob úhrady", "Liek podáva lekár, poisťovňa ho uhrádza priamo zdravotníckemu zariadeniu"
                          + ("" if su == "A" else "<small>Čiastočne uhrádzaný.</small>")))
        elif su == "V":
            facts.append(("Spôsob úhrady", "Vakcína na povinné alebo odporúčané očkovanie"))
        elif su == "I":
            facts.append(("Spôsob úhrady", "Plne uhrádzaný poisťovňou"))
        if p.get("pdop") is not None:
            if p["dop"] is not None and p["dop"] - p["pdop"] >= 0.01:
                facts.append(("Ochranný limit", f"Do limitu sa započíta {eur(p['pdop'])}, nie celý doplatok {eur(p['dop'])}"
                              f"<small>Poisťovňa do ochranného limitu počíta len doplatok za najlacnejší náhradný liek. "
                              f"Rozdiel {eur(p['dop'] - p['pdop'])} na balení platíte sami a poisťovňa vám ho nevráti. "
                              f'<a href="/ochranny-limit/">Ako funguje ochranný limit</a></small>'))
            else:
                facts.append(("Ochranný limit", f"Do limitu sa započíta celý doplatok {eur(p['pdop'])}"
                              f'<small>Ak patríte medzi poistencov s ochranným limitom, poisťovňa vám doplatky nad limit vráti. <a href="/ochranny-limit/">Ako funguje ochranný limit</a></small>'))
        if p.get("podm"):
            facts.append(("Kategorizácia", f"Podmienená od {esc(p['podm'])}"))
        elif p.get("docas"):
            facts.append(("Kategorizácia", f"Dočasná od {esc(p['docas'])}"))

        io_html = ""
        codes = io_kod.get(p["kod"], [])
        if io_flag and codes:
            blocks = "".join(
                f'<details class="io"><summary><span class="io-n">Podmienka {i + 1}</span> {esc(io_gist(io_texts.get(c, "")))}</summary>'
                f'<p>{esc(io_texts.get(c, ""))}</p><span class="code">Kód {esc(c)}</span></details>'
                for i, c in enumerate(codes[:12]) if io_texts.get(c))
            if blocks:
                n_io = sum(1 for c in codes[:12] if io_texts.get(c))
                intro = ("<p class=\"io-sum\">" + ("Poisťovňa liek uhradí len v situácii opísanej nižšie." if n_io == 1 else
                         f"Každá z {n_io} podmienok opisuje jednu situáciu, v ktorej poisťovňa liek uhradí.")
                         + " Či ich spĺňate, posúdi lekár." + (" Pred začatím liečby musí úhradu schváliť poisťovňa (o súhlas žiada lekár)." if "ZP" in io_flag else "")
                         + io_alt_note(p, items, cheapest, saving) + "</p>")
                io_html = intro + blocks

        presc_html = ""
        if facts or io_html:
            dl = "".join(f"<dt>{esc(k)}</dt><dd>{v}</dd>" for k, v in facts)
            presc_html = f"""
  <section class="card">
    <h2>Predpis a úhrada</h2>
    <dl class="facts-dl">{dl}</dl>
    {io_html}
  </section>"""

        about = []
        about.append(("Účinná látka", f'<a href="{s_url}">{esc(g["s"])}</a>, {esc(g["f"])}'))
        if chain:
            about.append(("Skupina liečiv", " › ".join(f'<a href="/skupina/{esc(k.lower())}/">{esc(v)}</a>' for k, v in chain)))
        about.append(("Typ", type_label(p["typ"]) or "Liek"))
        if p.get("drz"):
            nm = drz_names.get(p["drz"], p["drz"])
            st = staty.get(p.get("stat", ""), p.get("stat", ""))
            about.append(("Držiteľ registrácie", esc(nm) + (f"<small>{esc(st)}</small>" if st else "")))
        if p.get("sdl"):
            about.append(("Štandardných dávok v balení", f'{p["sdl"]:g}<small>Počet dávok podľa zoznamu ministerstva.</small>'))
        about.append(("Kód ŠÚKL", f'<span class="mono">{esc(p["kod"])}</span>'))
        about.append(("ATC kód", f'<span class="mono">{esc(g["a"])}</span>'))
        about.append(("Leták a SPC", f'<a href="{esc(sukl_url(p["kod"]))}" rel="nofollow">Liek v databáze ŠÚKL</a>'
                      '<small>Príbalový leták pre pacientov a súhrn charakteristických vlastností lieku (SPC) pre lekárov a lekárnikov.</small>'))
        about_html = f"""
  <section class="card">
    <h2>O lieku</h2>
    <dl class="facts-dl">{"".join(f"<dt>{esc(k)}</dt><dd>{v}</dd>" for k, v in about)}</dl>
  </section>"""

        purpose = ""
        conds = conditions_for(g["a"])
        if chain or conds:
            purpose = ('<div class="purpose"><span class="eyebrow">Na čo je</span>' +
                       "".join(f'<a href="/skupina/{esc(k.lower())}/">{esc(v)}</a>' for k, v in chain) +
                       "".join(f'<a class="cond" href="/choroby/{c[0]}/">{esc(c[2])}</a>' for c in conds) + "</div>")

        crumb_items = [("Domov", "/")]
        if chain:
            crumb_items.append((chain[-1][1], f"/skupina/{chain[-1][0].lower()}/"))
        crumb_items += [(g["s"], s_url), (p["name"], None)]
        ks = pack_count(p["pack"])
        kusy = f"{ks} {unit_words(p['pack'])[1] if ks >= 5 else 'ks'}, " if ks else ""
        tlac = (pharm_button(p, cheapest) if saving > 0.005 else "") + mine_button(p).replace("Pridať do Mojich liekov", "Do Mojich liekov")
        if saving <= 0.005:
            tlac += '<a class="btn-ghost" href="#upozornenie">Upozorniť na zmenu</a>'
        porovnanie = f"""
  <section class="slip">
    <div class="prices prices-top{' has-ring' if price_ring(p) else ''}">{price_ring(p)}
      <div><span>Cena v lekárni</span><b>{eur(p['konc'])}</b></div>
      <div><span>Zaplatí poisťovňa</span><b>{eur(p['uzp'])}</b></div>
      <div class="you"><span>Doplatíte vy</span><b class="dop">{eur(p['dop'])}</b></div>
    </div>
    {verdict}
    <div class="slip-head">
      <p class="eyebrow">Porovnanie liekov s rovnakou látkou</p>
      <h2><a href="{s_url}">{esc(g['s'])}</a>, {esc(g['f'])}</h2>
      <div class="slip-meta"><span>{type_label(p['typ']) or 'Liek'}</span><span class="mono">ATC {esc(g['a'])}</span><span class="mono">ŠÚKL {esc(p['kod'])}</span></div>
    </div>
    <ul class="rows">{''.join(rows)}</ul>
    <p class="slip-foot">Porovnanie liekov s rovnakou účinnou látkou, silou a veľkosťou balenia ({plural_lieky(len(items))}). Doplatok je maximálna suma v lekárni.</p>
    <p class="slip-foot src-line">Zdroj: Zoznam kategorizovaných liekov MZ SR platný od {esc(PLATNOST)} · Aktualizované {sk_date(BUILD_ISO)} · <a href="/ako-pocitame/">Ako počítame</a></p>
  </section>
  <section class="card ceny-card" data-ceny="{esc(p['kod'])}" data-max="{'' if p['dop'] is None else p['dop']}" hidden>
    <h2>Koľko ľudia naozaj zaplatili</h2>
    <div class="ceny-out"><p class="hint">Načítavam…</p></div>
  </section>"""
        yc_html = year_calc(p, cheapest)
        bal_html = bb.karta_balenia(p, bal_kod[p["kod"]], esc, eur, {"tbl": "tablete", "cps": "kapsule"}.get(p["pack"][:3], "dávke")) if p["kod"] in bal_kod else ""
        pil_html = ((bp.karta_pozor(pozor.get(pil_map.get(p["kod"], "")), esc, sukl_url(p["kod"])) or "")
                    + (letak_card(p) if p["kod"] in pil_map else ""))
        body = f"""{crumbs(crumb_items)}
  <section class="intro lk-h">
    <h1 class="page-h1">{esc(p['name'])}</h1>
    <p class="page-sub">{kusy}{esc(g['s'][:1].lower() + g['s'][1:])} <small>({esc(short_pack(p['pack']))})</small></p>
  </section>
    {alerts_html}
{bl.hlava(p, items, cheapest, eur, tlac, upo)}
{bl.zalozky([("porovnanie", "Porovnanie", porovnanie), ("rok", "Za rok" if yc_html else "Vývoj", yc_html + bal_html + hist_html), ("letak", "Leták", pil_html),
             ("liek", "O lieku", presc_html + about_html + (f'<section class="purpose-wrap">{purpose}</section>' if purpose else "") + fig3d(p['pack'], g['a'], alt_name=p['name']))])}
{print_doc(p, g, items, PLATNOST) if saving > 0.005 else ""}
{alert_form(p["kod"], heading="Upozorníme vás, keď sa doplatok zmení", compact=True)}
{faq_html}
{ai_card(p)}
{feedback_box(p["kod"])}
  <p><a class="cta" href="{s_url}">Všetky sily a balenia: {esc(g['s'])} →</a></p>
{NOTES}"""
        title = drug_title(p, pk, cheapest, saving)
        if title in drug_titles:  # rovnaká sila aj počet, iná lieková forma (pero a striekačka): celý názov, prípadne kód ŠÚKL
            title = f"{p['name']}: doplatok {eur(p['dop'])}"
            if title in drug_titles:
                title = f"{p['name']} ({p['kod']}): doplatok {eur(p['dop'])}"
        drug_titles.add(title)
        # MedicalWebPage, nie Drug: Drug je pre Google druh produktu (Product) a vyžaduje offers/review/aggregateRating
        # (Search Console 4. 11. 2026); web lieky nepredáva, preto stránka opisuje liek ako zdravotnícku tému
        drug_ld = {"@context": "https://schema.org", "@type": "MedicalWebPage", "name": title, "url": BASE + path,
                   "description": desc, "inLanguage": "sk", "dateModified": BUILD_ISO,
                   "isBasedOn": "https://www.health.gov.sk/odbornik/kategorizacia-a-cenotvorba/kategorizacia-liekov/zoznam-kategorizovanych-liekov/",
                   "publisher": {"@type": "Organization", "name": OPERATOR, "url": BASE + "/"},
                   "about": {"@type": "MedicalEntity", "name": p["name"], "alternateName": g["s"],
                             "code": {"@type": "MedicalCode", "codeValue": g["a"], "codingSystem": "ATC"}}}
        if chain:
            drug_ld["keywords"] = ", ".join([g["s"], chain[-1][1]])
        write(path, page(title, desc, path, body, [breadcrumb_ld(crumb_items), drug_ld, faq_ld], script='<script src="/ceny.js" defer></script>' + bl.SKRIPTY, og=f"/og/latka/{subst_slug[g['s']]}.jpg", alts=alt_paths("drug", p["slug"]), hreflang=False))
        # --- cudzojazyčné verzie stránky lieku ---
        ctx = {"p": p, "g": g, "items": items, "cheapest": cheapest, "saving": saving, "pk": pk, "vyp": vyp, "max_dop": max_dop,
               "vstate": vstate, "nxt": nxt, "change": change, "available": available, "chart": chart, "points": points,
               "po": po, "odb": odb, "io_flag": io_flag, "drz_names": drz_names, "og": f"/og/latka/{subst_slug[g['s']]}.jpg"}
        for L in LANGS.values():
            urls.append((drug_page_l(L, ctx), "0.5"))

        urls.append((path, "0.8"))

    # --- stránky látok ---
    subst_atc = {s: gs[0]["a"] for s, gs in by_subst.items()}

    def latka_related(s, gs, chain):
        """Odkazy na ochorenia a na najbližšie látky podľa ATC (vnútorné prepojenie, bez tvrdenia o zameniteľnosti)."""
        a = gs[0]["a"]
        near = []
        for n_ in (5, 4, 3):
            near += [x for x in sorted(subst_atc, key=norm) if x != s and x not in near and len(a) >= n_ and subst_atc[x][:n_] == a[:n_]]
        out = ""
        conds = conditions_for(a)
        if conds:
            out += "<h2>Ochorenia</h2><ul class=\"plain\">" + "".join(
                f'<li><a href="/choroby/{esc(c[0])}/">{esc(c[2])}</a></li>' for c in conds) + "</ul>"
        if near and chain:
            out += (f"<h2>Ďalšie látky v skupine {esc(chain[-1][1])}</h2><ul class=\"cols\">" + "".join(
                f'<li><a href="/latka/{esc(subst_slug[x])}/">{esc(x)}</a></li>' for x in near[:10]) + "</ul>")
        return f'  <section class="card">{out}</section>' if out else ""

    for s, gs in by_subst.items():
        path = f"/latka/{subst_slug[s]}/"
        gs_sorted = sorted(gs, key=lambda g: norm(g["f"]))
        best_saving = 0
        lis = []
        for g in gs_sorted:
            items = sorted_items(g)
            if not items:
                continue
            gap = items[-1]["dop"] - items[0]["dop"]
            best_saving = max(best_saving, gap)
            lines = "".join(
                f'<div class="gline"><a href="/liek/{esc(x["slug"])}/">{esc(x["name"])}</a><span class="mono">{eur(x["dop"])}</span></div>'
                for x in items)
            save = (f'<p class="save">Rozdiel v doplatku až {eur(gap)} na balení</p>' if gap > 0.005 else "")
            lis.append(f'<li><h3>{esc(g["f"])}</h3>{save}{lines}</li>')
        n_items = sum(len(g["i"]) for g in gs)
        chain = atc_chain(gs[0]["a"])
        allit = [x for g in gs for x in g["i"] if x["dop"] is not None]
        qa = []
        if allit:
            lo = min(allit, key=lambda x: (x["dop"], norm(x["name"])))
            hi = max(x["dop"] for x in allit)
            n0 = sum(1 for x in allit if x["dop"] < 0.005)
            qa.append((f"Koľko sa dopláca za lieky s látkou {s}?",
                       f"Doplatok za {plural_lieky(len(allit))} s látkou {esc(s)} je od {eur(lo['dop'])} do {eur(hi)} za balenie"
                       + (f", {plural_lieky(n0)} je bez doplatku" if n0 else "") + ". Presná suma závisí od sily, veľkosti balenia a výrobcu."))
            qa.append((f"Ktorý liek s látkou {s} je najlacnejší?",
                       f'Najnižší doplatok má <a href="/liek/{esc(lo["slug"])}/">{esc(lo["name"])}</a> ({eur(lo["dop"])}). '
                       "Porovnávajte však len lieky s rovnakou silou a balením; o zmene sily rozhoduje lekár."))
        if best_saving > 0.005:
            qa.append(("Môžem dostať lacnejší liek s rovnakou látkou?",
                       f"Áno. V rámci rovnakej sily a balenia je rozdiel v doplatku až {eur(best_saving)}. Lekárnik vám môže vydať "
                       "lacnejšiu verziu, ak lekár na recepte nevyznačil, že liek sa nesmie zamieňať."))
        faq_html, faq_ld = faq_block(qa) if qa else ("", None)
        # obchodné názvy: ľudia hľadajú skôr názov z krabičky než účinnú látku
        brands = []
        for x in sorted(allit, key=lambda x: (x["dop"], norm(x["name"]))):
            b_ = brand_of(x["name"])
            if norm(b_) not in {norm(v) for v in brands}:
                brands.append(b_)
        br_txt = ", ".join(brands[:4]) + (" a ďalšie" if len(brands) > 4 else "")
        desc = (f"{s}: {plural_lieky(n_items)} v zozname poisťovní" + (f" ({br_txt})" if brands else "") + "."
                + (f" Doplatok {eur(lo['dop'])}." if allit and hi - lo["dop"] < 0.005 else f" Doplatok od {eur(lo['dop'])} do {eur(hi)}." if allit else "")
                + (f" Pri rovnakej sile a balení ušetríte až {eur(best_saving)}." if best_saving > 0.005 else ""))
        crumb_items = [("Domov", "/")]
        if chain:
            crumb_items.append((chain[-1][1], f"/skupina/{chain[-1][0].lower()}/"))
        else:
            crumb_items.append(("Účinné látky", "/lieky/"))
        crumb_items.append((s, None))
        purpose = ""
        if chain:
            purpose = ('<div class="purpose"><span class="eyebrow">Skupina</span>' +
                       "".join(f'<a href="/skupina/{esc(k.lower())}/">{esc(v)}</a>' for k, v in chain) + "</div>")
        body = f"""{crumbs(crumb_items)}
  <section class="intro lk-h">
    <h1 class="page-h1">{esc(s)}: doplatky za lieky</h1>
    <p class="page-sub">{plural_lieky(n_items)} s touto účinnou látkou <small>(ATC {esc(gs[0]['a'])})</small></p>
  </section>{bl.latka([(g["f"], sorted_items(g)) for g in gs_sorted], eur)}
  <h2 class="lat-h">Všetky sily a balenia</h2>
  <p class="page-sub lat-p">Lieky v jednej skupine hradí poisťovňa rovnako, líšia sa doplatkom.</p>
  <ul class="glist lat-g">{''.join(lis)}</ul>
  {purpose}
{faq_html}
{latka_related(s, gs, chain)}
{NOTES}"""
        # titulok s číslom (najnižší doplatok) – vo výsledkoch Googlu vyčnieva viac ako všeobecný text
        _od = "0 €" if allit and lo["dop"] < 0.005 else (eur(lo["dop"]) if allit else "")
        s_title = ((f"{s}: doplatok od {_od}, lacnejšie náhrady" if best_saving > 0.005 else f"{s}: lieky a doplatok od {_od}")
                   if allit else f"{s} – doplatky za lieky")
        if len(s_title) > 65:
            s_title = f"{s}: doplatok od {_od}" if allit else s
        write(path, page(s_title, desc, path, body, [breadcrumb_ld(crumb_items)] + ([faq_ld] if faq_ld else []), script=bl.SKRIPTY, og=f"/og/latka/{subst_slug[s]}.jpg"))
        urls.append((path, "0.7"))

    # --- ATC skupiny ---
    subst_by_atc = defaultdict(set)
    for s, gs in by_subst.items():
        for g in gs:
            subst_by_atc[g["a"][:1]].add(s)
            subst_by_atc[g["a"][:3]].add(s)
    lvl1 = sorted(k for k in atc_names if len(k) == 1 and subst_by_atc.get(k))
    for code in sorted(k for k in atc_names if len(k) in (1, 3) and subst_by_atc.get(k)):
        name = atc_names[code]
        path = f"/skupina/{code.lower()}/"
        substs = sorted(subst_by_atc[code], key=norm)
        crumb_items = [("Domov", "/"), ("Skupiny liekov", "/skupiny/")]
        if len(code) == 3 and code[:1] in atc_names:
            crumb_items.append((atc_names[code[:1]], f"/skupina/{code[:1].lower()}/"))
        crumb_items.append((name, None))
        sub_html = ""
        if len(code) == 1:
            subs = sorted(k for k in atc_names if len(k) == 3 and k.startswith(code) and subst_by_atc.get(k))
            if subs:
                sub_html = ('<section class="card"><h2>Podskupiny</h2><ul class="cols">' + "".join(
                    f'<li><a href="/skupina/{k.lower()}/">{esc(atc_names[k])}</a> <small>{len(subst_by_atc[k])}</small></li>'
                    for k in subs) + "</ul></section>")
        lis = []
        for s in substs:
            gs = [g for g in by_subst[s] if g["a"].startswith(code)]
            allit = [x for g in gs for x in g["i"] if x["dop"] is not None]
            if not allit:
                continue
            lo = min(allit, key=lambda x: x["dop"])
            lis.append(f'<li><div class="gline"><a href="/latka/{esc(subst_slug[s])}/">{esc(s)}</a>'
                       f'<span class="mono">od {eur(lo["dop"])}</span>'
                       f'<small>{plural_lieky(len(allit))} · {plural(len(gs), "sila a balenie", "sily a balenia", "síl a balení")}</small></div></li>')
        n_s = len(substs)
        desc = (f"{name}: doplatky za lieky hradené poisťovňou. {plural(n_s, 'účinná látka', 'účinné látky', 'účinných látok')} "
                f"s porovnaním doplatkov a lacnejšími alternatívami.")
        body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Skupina liečiv · ATC {esc(code)}</p>
    <h1 class="page-h1">{esc(name)}</h1>
    <p class="page-sub">{plural(n_s, 'účinná látka', 'účinné látky', 'účinných látok')} hradených poisťovňou. Pri každej je uvedený najnižší doplatok.</p>
  </section>
  {sub_html}
  <ul class="glist">{''.join(lis)}</ul>"""
        write(path, page(f"{name} – lieky a doplatky", desc, path, body, breadcrumb_ld(crumb_items)))
        urls.append((path, "0.6"))

    blocks = []
    for code in lvl1:
        subs = sorted(k for k in atc_names if len(k) == 3 and k.startswith(code) and subst_by_atc.get(k))
        lis = "".join(f'<li><a href="/skupina/{k.lower()}/">{esc(atc_names[k])}</a> <small>{len(subst_by_atc[k])}</small></li>' for k in subs)
        blocks.append(f'<section class="letter atc-card"><h2><img class="ac-art" src="{art3d(code)}" alt="" width="80" height="60" loading="lazy" decoding="async">'
                      f'<a href="/skupina/{code.lower()}/">{esc(atc_names[code])}</a><span class="ac-code">{code}</span></h2><ul class="cols">{lis}</ul></section>')
    crumb_items = [("Domov", "/"), ("Skupiny liekov", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Anatomicko-terapeuticko-chemická klasifikácia</p>
    <h1 class="page-h1">Lieky podľa skupín</h1>
    <p class="page-sub">Lieky hradené poisťovňou rozdelené podľa toho, na čo sa používajú. Číslo udáva počet účinných látok.</p>
  </section>
  <div class="atc-grid">{''.join(blocks)}</div>"""
    write("/skupiny/", page("Lieky podľa skupín – doplatky", "Prehľad skupín liekov hradených zdravotnými poisťovňami podľa ATC klasifikácie s doplatkami.", "/skupiny/", body, breadcrumb_ld(crumb_items)))

    # --- abecedný zoznam látok ---
    letters = defaultdict(list)
    for s in sorted(by_subst, key=norm):
        first = norm(s)[:1].upper()
        letters[first if first.isalpha() else "#"].append(s)
    az = "".join(f'<a href="#p-{esc(k)}">{esc(k)}</a>' for k in letters)
    blocks = []
    for k, ss in letters.items():
        lis = "".join(
            f'<li><a href="/latka/{esc(subst_slug[s])}/">{esc(s)}</a> <small>{sum(len(g["i"]) for g in by_subst[s])}</small></li>'
            for s in ss)
        blocks.append(f'<details class="zero-group" id="p-{esc(k)}"><summary><span>{esc(k)}</span><small>{len(ss)} {"látka" if len(ss) == 1 else "látky" if len(ss) < 5 else "látok"}</small></summary><ul class="cols">{lis}</ul></details>')
    crumb_items = [("Domov", "/"), ("Účinné látky", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">{len(by_subst)} účinných látok</p>
    <h1 class="page-h1">Zoznam účinných látok</h1>
    <p class="page-sub">Všetky lieky hradené zdravotnými poisťovňami podľa účinnej látky. Číslo udáva počet balení v zozname. Lieky môžete prehliadať aj <a href="/skupiny/">podľa skupín</a>.</p>
  </section>
  <input class="filter" type="search" placeholder="Filtrovať podľa názvu látky" aria-label="Filtrovať" data-filter=".zero-group">
  <nav class="az" aria-label="Písmená">{az}</nav>
  {''.join(blocks)}"""
    write("/lieky/", page("Zoznam účinných látok – doplatky za lieky",
                          f"Abecedný zoznam {len(by_subst)} účinných látok liekov hradených poisťovňou s doplatkami a lacnejšími alternatívami.",
                          "/lieky/", body, breadcrumb_ld(crumb_items), FILTER_JS))

    # --- zmeny od budúceho mesiaca ---
    crumb_items = [("Domov", "/"), ("Zmeny doplatkov", None)]
    zm_counts = None
    import build_zmeny3d as bz
    zm_ups = zm_downs = zm_gone = []
    zm_file = DATA / "zmeny_posledne.json"
    zm_last = load("zmeny_posledne.json")
    pri_l = lambda n: f"{n} {'lieku' if n == 1 else 'liekoch'}"
    _zi = (nxt or {}).get("platnostIso") or cur_iso
    zm_article = (f'<p><a href="/clanky/zmeny-doplatkov-{MESIACE_SLUG[int(_zi[5:7]) - 1]}-{_zi[:4]}/">Zhrnutie: zmeny doplatkov od '
                  f'{sk_date_long(_zi)}</a> · <a href="/clanky/">Zmeny v predošlých mesiacoch</a></p>') if _zi else ""
    if nxt:
        nd = sk_date_long(nxt["platnostIso"])
        ups, downs, gone = [], [], []
        for g, p in products:
            c = next_change(p)
            if not c:
                continue
            if c["gone"]:
                gone.append((g, p))
            elif c["diff"] is not None and abs(c["diff"]) >= 0.01:
                (ups if c["diff"] > 0 else downs).append((c["diff"], g, p, c))
        ups.sort(key=lambda t: -t[0])
        downs.sort(key=lambda t: t[0])
        new_kods = [k for k in nxt["prices"] if k not in by_kod]
        zm_counts = (len(ups), len(downs), len(gone), sk_date(nxt["platnostIso"]))
        zm_ups, zm_downs, zm_gone = ups, downs, gone

        _z = lambda g, p, c=None: (p["slug"], p["name"], short_pack(p["pack"]), g["s"], p["dop"], c["dop"] if c else None, g["a"][:1])
        zm_sekcia = bz.sekcia([_z(g, p, c) for _, g, p, c in ups], [_z(g, p, c) for _, g, p, c in downs], [_z(g, p) for g, p in gone], eur,
                              ("Doplatok stúpne", "Doplatok klesne", "Vypadnú zo zoznamu"),
                              f"Tieto lieky poisťovňa od {nd} nemusí hradiť. Nové lieky v zozname: {len(new_kods)}.")
        body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Nový zoznam platí od {nd}</p>
    <h1 class="page-h1">Zmeny doplatkov od {nd}</h1>
    <p class="page-sub">Ministerstvo zverejňuje zoznam hradených liekov vopred. Porovnali sme ho s aktuálnym zoznamom. Vyšší doplatok: {plural_lieky(len(ups))}, nižší doplatok: {plural_lieky(len(downs))}, vypadne zo zoznamu: {plural_lieky(len(gone))}.</p>
  </section>
  {('<p><a class="btn-ghost" href="/co-sa-meni-od-1-januara-' + nxt["platnostIso"][:4] + '/">Čo sa mení od 1. januára ' + nxt["platnostIso"][:4] + ': lieky, pomôcky, limit →</a></p>') if nxt["platnostIso"][5:7] == "01" else ""}
  {zm_sekcia}
  {zm_article}"""
        desc = (f"Zmeny doplatkov za lieky od {nd}: vyšší doplatok {plural_lieky(len(ups))}, nižší {plural_lieky(len(downs))}, "
                f"zo zoznamu vypadne {plural_lieky(len(gone))}. Podľa nového zoznamu ministerstva.")
        write("/zmeny/", page(f"Zmeny doplatkov za lieky od {nd}", desc, "/zmeny/", body, breadcrumb_ld(crumb_items), script=bz.SKRIPTY))
        # uloží sa celý zoznam zmien: keď nový zoznam začne platiť, predošlé doplatky a vyradené lieky už v dátach nie sú
        _r = lambda g, p, c=None: [p["slug"], p["name"], short_pack(p["pack"]), g["s"], p["dop"], c["dop"] if c else None, g["a"][:1]]
        zm_file.write_text(json.dumps({"platnost": nxt["platnostIso"], "nove": len(new_kods),
                                       "up": [_r(g, p, c) for _, g, p, c in ups], "down": [_r(g, p, c) for _, g, p, c in downs],
                                       "gone": [_r(g, p) for g, p in gone]}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    elif zm_last and zm_last["platnost"] == cur_iso:
        nd = sk_date_long(cur_iso)
        n_u, n_d, n_g = len(zm_last["up"]), len(zm_last["down"]), len(zm_last["gone"])

        _atc = {g["s"]: g["a"][:1] for g in groups}  # staršie uložené zmeny nemajú skupinu ATC
        zm_sekcia = bz.sekcia(*([(*x[:6], x[6] if len(x) > 6 else _atc.get(x[3], "")) for x in zm_last[k]] for k in ("up", "down", "gone")), eur,
                              ("Doplatok stúpol", "Doplatok klesol", "Vypadli zo zoznamu"), f"Nové lieky v zozname: {zm_last['nove']}.")
        ny_link = (f'<p><a class="btn-ghost" href="/co-sa-meni-od-1-januara-{cur_iso[:4]}/">Čo sa zmenilo od 1. januára {cur_iso[:4]}: '
                   'lieky, pomôcky, limit →</a></p>') if cur_iso[5:7] == "01" else ""
        body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Zoznam platný od {nd}</p>
    <h1 class="page-h1">Zmeny doplatkov od {nd}</h1>
    <p class="page-sub">Porovnali sme aktuálny zoznam hradených liekov s predchádzajúcim mesiacom. Vyšší doplatok: {plural_lieky(n_u)}, nižší doplatok: {plural_lieky(n_d)}, zo zoznamu vypadlo: {plural_lieky(n_g)}. Zmeny na ďalší mesiac doplníme, keď ministerstvo zverejní nový zoznam.</p>
  </section>
  {ny_link}
  {zm_sekcia}
  {zm_article}"""
        write("/zmeny/", page(f"Zmeny doplatkov za lieky od {nd}",
                              f"Zmeny doplatkov za lieky od {nd}: doplatok stúpol pri {pri_l(n_u)}, klesol pri {pri_l(n_d)}, "
                              f"zo zoznamu vypadlo {plural_lieky(n_g)}. Podľa zoznamu ministerstva.", "/zmeny/", body, breadcrumb_ld(crumb_items), script=bz.SKRIPTY))
    else:
        body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <h1 class="page-h1">Zmeny doplatkov</h1>
    <p class="page-sub">Ministerstvo zatiaľ nezverejnilo zoznam na budúci mesiac. Zvyčajne ho zverejní v druhej polovici mesiaca. Hneď ako bude k dispozícii, nájdete tu všetky zmeny doplatkov.</p>
  </section>"""
        write("/zmeny/", page("Zmeny doplatkov za lieky", "Zmeny doplatkov za lieky od budúceho mesiaca.", "/zmeny/", body, breadcrumb_ld(crumb_items)))

    # --- nový rok: „Čo sa mení od 1. januára“ (od zverejnenia januárového zoznamu do konca januára) ---
    # Súhrn sa uloží do data/novy_rok.json, aby stránka po 1. 1. (keď už januárový zoznam platí) ostala s rovnakými číslami.
    ny_path = None
    ny_file = DATA / "novy_rok.json"
    ny = json.loads(ny_file.read_text(encoding="utf-8")) if ny_file.exists() else None
    if nxt and nxt["platnostIso"][5:7] == "01":
        def _row(d, g, p, c):
            return {"n": p["name"], "slug": p["slug"], "s": g["s"], "pack": short_pack(p["pack"]), "od": p["dop"], "do": c["dop"], "d": d}
        dp_rows = []
        try:
            dpc = json.loads((DATA / "dp.json").read_text(encoding="utf-8"))
            dpn = json.loads((DATA / "dp_next.json").read_text(encoding="utf-8"))
            if dpn.get("od", "")[:7] == nxt["platnostIso"][:7]:
                for gg in dpc["groups"]:
                    for x in gg["i"]:
                        nv = dpn["prices"].get(x["kod"], "gone")
                        if nv == "gone":
                            dp_rows.append({"n": x["n"], "od": x["dop"], "do": None})
                        elif nv is not None and x["dop"] is not None and abs(nv - x["dop"]) >= 0.01:
                            dp_rows.append({"n": x["n"], "od": x["dop"], "do": nv})
            dp_ok = True
        except (OSError, ValueError, KeyError):
            dp_ok = False
        zp_ok = (DATA / "zp_next.json").exists()
        ny = {"rok": int(nxt["platnostIso"][:4]), "platnost": nxt["platnostIso"], "up": len(zm_ups), "down": len(zm_downs), "gone": len(zm_gone),
              "new": len([k for k in nxt["prices"] if k not in by_kod]),
              "top_down": [_row(*t) for t in zm_downs[:10]], "top_up": [_row(*t) for t in zm_ups[:10]],
              "dp_ok": dp_ok, "dp_down": sum(1 for r in dp_rows if r["do"] is not None and r["do"] < r["od"]),
              "dp_up": sum(1 for r in dp_rows if r["do"] is not None and r["do"] > r["od"]), "dp_gone": sum(1 for r in dp_rows if r["do"] is None),
              "zp_ok": zp_ok, "vytvorene": dt.date.today().isoformat()}
        ny_file.write_text(json.dumps(ny, ensure_ascii=False, indent=1), encoding="utf-8")
    # Stránka ostáva aj po januári (adresa sa nesmie zmeniť na chybu 404), banner na úvode len do 31. 1.
    ny_banner = bool(ny) and dt.date.today().isoformat() <= f"{ny['rok']}-01-31"
    if ny:
        # po 1. 1. sa súhrn už neprepočítava; pomôcky a potraviny však môžu prísť neskôr, preto stav zoznamov dopočítame
        for _k, _f in (("zp_ok", "zp.json"), ("dp_ok", "dp.json")):
            try:
                if not ny.get(_k) and json.loads((DATA / _f).read_text(encoding="utf-8")).get("od", "") >= ny["platnost"]:
                    ny[_k] = "aktualny"
            except (OSError, ValueError):
                pass
        Y = ny["rok"]
        ny_path = f"/co-sa-meni-od-1-januara-{Y}/"
        plati = dt.date.today().isoformat() >= ny["platnost"]
        crumb_items = [("Domov", "/"), ("Zmeny doplatkov", "/zmeny/"), (f"Čo sa mení od 1. 1. {Y}", None)]

        def _li(r, cls):
            return (f'<li><div class="gline"><a href="/liek/{esc(r["slug"])}/">{esc(r["n"])}</a>'
                    f'<span class="mono {cls}">{"+" if r["d"] > 0 else "−"}{eur(abs(r["d"]))}</span>'
                    f'<small>{esc(r["pack"])} · {eur(r["od"])} → {eur(r["do"])}</small></div></li>')
        verb = "sa zmenilo" if plati else "sa mení"
        w_dn, w_up, w_go = ("Zlacnelo", "Zdraželo", "Vypadlo zo zoznamu") if plati else ("Zlacnie", "Zdražie", "Vypadne zo zoznamu")
        stats = (f'<div class="stats3 ny-stats"><div><span>{w_dn}</span><b class="down">{ny["down"]}</b></div>'
                 f'<div><span>{w_up}</span><b class="up">{ny["up"]}</b></div><div><span>{w_go}</span><b>{ny["gone"]}</b></div>'
                 f'<div><span>Nové v zozname</span><b>{ny["new"]}</b></div></div>')
        dp_txt = ('Nový zoznam dietetických potravín už platí, nájdete ho v <a href="/dieteticke-potraviny/">Dietetických potravinách</a>.'
                  if ny["dp_ok"] == "aktualny" else
                  f'Doplatok klesne pri {ny["dp_down"]}, stúpne pri {ny["dp_up"]} a {ny["dp_gone"]} potravín vypadne zo zoznamu.'
                  if ny["dp_ok"] else "Nový zoznam dietetických potravín ministerstvo zatiaľ nezverejnilo.")
        zp_txt = ("Nový zoznam pomôcok na 1. štvrťrok je zverejnený, ceny a doplatky nájdete v <a href=\"/pomocky/\">Zdravotníckych pomôckach</a>."
                  if ny["zp_ok"] else "Nový zoznam pomôcok na 1. štvrťrok ministerstvo zatiaľ nezverejnilo. Doplníme ho hneď, ako vyjde; dovtedy platí "
                  "<a href=\"/pomocky/\">aktuálny zoznam</a>.")
        lim_txt = ((f'Ochranný limit 0 €, 12 € a 30 € za štvrťrok sa nemení, ale od 1. 1. {Y} sa zvyšujú hranice pre nulový limit: dôchodok do <strong>{limit_hranice(Y)[0]} €</strong> mesačne '
                    f'a celkový príjem do <strong>{limit_hranice(Y)[1]} €</strong> za štvrťrok. Platí to už pre doplatky za 1. štvrťrok {Y}. Prepočítajte si to v '
                    f'<a href="/ochranny-limit/">kalkulačke ochranného limitu</a>.') if Y in PMMZ else
                   f'Ochranný limit sa na rok {Y} prepočíta z priemernej mzdy. Nové sumy doplníme do <a href="/ochranny-limit/">kalkulačky ochranného limitu</a> '
                   f'hneď po ich zverejnení; doplatky za 1. štvrťrok {Y} sa už budú počítať do nového limitu.')
        tip = ("" if plati else
               f'<section class="card ny-tip"><p class="eyebrow">Tip do konca roka</p><h2>Liek zdražie? Vyzdvihnite si ho ešte v decembri</h2>'
               f'<p>Doplatok sa určuje podľa dňa, keď liek v lekárni vydajú, nie podľa dátumu receptu. Ak vášmu lieku od 1. januára stúpne doplatok '
               f'a máte platný recept, oplatí sa ho vyzdvihnúť do 31. decembra. Pri lieku, ktorý zlacnie, je to naopak.</p></section>')
        body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Nový rok {Y}</p>
    <h1 class="page-h1">Čo {verb} od 1. januára {Y}</h1>
    <p class="page-sub">Od 1. januára platí nový zoznam hradených liekov a dietetických potravín, od 1. štvrťroka nový zoznam zdravotníckych pomôcok a nové sumy ochranného limitu. Prehľad podľa údajov ministerstva zdravotníctva.</p>
  </section>
  {stats}
  {tip}
  <section class="card"><h2>Lieky: najviac {"zlacneli" if plati else "zlacnie"}</h2><ul class="glist">{"".join(_li(r, "down") for r in ny["top_down"]) or "<li>Žiadne zníženia.</li>"}</ul>
    <p><a class="btn-ghost" href="/zmeny/">Všetky zmeny doplatkov →</a></p></section>
  <section class="card"><h2>Lieky: najviac {"zdraželi" if plati else "zdražie"}</h2><ul class="glist">{"".join(_li(r, "up") for r in ny["top_up"]) or "<li>Žiadne zvýšenia.</li>"}</ul></section>
  <section class="card"><h2>Dietetické potraviny</h2><p>{dp_txt}</p><p><a href="/dieteticke-potraviny/">Dietetické potraviny a doplatky →</a></p></section>
  <section class="card"><h2>Zdravotnícke pomôcky</h2><p>{zp_txt}</p></section>
  <section class="card"><h2>Ochranný limit {Y}</h2><p>{lim_txt}</p></section>
  <section class="card prose"><h2>Čo urobiť</h2><ul>
    <li>Vyhľadajte svoje lieky a pozrite sa, či sa ich doplatok mení. Pri každom lieku vidíte aj lacnejšiu náhradu s rovnakou látkou.</li>
    <li>Uložte si ich do <a href="/moje-lieky/">Mojich liekov</a> a zapnite upozornenia. Pri ďalšej zmene vám pošleme jeden e-mail.</li>
    <li>Ak sa liek vyradí zo zoznamu, poraďte sa s lekárom o náhrade, ktorú poisťovňa hradí.</li>
  </ul></section>"""
        desc = (f"Čo sa mení od 1. januára {Y}: doplatok klesne pri {plural_lieky(ny['down'])}, stúpne pri {plural_lieky(ny['up'])}, "
                f"{plural_lieky(ny['gone'])} vypadne zo zoznamu. Dietetické potraviny, pomôcky a ochranný limit {Y}.")
        if plati:
            desc = (f"Čo sa zmenilo od 1. januára {Y}: doplatok klesol pri {pri_l(ny['down'])}, stúpol pri {pri_l(ny['up'])}, "
                    f"zo zoznamu vypadlo {plural_lieky(ny['gone'])}. Dietetické potraviny, pomôcky a ochranný limit {Y}.")
        faq = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": f"Ako sa menia doplatky za lieky od 1. januára {Y}?",
             "acceptedAnswer": {"@type": "Answer", "text": f"Podľa nového zoznamu ministerstva doplatok klesne pri {plural_lieky(ny['down'])}, stúpne pri {plural_lieky(ny['up'])} a {plural_lieky(ny['gone'])} vypadne zo zoznamu hradených liekov."}},
            {"@type": "Question", "name": "Oplatí sa vyzdvihnúť liek ešte v decembri?",
             "acceptedAnswer": {"@type": "Answer", "text": "Doplatok sa určuje podľa dňa výdaja v lekárni. Ak lieku od januára stúpne doplatok a máte platný recept, oplatí sa ho vyzdvihnúť do 31. decembra."}}]}
        write(ny_path, page(f"Čo sa mení od 1. januára {Y}: doplatky za lieky, pomôcky, limit", desc, ny_path, body, [breadcrumb_ld(crumb_items), faq],
                            og=f"/og/novy-rok-{Y}.jpg"))
        urls.append((ny_path, "0.8"))

    # --- výpadky ---
    crumb_items = [("Domov", "/"), ("Výpadky liekov", None)]
    rows_r, rows_p = [], []
    for g, p in products:
        st = vyp.get(p["kod"])
        if not st:
            continue
        alts = [x for x in sorted_items(g) if x is not p and vyp.get(x["kod"], {}).get("stav") not in ("R", "Z")]
        (rows_r if st["stav"] == "R" else rows_p if st["stav"] in ("PR", "PZ") else []).append(
            (st["od"], p["slug"], p["name"], short_pack(p["pack"]), g["s"], (alts[0]["slug"], alts[0]["name"], eur(alts[0]["dop"])) if alts else None, g["a"][:1]))
    rows_r.sort(reverse=True)
    rows_p.sort()
    vdate = vyp_all.get("datum")
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Podľa hlásení ŠÚKL{(' k ' + sk_date(vdate)) if vdate else ''}</p>
    <h1 class="page-h1">Výpadky liekov hradených poisťovňou</h1>
    <p class="page-sub">Lieky, pri ktorých držiteľ registrácie ohlásil Štátnemu ústavu pre kontrolu liečiv prerušenie dodávok. Pri každom uvádzame dostupnú alternatívu s rovnakou látkou, silou a balením.</p>
  </section>
{bz.vypadky(rows_r, rows_p, sk_date)}
  <p class="hint">Zdroj: <a href="{SUKL_VYPADKY}" rel="nofollow">Hlásenia o prerušení, ukončení a obnovení dodávok, ŠÚKL</a>. Dostupnosť v konkrétnej lekárni sa môže líšiť.</p>"""
    write("/vypadky/", page("Výpadky liekov – prerušené dodávky a alternatívy",
                            f"Aktuálny zoznam {plural_lieky(len(rows_r))} hradených poisťovňou s prerušenými dodávkami podľa ŠÚKL a ich dostupné alternatívy.",
                            "/vypadky/", body, breadcrumb_ld(crumb_items), bz.SKRIPTY))

    # --- ochranný limit ---
    crumb_items = [("Domov", "/"), ("Ochranný limit", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Limit spoluúčasti</p>
    <h1 class="page-h1">Ochranný limit: koľko vám poisťovňa vráti za doplatky</h1>
    <p class="page-sub">Dôchodcom, ľuďom s preukazom ŤZP, invalidným dôchodcom a malým deťom vracia zdravotná poisťovňa doplatky za lieky nad štvrťročný limit. Nemusíte o nič žiadať.</p>
    {limit_year_note()}
  </section>
  <section class="card">
    <h2>Kalkulačka</h2>
    <form class="calc" id="calc">
      <label for="skupina">Kto ste
        <select id="skupina">
          <option value="dieta">Dieťa do 6 rokov</option>
          <option value="ztp">Držiteľ preukazu ŤZP alebo invalidný dôchodca</option>
          <option value="dochodca" selected>Starobný alebo predčasný starobný dôchodca</option>
          <option value="iny">Nikto z uvedených</option>
        </select>
      </label>
      <label for="prijem" id="prijem-wrap">Váš dôchodok a príjem
        <select id="prijem">
          <option value="nizky">Dôchodok do {LIM_MES} € mesačne a celkový príjem do {LIM_STV} € za štvrťrok</option>
          <option value="vyssi" selected>Vyšší</option>
        </select>
      </label>
      <label for="suma">Započítateľné doplatky za štvrťrok (€)
        <input id="suma" type="number" inputmode="decimal" min="0" step="0.01" value="45">
      </label>
      <p class="result" id="vysledok" aria-live="polite"></p>
    </form>
    <p class="hint">Orientačný výpočet podľa pravidiel na rok {LIMIT_ROK}. Presnú sumu vám potvrdí vaša zdravotná poisťovňa.</p>
  </section>
  <section class="card tracker" id="tracker">
    <h2>Môj prehľad doplatkov</h2>
    <p class="page-sub">Zapisujte si lieky na predpis, ktoré si kúpite. Spočítame, koľko sa vám za štvrťrok započíta do limitu a koľko vám poisťovňa približne vráti. Údaje zostávajú len v tomto prehliadači.</p>
    <div class="tr-quarter"><button type="button" data-q="-1" aria-label="Predchádzajúci štvrťrok">‹</button><b id="tr-qlabel">–</b><button type="button" data-q="1" aria-label="Ďalší štvrťrok">›</button></div>
    <form class="tr-add" id="tr-add" autocomplete="off">
      <label class="tr-search">Liek
        <input type="search" id="tr-q" placeholder="Začnite písať názov lieku" aria-autocomplete="list" aria-controls="tr-results">
      </label>
      <ul class="tr-results" id="tr-results" role="listbox" hidden></ul>
      <div class="tr-row">
        <label>Balení <input type="number" id="tr-n" min="1" max="99" step="1" value="1" inputmode="numeric"></label>
        <label>Dátum <input type="date" id="tr-d"></label>
        <button type="submit" id="tr-submit" disabled>Pridať</button>
      </div>
      <p class="tr-picked" id="tr-picked" aria-live="polite"></p>
    </form>
    <div class="tr-scan">
      <label class="foto-btn"><input type="file" id="tr-foto" accept="image/*"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 2h12v20l-3-2-3 2-3-2-3 2z"/><path d="M9 7h6M9 11h6M9 15h4"/></svg><span>Odfotiť bloček z lekárne</span></label>
      <small class="foto-note">Lieky a doplatky z bločku prečíta umelá inteligencia, pred uložením ich skontrolujete. Fotku neukladáme.</small>
    </div>
    <div id="tr-scan-out" class="tr-scan-out" aria-live="polite" hidden></div>
    <p class="tr-more"><button type="button" class="linkish" id="tr-mine">Pridať lieky z Mojich liekov</button> · <button type="button" class="linkish" id="tr-manual">Zadať sumu ručne</button></p>
    <ul class="glist tr-list" id="tr-list"></ul>
    <div class="tr-sum" id="tr-sum" aria-live="polite"></div>
    <p class="hint">Pri každom lieku počítame so sumou, ktorá sa podľa zoznamu ministerstva započíta do limitu (doplatok za najlacnejší náhradný liek), platnou v deň, keď ste ho pridali. Poisťovňa počíta podľa skutočných výdajov v lekárni.</p>
  </section>
  <section class="card">
    <h2>Limity na štvrťrok ({LIMIT_ROK})</h2>
    <div class="scroll"><table class="ltable">
      <thead><tr><th>Kto</th><th>Limit</th><th>Podmienka</th></tr></thead>
      <tbody>
        <tr><td>Dieťa do 6 rokov</td><td class="num">0 €</td><td>Bez ohľadu na príjem. Doplatok za najlacnejší náhradný liek sa neplatí už v lekárni.</td></tr>
        <tr><td>Držiteľ preukazu ŤZP, invalidný dôchodca</td><td class="num">0 €</td><td>Dôchodok do {LIM_MES} € mesačne a celkový príjem do {LIM_STV} € za štvrťrok</td></tr>
        <tr><td>Starobný alebo predčasný starobný dôchodca</td><td class="num">0 €</td><td>Dôchodok do {LIM_MES} € mesačne a celkový príjem do {LIM_STV} € za štvrťrok</td></tr>
        <tr><td>Držiteľ preukazu ŤZP, invalidný dôchodca</td><td class="num">12 €</td><td>Pri vyššom príjme</td></tr>
        <tr><td>Starobný alebo predčasný starobný dôchodca</td><td class="num">30 €</td><td>Pri vyššom príjme</td></tr>
      </tbody>
    </table></div>
  </section>
  <section class="prose">
    <h2>Čo sa započítava</h2>
    <p>Do limitu sa nepočíta celý doplatok, ktorý zaplatíte, ale len <strong>doplatok za najlacnejší náhradný liek</strong> s rovnakou účinnou látkou. Ak si vyberiete drahšiu značku, rozdiel platíte sami a poisťovňa vám ho nevráti.</p>
    <p>Na stránke každého lieku na tomto webe nájdete v časti <em>Predpis a úhrada</em> presnú sumu, ktorá sa za jedno balenie započíta do limitu.</p>
    <p>Započítavajú sa lieky, zdravotnícke pomôcky a dietetické potraviny na lekársky predpis, ktoré poisťovňa čiastočne hradí. Voľnopredajné lieky sa nepočítajú.</p>
    <h2>Ako dostanete peniaze späť</h2>
    <ul>
      <li>Poisťovňa doplatky sčíta sama z údajov z lekární, nemusíte posielať bločky ani žiadosť.</li>
      <li>Sumu nad limit vráti do 90 dní po skončení štvrťroka, zvyčajne na bankový účet.</li>
      <li>Ak je preplatok nižší ako 3 €, prenesie sa do ďalšieho štvrťroka.</li>
      <li>Ľudia s nulovým limitom a deti do 6 rokov doplatok za najlacnejší náhradný liek v lekárni vôbec neplatia.</li>
    </ul>
    <p>Poisťovne majú nad rámec zákona vlastné programy, napríklad preplácanie doplatkov deťom. Porovnanie nájdete v prehľade <a href="/vyhody-poistovni/">Ktorá poisťovňa vráti doplatky za lieky</a>.</p>
  </section>"""
    script = """<script>
(function () {
  var f = document.getElementById('calc'); if (!f) return;
  var sk = document.getElementById('skupina'), pr = document.getElementById('prijem'), wrap = document.getElementById('prijem-wrap');
  var su = document.getElementById('suma'), out = document.getElementById('vysledok');
  function eur(n) { return n.toLocaleString('sk-SK', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' €'; }
  function calc() {
    var g = sk.value, low = pr.value === 'nizky', s = parseFloat((su.value || '0').replace(',', '.')) || 0;
    wrap.hidden = (g === 'dieta' || g === 'iny');
    if (g === 'iny') { out.innerHTML = 'Zákonný ochranný limit sa na vás nevzťahuje. Niektoré poisťovne však majú vlastné programy na preplácanie doplatkov.'; return; }
    var limit = g === 'dieta' ? 0 : low ? 0 : (g === 'ztp' ? 12 : 30);
    var back = Math.max(0, s - limit);
    var txt = 'Váš limit je <b>' + eur(limit) + '</b> za štvrťrok. ';
    if (limit === 0) txt += 'Doplatok za najlacnejší náhradný liek by ste nemali platiť už v lekárni.';
    else if (back >= 3) txt += 'Poisťovňa vám vráti približne <b>' + eur(back) + '</b>.';
    else if (back > 0) txt += 'Preplatok ' + eur(back) + ' je nižší ako 3 €, preto sa prenesie do ďalšieho štvrťroka.';
    else txt += 'Limit ste neprekročili, preplatok zatiaľ nevzniká.';
    out.innerHTML = txt;
  }
  f.addEventListener('input', calc); f.addEventListener('change', calc); f.addEventListener('submit', function (e) { e.preventDefault(); });
  calc();
})();
</script>"""
    # v decembri ľudia hľadajú už sumy na nový rok a stránka ich uvádza
    lim_roky = f"{LIMIT_ROK} a {LIMIT_ROK + 1}" if dt.date.today().month == 12 and LIMIT_ROK + 1 in PMMZ else str(LIMIT_ROK)
    write("/ochranny-limit/", page(f"Ochranný limit doplatkov za lieky {lim_roky} – kalkulačka",
                                   f"Koľko vám poisťovňa vráti za doplatky za lieky: limity pre dôchodcov, ŤZP a deti na rok {lim_roky}, čo sa započítava, kalkulačka a prehľad vašich doplatkov.",
                                   "/ochranny-limit/", body, breadcrumb_ld(crumb_items), script + '<script src="/limit.js" defer></script>', alts=alt_paths("limit")))

    # --- lieky podľa ochorenia ---
    def subst_line(s, gs):
        allit = [x for g in gs for x in g["i"] if x["dop"] is not None]
        if not allit:
            return ""
        lo = min(allit, key=lambda x: x["dop"])
        gaps = [sorted_items(g) for g in gs]
        gap = max([it[-1]["dop"] - it[0]["dop"] for it in gaps if len(it) > 1] + [0])
        extra = f' · rozdiel až {eur(gap)}' if gap >= 0.5 else ""
        return (f'<li><div class="gline"><a href="/latka/{esc(subst_slug[s])}/">{esc(s)}</a>'
                f'<span class="mono">od {eur(lo["dop"])}</span>'
                f'<small>{plural_lieky(len(allit))}{extra}</small></div></li>')

    def top_savings(gs, limit=10):
        rows = []
        for g in gs:
            it = sorted_items(g)
            if len(it) > 1 and it[-1]["dop"] - it[0]["dop"] >= 1:
                rows.append((it[-1]["dop"] - it[0]["dop"], g, it[0], it[-1]))
        rows.sort(key=lambda r: -r[0])
        return "".join(
            f'<li><div class="gline"><a href="/liek/{esc(lo["slug"])}/">{esc(g["s"])}</a>'
            f'<span class="mono save">−{eur(gap)}</span>'
            f'<small>{esc(g["f"])}</small>'
            f'<small><a href="/liek/{esc(hi["slug"])}/">{esc(hi["name"])}</a> {eur(hi["dop"])} → '
            f'<a href="/liek/{esc(lo["slug"])}/">{esc(lo["name"])}</a> {eur(lo["dop"])}</small></div></li>'
            for gap, g, lo, hi in rows[:limit])

    cond_cards = []
    for slug, short, title, prefixes, intro in CONDITIONS:
        gs_all = [g for g in groups if any(g["a"].startswith(x) for x in prefixes)]
        if not gs_all:
            continue
        path = f"/choroby/{slug}/"
        items_all = [x for g in gs_all for x in g["i"] if x["dop"] is not None]
        zero_n = sum(1 for x in items_all if x["dop"] == 0)
        substs_all = {g["s"] for g in gs_all}
        sections = []
        for pre in prefixes:
            gs = [g for g in gs_all if g["a"].startswith(pre)]
            if not gs:
                continue
            by_s = defaultdict(list)
            for g in gs:
                by_s[g["s"]].append(g)
            order = sorted(by_s, key=lambda s: (-sum(len(g["i"]) for g in by_s[s]), norm(s)))
            label = COND_LABELS.get(pre) or atc_names.get(pre) or pre
            sections.append(f'<section class="card"><h2>{esc(label)} <small class="mono">{esc(pre)}</small></h2>'
                            f'<ul class="glist">{"".join(subst_line(s, by_s[s]) for s in order)}</ul></section>')
        top = top_savings(gs_all)
        top_html = (f'<section class="card"><h2>Kde ušetríte najviac</h2><p class="hint">Skupiny s rovnakou látkou, '
                    f'silou a balením, v ktorých je rozdiel medzi najdrahšou a najlacnejšou verziou najväčší.</p>'
                    f'<ul class="glist">{top}</ul></section>') if top else ""
        crumb_items = [("Domov", "/"), ("Lieky podľa ochorenia", "/choroby/"), (title, None)]
        desc = (f"{title}: {plural_lieky(len(items_all))} hradených poisťovňou, {len(substs_all)} účinných látok, "
                f"{zero_n} bez doplatku. Porovnajte doplatky a nájdite lacnejšiu alternatívu.")
        body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Lieky podľa ochorenia</p>
    <h1 class="page-h1">{esc(title)}: doplatky a lacnejšie alternatívy</h1>
    <p class="page-sub">{esc(intro)} Liek vždy vyberá lekár. Tu zistíte, koľko doplácate a či existuje lacnejšia verzia s rovnakou látkou.</p>
  </section>
  <div class="stats3 big">
    <div><span>Účinných látok</span><b>{len(substs_all)}</b></div>
    <div><span>Balení v zozname</span><b>{len(items_all)}</b></div>
    <div><span>Bez doplatku</span><b>{zero_n}</b></div>
  </div>
  {top_html}
  {''.join(sections)}
  <p class="hint">Zaradenie liekov vychádza z ATC klasifikácie a je orientačné. Niektoré lieky sa používajú aj pri iných ochoreniach.</p>
  <p><a class="cta" href="/bez-doplatku/">Lieky bez doplatku →</a></p>
{NOTES}"""
        write(path, page(f"{title} – doplatky a lacnejšie alternatívy", desc, path, body, breadcrumb_ld(crumb_items), og=f"/og/choroby/{slug}.jpg"))
        urls.append((path, "0.8"))
        _img = COND_ART.get(slug) or art3d(prefixes[0][0])
        _pct = round(100 * zero_n / len(items_all)) if items_all else 0
        cond_cards.append(f'<li><a href="{path}"><img class="cc-art" src="{_img}" alt="" width="96" height="72" loading="lazy" decoding="async">'
                          f'<span class="cc-tx"><strong>{esc(short[:1].upper() + short[1:])}</strong>'
                          f'<span>{len(substs_all)} látok · {plural_lieky(len(items_all))}</span>'
                          f'<span class="cc-bar" style="--p:{_pct}%"><i></i></span><small>{zero_n} bez doplatku · {_pct} %</small></span></a></li>')
    crumb_items = [("Domov", "/"), ("Lieky podľa ochorenia", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Prehľad</p>
    <h1 class="page-h1">Lieky podľa ochorenia</h1>
    <p class="page-sub">Vyberte oblasť a porovnajte doplatky za lieky hradené poisťovňou. Pri každej látke vidíte najnižší doplatok a rozdiel medzi najdrahšou a najlacnejšou verziou.</p>
  </section>
  <ul class="cond-grid">{''.join(cond_cards)}</ul>"""
    write("/choroby/", page("Lieky podľa ochorenia – doplatky", "Lieky na tlak, cholesterol, cukrovku, štítnu žľazu a ďalšie ochorenia: porovnanie doplatkov a lacnejšie alternatívy.", "/choroby/", body, breadcrumb_ld(crumb_items)))
    urls.append(("/choroby/", "0.8"))

    # --- lieky bez doplatku ---
    zero_by_l1 = defaultdict(lambda: defaultdict(list))
    for g, p in products:
        if p["dop"] == 0:
            zero_by_l1[g["a"][:1]][g["s"]].append((g, p))
    blocks = []
    for code in sorted(zero_by_l1):
        substs = zero_by_l1[code]
        n = sum(len(v) for v in substs.values())
        inner = "".join(
            f'<li><h3><a href="/latka/{esc(subst_slug[s])}/">{esc(s)}</a></h3>' + "".join(
                f'<div class="gline"><a href="/liek/{esc(p["slug"])}/">{esc(p["name"])}</a><span class="mono">0,00 €</span>'
                f'<small>{esc(short_pack(p["pack"]))}</small></div>' for g, p in sorted(substs[s], key=lambda t: norm(t[1]["name"])))
            + "</li>" for s in sorted(substs, key=norm))
        blocks.append(f'<details class="zero-group"><summary><img class="zg-art" src="{art3d(code[:1])}" alt="" width="64" height="48" loading="lazy" decoding="async"><span>{esc(atc_names.get(code, code))}</span>'
                      f'<small>{plural_lieky(n)}</small></summary><ul class="glist">{inner}</ul></details>')
    zero_total = sum(1 for _, p in products if p["dop"] == 0)
    crumb_items = [("Domov", "/"), ("Lieky bez doplatku", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Zoznam platný od {esc(PLATNOST)}</p>
    <h1 class="page-h1">Lieky bez doplatku</h1>
    <p class="page-sub">{plural_lieky(zero_total)} poisťovňa hradí v plnej výške, v lekárni za ne nedoplácate nič. Ak užívate liek s doplatkom, pozrite sa, či v jeho skupine nie je verzia bez doplatku, a opýtajte sa lekára alebo lekárnika.</p>
  </section>
  <input class="filter" type="search" placeholder="Filtrovať podľa názvu alebo látky" aria-label="Filtrovať" data-filter=".zero-group">
  {''.join(blocks)}
  <p class="hint">Na lieky na predpis bez doplatku stále potrebujete recept. Niektoré majú preskripčné alebo indikačné obmedzenie, podrobnosti nájdete na stránke lieku.</p>"""
    script = FILTER_JS
    write("/bez-doplatku/", page(f"Lieky bez doplatku ({zero_total}) – plne hradené poisťovňou",
                                 f"Zoznam {plural_lieky(zero_total)} bez doplatku, ktoré zdravotná poisťovňa hradí v plnej výške, rozdelený podľa skupín a účinných látok.",
                                 "/bez-doplatku/", body, breadcrumb_ld(crumb_items), script))
    urls.append(("/bez-doplatku/", "0.8"))

    # --- štatistiky a trendy ---
    months = []  # (iso, priemerný doplatok, počet, bez doplatku)
    for iso, prices in history:
        vals = [v[2] for v in prices.values() if v and v[2] is not None]
        if vals:
            months.append((iso, sum(vals) / len(vals), len(vals), sum(1 for v in vals if v == 0)))
    stats_html = ""
    if len(months) >= 2:
        avg_chart = history_chart([(m[0], round(m[1], 2)) for m in months], aria="Priemerný doplatok za balenie")
        zero_chart = history_chart([(m[0], m[3]) for m in months], unit="", aria="Počet liekov bez doplatku")
        cnt_chart = history_chart([(m[0], m[2]) for m in months], unit="", aria="Počet liekov v zozname")
        f0, l0 = months[0], months[-1]
        stats_html = f"""
  <section class="card">
    <h2>Priemerný doplatok za balenie</h2>
    {avg_chart}
    <div class="stats3">
      <div><span>{MESIACE[int(f0[0][5:7]) - 1]} {f0[0][:4]}</span><b>{eur(f0[1])}</b></div>
      <div><span>{MESIACE[int(l0[0][5:7]) - 1]} {l0[0][:4]}</span><b>{eur(l0[1])}</b></div>
      <div><span>Zmena</span><b>{'+' if l0[1] >= f0[1] else '−'}{eur(abs(l0[1] - f0[1]))}</b></div>
    </div>
    <p class="hint">Jednoduchý priemer maximálnych doplatkov všetkých balení v zozname ministerstva, bez ohľadu na to, koľko sa ich predá.</p>
  </section>
  <section class="card">
    <h2>Lieky bez doplatku</h2>
    {zero_chart}
    <p class="hint">Počet balení, ktoré poisťovňa hradí v plnej výške. Teraz {l0[3]} z {l0[2]} ({l0[3] / l0[2] * 100:.0f} %).</p>
  </section>
  <section class="card">
    <h2>Počet liekov v zozname</h2>
    {cnt_chart}
  </section>"""
    # najväčšie zmeny za 12 mesiacov
    movers_html = ""
    if history:
        cur_m = cur_iso[:7] if cur_iso else history[-1][0][:7]
        cy, cm = int(cur_m[:4]), int(cur_m[5:7])
        target = f"{cy - 1}-{cm:02d}-01"
        base = next((h for h in history if h[0] == target), None) or history[0]
        ups_y, downs_y = [], []
        for g, p in products:
            old = base[1].get(p["kod"])
            if not old or old[2] is None or p["dop"] is None:
                continue
            if p["konc"] is None or p["konc"] > 150 or max(old[2], p["dop"]) > 60 or p.get("su") in ("A", "AS"):
                continue  # drahé a nemocničné lieky by zoznam skreslili
            d = round(p["dop"] - old[2], 2)
            if abs(d) >= 0.5:
                (ups_y if d > 0 else downs_y).append((d, g, p, old[2]))
        ups_y.sort(key=lambda t: -t[0])
        downs_y.sort(key=lambda t: t[0])

        def mv(lst, cls):
            return "".join(
                f'<li><div class="gline"><a href="/liek/{esc(p["slug"])}/">{esc(p["name"])}</a>'
                f'<span class="mono {cls}">{"+" if d > 0 else "−"}{eur(abs(d))}</span>'
                f'<small>{esc(short_pack(p["pack"]))} · {eur(o)} → {eur(p["dop"])}</small></div></li>' for d, g, p, o in lst[:15])
        since = f"{MESIACE[int(base[0][5:7]) - 1]} {base[0][:4]}"
        movers_html = f"""
  <section class="card"><h2>Najväčšie zdraženia od {since}</h2><p class="hint">Zvýšenie doplatku o 0,50 € a viac: {plural_lieky(len(ups_y))}. Bežné lieky s konečnou cenou do 150 €.</p><ul class="glist">{mv(ups_y, "up") or "<li>Žiadne.</li>"}</ul></section>
  <section class="card"><h2>Najväčšie zlacnenia od {since}</h2><p class="hint">Zníženie doplatku o 0,50 € a viac: {plural_lieky(len(downs_y))}. Bežné lieky s konečnou cenou do 150 €.</p><ul class="glist">{mv(downs_y, "down") or "<li>Žiadne.</li>"}</ul></section>"""
    # podľa skupín
    l1_rows = []
    for code in lvl1:
        its = [p for g, p in products if g["a"].startswith(code) and p["dop"] is not None]
        if not its:
            continue
        l1_rows.append((atc_names[code], code, len(its), sum(p["dop"] for p in its) / len(its),
                        sum(1 for p in its if p["dop"] == 0) / len(its) * 100))
    l1_rows.sort(key=lambda r: -r[2])
    tbl = "".join(f'<tr><td><a href="/skupina/{c.lower()}/">{esc(n)}</a></td><td class="num">{k}</td>'
                  f'<td class="num">{eur(a)}</td><td class="num">{z:.0f} %</td></tr>' for n, c, k, a, z in l1_rows)
    n_vyp = sum(1 for _, p in products if vyp.get(p["kod"], {}).get("stav") in ("R", "Z"))
    gap_list = []
    for g in groups:
        it = sorted_items(g)
        if len(it) > 1:
            gap_list.append(it[-1]["dop"] - it[0]["dop"])
    crumb_items = [("Domov", "/"), ("Štatistiky", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Údaje k {esc(PLATNOST)}</p>
    <h1 class="page-h1">Doplatky za lieky v číslach</h1>
    <p class="page-sub">Ako sa vyvíjajú doplatky za lieky hradené poisťovňou podľa mesačných zoznamov ministerstva zdravotníctva. Údaje môžete citovať so zdrojom doplatkyliekov.sk.</p>
  </section>
  <div class="stats3 big">
    <div><span>Balení v zozname</span><b>{len(products)}</b></div>
    <div><span>Bez doplatku</span><b>{zero_total}</b></div>
    <div><span>Prerušené dodávky</span><b>{n_vyp}</b></div>
  </div>
  <div class="stats3 big">
    <div><span>Skupín s výberom</span><b>{len(gap_list)}</b></div>
    <div><span>Rozdiel ≥ 5 €</span><b>{sum(1 for x in gap_list if x >= 5)}</b></div>
    <div><span>Rozdiel ≥ 10 €</span><b>{sum(1 for x in gap_list if x >= 10)}</b></div>
  </div>
  {stats_html}
  {movers_html}
  <section class="card">
    <h2>Podľa skupín liečiv</h2>
    <div class="scroll"><table class="ltable">
      <thead><tr><th>Skupina</th><th>Balení</th><th>Priemerný doplatok</th><th>Bez doplatku</th></tr></thead>
      <tbody>{tbl}</tbody>
    </table></div>
  </section>
  <p class="hint">Skupina s výberom = lieky s rovnakou účinnou látkou, silou a veľkosťou balenia, z ktorých si pacient môže vybrať. Rozdiel = medzi najvyšším a najnižším doplatkom v skupine. Pre médiá: <a href="mailto:{CONTACT}">{CONTACT}</a>.</p>"""
    write("/statistiky/", page("Doplatky za lieky v číslach – štatistiky a trendy",
                               f"Vývoj doplatkov za lieky na Slovensku: priemerný doplatok, lieky bez doplatku, najväčšie zdraženia a zlacnenia. Údaje k {PLATNOST}.",
                               "/statistiky/", body, breadcrumb_ld(crumb_items)))
    urls.append(("/statistiky/", "0.7"))

    # --- adresy liekov pre zdieľaný zoznam (Moje lieky) ---
    (SITE / "slugs.json").write_text(json.dumps({p["kod"]: p["slug"] for _, p in products}, separators=(",", ":")),
                                     encoding="utf-8")

    # --- história doplatkov pre graf v Moje lieky: /hist/<n>.json, n = súčet kódov znakov kódu % 32 (rovnako v moje2.js) ---
    if history:
        hist_months = [h[0][:7] for h in history]
        shards = defaultdict(dict)
        for g in groups:
            kods = [it["kod"] for it in g["i"]]
            mins = []
            for _, prices in history:
                vals = [prices[k][2] for k in kods if k in prices and prices[k][2] is not None]
                mins.append(round(min(vals), 2) if vals else None)
            for k in kods:
                own = [(prices[k][2] if k in prices else None) for _, prices in history]
                shards[sum(ord(c) for c in k) % 32][k] = [own, mins]
        hdir = SITE / "hist"
        hdir.mkdir(parents=True, exist_ok=True)
        for n in range(32):
            (hdir / f"{n}.json").write_text(json.dumps({"m": hist_months, "k": shards.get(n, {})}, separators=(",", ":")), encoding="utf-8")

    # --- príbalové letáky (scripts/build_pil.py) → /pil/<n>.json, /pil/map.json ---
    import gzip as _gz
    pil_dir = DATA / "pil"
    if (DATA / "pil_map.json").exists() and pil_dir.exists():
        (SITE / "pil").mkdir(parents=True, exist_ok=True)
        for f in pil_dir.glob("*.json.gz"):
            (SITE / "pil" / f.name[:-3]).write_bytes(_gz.decompress(f.read_bytes()))
        shutil.copyfile(DATA / "pil_map.json", SITE / "pil" / "map.json")

    # --- alerts.json pre Moje lieky ---
    alert_items = {}
    for g, p in products:
        a = {}
        c = next_change(p)
        if c and (c["gone"] or (c["diff"] is not None and abs(c["diff"]) >= 0.01)):
            a["n"] = None if c["gone"] else c["dop"]
        st = vyp.get(p["kod"])
        if st:
            a["v"] = [st["stav"], st["od"]]
        if a:
            alert_items[p["kod"]] = a
    (SITE / "alerts.json").write_text(json.dumps({
        "platnost": cur_iso, "next": nxt["platnostIso"] if nxt else None,
        "vypadkyDatum": vyp_all.get("datum"), "items": alert_items}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # --- Moje lieky ---
    crumb_items = [("Domov", "/"), ("Moje lieky", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Uložené len vo vašom prehliadači</p>
    <h1 class="page-h1">Moje lieky</h1>
    <p class="page-sub">Prehľad liekov, ktoré užívate: aktuálny doplatok, lacnejšia alternatíva, zmeny od budúceho mesiaca a výpadky dodávok. Zoznam nikam neposielame, zostáva v tomto zariadení.</p>
  </section>
  <div class="print-only print-head"><b>Zoznam užívaných liekov</b><span id="print-date"></span><span>doplatkyliekov.sk · údaje zo zoznamu MZ SR platného od {esc(PLATNOST)}</span></div>
  <div id="mine-oznamy" hidden></div>
  <section id="moje-root" aria-live="polite"><p class="page-sub">Načítavam…</p></section>
  <div class="mine-tools" id="mine-tools" hidden>
    <button type="button" id="mine-print">Vytlačiť pre lekára</button>
    <button type="button" id="mine-share">Zdieľať zoznam</button>
    <button type="button" id="mine-wallet">Kartička do peňaženky</button>
    <button type="button" id="mine-ics" hidden>Pripomienky do kalendára</button>
    <button type="button" id="mine-brag" hidden>Zdieľať moju úsporu</button>
    <a href="/ochranny-limit/#tracker">Prehľad doplatkov pre ochranný limit</a>
    <p class="form-msg" id="mine-tools-msg" aria-live="polite"></p>
  </div>
  <div id="wallet-print" class="wallet-print" aria-hidden="true"></div>
  <div class="mine-extras" id="mine-extras" hidden>
    <section class="card" id="mine-chart" hidden>
      <h2>Ročný prehľad doplatkov</h2>
      <div class="mc-body"><p class="hint">Načítavam históriu…</p></div>
    </section>
    <section class="card" id="check-card">
      <h2>{IC["spark"]}AI kontrola mojich liekov</h2>
      <p class="page-sub">Umelá inteligencia prejde celý zoznam: kde môžete ušetriť, čo sa od budúceho mesiaca mení, čo má výpadok a na čo sa opýtať lekára. Výsledok si môžete vytlačiť a vziať k lekárovi.</p>
      <div class="mine-tools"><button type="button" id="mine-check">Skontrolovať moje lieky</button><button type="button" id="mine-check-print" hidden>Vytlačiť pre lekára</button></div>
      <div id="mine-check-out" class="check-out" aria-live="polite" hidden></div>
      <p class="hint">Na kontrolu sa pošlú len kódy liekov a dávkovanie, bez mena. Neukladáme ich.</p>
    </section>
    <section class="card" id="sos-card">
      <h2>Karta liekov pre núdzu</h2>
      <p class="page-sub">Vytvorte si obrázok so zoznamom liekov a dôležitými údajmi a nastavte si ho ako tapetu uzamknutej obrazovky. Záchranár alebo lekár ho uvidí aj bez odomknutia telefónu.</p>
      <form id="sos-form" class="sos-form">
        <label>Meno <input name="meno" maxlength="60" autocomplete="name"></label>
        <label>Rok narodenia <input name="nar" maxlength="10" inputmode="numeric"></label>
        <label>Krvná skupina <input name="krv" maxlength="10" placeholder="napr. A Rh+"></label>
        <label class="wide">Alergie <input name="alergie" maxlength="200" placeholder="napr. penicilín"></label>
        <label class="wide">Ochorenia <input name="diag" maxlength="200" placeholder="napr. cukrovka, vysoký tlak"></label>
        <label class="wide">Kontakt v núdzi <input name="kontakt" maxlength="200" placeholder="napr. dcéra Jana, 0900 123 456" autocomplete="off"></label>
        <div class="wide mine-tools"><button type="submit">Vytvoriť obrázok karty</button></div>
        <p class="form-msg wide" id="sos-msg" aria-live="polite"></p>
      </form>
      <div id="sos-preview" class="sos-preview" hidden></div>
      <p class="hint">Všetky polia sú nepovinné. Údaje aj obrázok zostávajú len v tomto zariadení, nikam ich neposielame. Ako tapetu ho nastavíte v Nastaveniach telefónu (Tapeta → Uzamknutá obrazovka). Po zmene liekov si kartu vytvorte znova.</p>
    </section>
  </div>
  <div id="moje-rest" hidden>
  <section class="card" id="sync-card">
    <h2>Prepojiť s ďalším zariadením</h2>
    <div class="sync-body"></div>
    <p class="form-msg" aria-live="polite"></p>
  </section>
{alert_form(None, "Upozornenia e-mailom")}
  <section class="card" id="push-card" hidden>
    <h2>Upozornenia v telefóne</h2>
    <p class="page-sub">Notifikácia príde v čase užitia, ktorý si nastavíte pri lieku, a keď sa zmení doplatok, výrobca ohlási výpadok, pribudne lacnejšia alternatíva alebo vám o pár dní dôjde balenie. Funguje bez e-mailu, len na tomto zariadení.</p>
    <label class="consent"><input type="checkbox" id="push-consent"> <span>Súhlasím, aby sa zoznam mojich liekov, časy užitia, dávkovanie a dátumy, kedy mi dôjdu, uložili na zasielanie notifikácií podľa <a href="/ochrana-sukromia/#notifikacie">zásad ochrany súkromia</a>.</span></label>
    <div class="mine-tools"><button type="button" id="push-on">Zapnúť notifikácie</button><button type="button" id="push-off" hidden>Vypnúť notifikácie</button></div>
    <p class="form-msg" aria-live="polite"></p>
  </section>
  <section class="card install-card" id="install-card" hidden>
    <h2>Doplatky ako aplikácia v mobile</h2>
    <p class="page-sub" id="install-text">Pridajte si web na plochu telefónu. Otvorí sa ako aplikácia a Moje lieky budete mať vždy po ruke, aj bez internetu.</p>
    <button type="button" id="install-btn" hidden>Nainštalovať aplikáciu</button>
  </section>
  </div>"""
    write("/moje-lieky/", page("Moje lieky – sledovanie doplatkov", "Uložte si lieky, ktoré užívate, a sledujte ich doplatky, zmeny a výpadky na jednom mieste.", "/moje-lieky/", body, breadcrumb_ld(crumb_items),
                               script='<script src="/moje2.js" defer></script><script src="/qr.js" defer></script><script src="/sync.js" defer></script>'))

    # --- čísla do textov ---
    gap_groups = 0
    for g in groups:
        it = sorted_items(g)
        if len(it) > 1 and it[-1]["dop"] - it[0]["dop"] >= 1:
            gap_groups += 1
    zero_cnt = sum(1 for _, p in products if p["dop"] == 0)

    # --- O nás ---
    crumb_items = [("Domov", "/"), ("O nás", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">O projekte</p>
    <h1 class="page-h1">Prečo vznikol doplatkyliekov.sk</h1>
  </section>
  <section class="article">
    <p>Za rovnaký liek môžete v lekárni doplácať veľmi rozdielne sumy. Rozhoduje to, ktorú značku si vyberiete. Údaje o doplatkoch síce zverejňuje Ministerstvo zdravotníctva SR, ale ako rozsiahle tabuľky, v ktorých sa bežný človek ťažko vyzná. Tento web ich prekladá do zrozumiteľnej podoby.</p>
    <p>V aktuálnom zozname je {plural_lieky(len(products))} hradených poisťovňou. Pri {gap_groups} skupinách liekov s rovnakou látkou, silou a balením ušetríte výberom lacnejšej verzie aspoň 1&nbsp;€ na balení a {zero_cnt} balení je úplne bez doplatku.</p>
    <h2>Odkiaľ sú údaje</h2>
    <ul>
      <li><strong>Zoznam kategorizovaných liekov</strong> Ministerstva zdravotníctva SR: ceny, úhrady poisťovní, doplatky, preskripčné a indikačné obmedzenia. Ministerstvo ho vydáva každý mesiac a my ho sťahujeme automaticky, vrátane zoznamu na budúci mesiac, keď je zverejnený.</li>
      <li><strong>Hlásenia o dodávkach liekov</strong> Štátneho ústavu pre kontrolu liečiv (ŠÚKL): prerušenia, ukončenia a obnovenia dodávok. Kontrolujeme ich každý deň.</li>
    </ul>
    <h2>Nezávislosť</h2>
    <p>Web nie je prepojený so žiadnym výrobcom liekov, lekárňou ani zdravotnou poisťovňou. Poradie liekov určuje výlučne výška doplatku. Ak niekedy na webe pribudnú odkazy na internetové lekárne, budú zreteľne označené a na poradie liekov nebudú mať vplyv.</p>
    <h2>Nie je to reklama na lieky</h2>
    <p>Web preberá úradné údaje o cenách a úhradách v nezmenenej podobe a zobrazuje všetky hradené lieky rovnako. Neobsahuje propagačné tvrdenia o účinku liekov a výrobcovia ani lekárne zaň neplatia. Reklama na lieky viazané na lekársky predpis a na lieky hradené z verejného zdravotného poistenia je voči verejnosti zakázaná (zákon č. 147/2001 Z. z. o reklame), preto takúto reklamu na webe nikdy nezverejníme.</p>
    <h2>Dôležité upozornenie</h2>
    <p>Údaje majú informačný charakter. Doplatok v zozname je maximálny a lekáreň môže dať zľavu. O zmene lieku sa vždy poraďte s lekárom alebo lekárnikom. Ak nájdete chybu, napíšte nám na <a href="mailto:{CONTACT}">{CONTACT}</a>.</p>
    <p>Prevádzkovateľ: {esc(OPERATOR + OPERATOR_INFO)}.</p>
  </section>"""
    body = body.replace("    <h2>Nezávislosť</h2>", '    <p>Podrobne: <a href="/ako-pocitame/">Ako počítame doplatky a náhrady</a>.</p>\n    <h2>Nezávislosť</h2>', 1)
    write("/o-nas/", page("O nás – doplatkyliekov.sk", "Kto prevádzkuje doplatkyliekov.sk, odkiaľ sú údaje o doplatkoch za lieky a ako často ich aktualizujeme.", "/o-nas/", body, breadcrumb_ld(crumb_items)))

    # --- Ako počítame (metodika a zdroje; 8. 12. 2026 po novembrovom core update – dôveryhodnosť pre zdravotnícky obsah) ---
    crumb_items = [("Domov", "/"), ("O nás", "/o-nas/"), ("Ako počítame", None)]
    if REVIEWER:
        review_html = (f"<p>Metodiku a texty na webe odborne skontroloval(a) <strong>{esc(REVIEWER[0])}</strong>, {esc(REVIEWER[1])}. "
                       f"Posledná kontrola: {sk_date(BUILD_ISO)}.</p>")
    else:
        review_html = ("<p>Web zatiaľ nemá odborného garanta. Údaje preberáme z úradných zoznamov bez úprav a texty o zámene liekov "
                       "vychádzajú z platných pravidiel výdaja. Ak ste farmaceut alebo lekár a chcete obsah skontrolovať, "
                       f'napíšte nám na <a href="mailto:{CONTACT}">{CONTACT}</a>.</p>')
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Metodika</p>
    <h1 class="page-h1">Ako počítame doplatky a náhrady</h1>
    <p class="page-sub">Odkiaľ sú čísla na webe, ako vyberáme lacnejšiu náhradu a ako často údaje aktualizujeme.</p>
  </section>
  <section class="article">
    <h2>Zdroje údajov</h2>
    <ul>
      <li><strong>Zoznam kategorizovaných liekov</strong> Ministerstva zdravotníctva SR (<a href="https://www.health.gov.sk/odbornik/kategorizacia-a-cenotvorba/kategorizacia-liekov/zoznam-kategorizovanych-liekov/" rel="noopener">health.gov.sk</a>): konečná cena, úhrada poisťovne, doplatok pacienta, skupiny zameniteľných liekov, preskripčné a indikačné obmedzenia. Aktuálny zoznam platí od {esc(PLATNOST)}.</li>
      <li><strong>Register liekov ŠÚKL</strong>: spôsob výdaja (na predpis, bez predpisu) a odkazy na písomnú informáciu pre používateľa a súhrn charakteristických vlastností lieku (SPC).</li>
      <li><strong>Hlásenia ŠÚKL o dodávkach</strong>: prerušenia a ukončenia dodávok liekov, a <strong>bezpečnostné oznamy ŠÚKL</strong>: stiahnutia z trhu a oznamy pre zdravotníkov (DHPC).</li>
      <li><strong>Zoznamy MZ SR</strong> zdravotníckych pomôcok a dietetických potravín a sumy ochranného limitu podľa zákona č. 363/2011 Z. z.</li>
    </ul>
    <h2>Ako počítame doplatok</h2>
    <p>Doplatok je rozdiel medzi konečnou cenou lieku a sumou, ktorú hradí zdravotná poisťovňa. Preberáme ho zo zoznamu ministerstva bez úprav. Je to <strong>maximálna</strong> suma: lekáreň môže dať zľavu, takže zaplatíte rovnako alebo menej. Ak patríte medzi poistencov s <a href="/ochranny-limit/">ochranným limitom</a>, po jeho prekročení vám poisťovňa doplatky vráti.</p>
    <h2>Ako vyberáme lacnejšiu náhradu</h2>
    <p>Porovnávame len lieky z tej istej skupiny v zozname ministerstva: s rovnakou účinnou látkou, cestou podania, silou a porovnateľnou veľkosťou balenia. Takéto lieky poisťovňa hradí rovnakou sumou a líšia sa len doplatkom. Ako náhradu ukážeme liek s najnižším doplatkom v skupine. Lieky s inou silou alebo inou látkou nikdy neoznačujeme ako náhradu, o takej zmene rozhoduje lekár.</p>
    <p>Lekárnik môže vydať liek s rovnakou látkou od iného výrobcu, ak lekár na recepte nevyznačil, že liek sa nesmie zamieňať. Lieky sa môžu líšiť pomocnými látkami, vzhľadom a balením. Pri pochybnostiach sa poraďte s lekárom alebo lekárnikom.</p>
    <h2>Ročná úspora</h2>
    <p>Pri liekoch na dlhodobé užívanie ukazujeme, koľko ušetríte za rok, ak užívate jedno balenie mesačne (rozdiel v doplatku × 12). Pri antibiotikách, liekoch proti bolesti a ďalších liekoch na krátkodobé užívanie ročnú úsporu neuvádzame.</p>
    <h2>Ako často aktualizujeme</h2>
    <p>Zoznam ministerstva kontrolujeme automaticky každý deň ráno. Nový mesačný zoznam sa na webe prejaví v deň, keď začne platiť; ak je zverejnený vopred, ukážeme aj budúce zmeny doplatkov. Hlásenia ŠÚKL o dodávkach kontrolujeme denne, register liekov mesačne. Pri každom lieku uvádzame, podľa ktorého zoznamu je jeho doplatok a kedy bola stránka naposledy aktualizovaná.</p>
    <h2>Odborná kontrola</h2>
    {review_html}
    <h2>Chyby a opravy</h2>
    <p>Ak nájdete nesprávny údaj, napíšte nám na <a href="mailto:{CONTACT}">{CONTACT}</a>. Chybu opravíme spravidla do jedného pracovného dňa. Údaje majú informačný charakter a nenahrádzajú radu lekára ani lekárnika.</p>
    <p>Prevádzkovateľ: {esc(OPERATOR + OPERATOR_INFO)}. Pozrite aj <a href="/o-nas/">O nás</a>.</p>
  </section>"""
    about_ld = {"@context": "https://schema.org", "@type": "WebPage", "name": "Ako počítame doplatky a náhrady", "url": BASE + "/ako-pocitame/",
                "inLanguage": "sk", "dateModified": BUILD_ISO,
                "publisher": {"@type": "Organization", "name": OPERATOR, "url": BASE + "/", "email": CONTACT}}
    if REVIEWER:
        about_ld["reviewedBy"] = {"@type": "Person", "name": REVIEWER[0], "jobTitle": REVIEWER[1]}
    write("/ako-pocitame/", page("Ako počítame doplatky a lacnejšie náhrady – metodika a zdroje",
                                 "Odkiaľ sú údaje o doplatkoch za lieky (MZ SR, ŠÚKL), ako vyberáme lacnejšiu náhradu s rovnakou látkou a ako často údaje aktualizujeme.",
                                 "/ako-pocitame/", body, [breadcrumb_ld(crumb_items), about_ld]))
    urls.append(("/ako-pocitame/", "0.4"))

    # --- Kontakt ---
    crumb_items = [("Domov", "/"), ("Kontakt", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Kontakt</p>
    <h1 class="page-h1">Napíšte nám</h1>
    <p class="page-sub">Našli ste chybu v údajoch, máte nápad na zlepšenie alebo otázku k webu? Ozvite sa. Podnet pošlete aj <a href="/podnet/">anonymným formulárom</a>.</p>
  </section>
  <section class="card">
    <dl class="facts-dl">
      <dt>E-mail</dt><dd><span class="mono" style="user-select:all">{CONTACT}</span><small>Odpovedáme spravidla do niekoľkých pracovných dní.</small></dd>
      <dt>Prevádzkovateľ</dt><dd>{esc(OPERATOR + OPERATOR_INFO)}</dd>
    </dl>
    <p class="hint">Na otázky o vašej liečbe, dávkovaní či vhodnosti lieku nevieme odpovedať. S tými sa obráťte na svojho lekára alebo lekárnika.</p>
  </section>"""
    write("/kontakt/", page("Kontakt – doplatkyliekov.sk", "Kontakt na prevádzkovateľa webu doplatkyliekov.sk.", "/kontakt/", body, breadcrumb_ld(crumb_items)))

    # --- Podnet na zlepšenie (web aj appka) ---
    # odosiela sa na spoločnú adresu mestovcislach.sk/api/podnet, tam je kľúč na e-maily aj ochrana pred zneužitím
    crumb_items = [("Domov", "/"), ("Nahlásiť podnet", None)]
    druhy = "".join(f'<label><input type="radio" name="druh" value="{d}"{" checked" if i == 0 else ""}><span>{d}</span></label>'
                    for i, d in enumerate(["Nápad na zlepšenie", "Niečo nefunguje", "Nesprávny údaj", "Niečo iné"]))
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Web aj aplikácia</p>
    <h1 class="page-h1">Čo máme zlepšiť?</h1>
    <p class="page-sub">Chýba vám liek alebo funkcia, niečo nefunguje alebo máte nápad? Napíšte nám. Čítame každý podnet.</p>
  </section>
  <form class="card pf" id="pf" novalidate>
    <fieldset><legend>O čo ide</legend><div class="pf-druhy">{druhy}</div></fieldset>
    <div><label class="pf-l" for="pf-text">Váš podnet</label>
    <textarea id="pf-text" name="text" rows="6" maxlength="1500" required aria-describedby="pf-pozn" placeholder="Napríklad: v Mojich liekoch by som chcel zoradiť lieky podľa ceny."></textarea></div>
    <p class="pf-z" hidden>Podnet sa týka stránky <b></b> <button type="button">Netýka sa jej</button></p>
    <label class="pf-pasca" aria-hidden="true">Web <input name="web" tabindex="-1" autocomplete="off"></label>
    <button class="pf-tl" type="submit">Odoslať podnet</button>
    <p class="pf-stav" role="status" aria-live="polite"></p>
    <p class="hint" id="pf-pozn">Podnet je anonymný. Nepíšte doň, prosím, mená, kontakty ani údaje o svojom zdraví. Na otázky o liečbe nevieme odpovedať, s tými sa obráťte na lekára alebo lekárnika. Ak chcete odpoveď, napíšte nám na <a href="mailto:{CONTACT}">{CONTACT}</a>. <a href="/ochrana-sukromia/#podnet">Čo sa s podnetom stane</a>.</p>
  </form>"""
    write("/podnet/", page("Nahlásiť podnet – doplatkyliekov.sk", "Čo máme na webe alebo v aplikácii Doplatky liekov zlepšiť? Pošlite nám nápad, chybu alebo nesprávny údaj. Bez registrácie a anonymne.",
                           "/podnet/", body, breadcrumb_ld(crumb_items), script=PODNET_JS))

    # --- Ochrana súkromia ---
    crumb_items = [("Domov", "/"), ("Ochrana súkromia", None)]
    today_sk = sk_date(dt.date.today().isoformat())
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Zásady ochrany osobných údajov</p>
    <h1 class="page-h1">Ochrana súkromia</h1>
    <p class="page-sub">Platné od {today_sk}. Stručne: nepoužívame reklamné ani sledovacie cookies a osobné údaje spracúvame len vtedy, ak sa sami prihlásite na upozornenia e-mailom.</p>
  </section>
  <section class="article">
    <h2>Kto spracúva údaje</h2>
    <p>Prevádzkovateľom webu doplatkyliekov.sk a prevádzkovateľom osobných údajov je {esc(OPERATOR + OPERATOR_INFO)}, kontakt: <a href="mailto:{CONTACT}">{CONTACT}</a>.</p>
    <h2>Prehliadanie webu</h2>
    <p>Web nepoužíva cookies ani iné nástroje na sledovanie alebo reklamu. Návštevnosť meriame službou Cloudflare Web Analytics, ktorá nepoužíva cookies, neukladá nič do vášho zariadenia, nevytvára profily návštevníkov a poskytuje nám len súhrnné údaje (napríklad počet zobrazení stránok). Keď vyhľadávanie lieku, pomôcky alebo potraviny nič nenájde, uložíme anonymne len hľadaný výraz a počet za mesiac (bez IP adresy, času či iného údaju o vás), aby sme vedeli doplniť, čo na webe chýba; výrazy podobné e-mailu alebo dlhému číslu sa neukladajú. Rovnako anonymne počítame odpovede na otázku „Pomohla vám táto stránka?“ (len kód lieku a áno/nie). Hosting zabezpečuje Cloudflare, Inc., ktorý pri doručovaní stránok technicky spracúva IP adresy na zabezpečenie a ochranu pred útokmi. V kvíze Nočná lekáreň počítame len to, koľko hier sa za mesiac spustilo a dohralo, bez odpovedí a bez údajov o vás.</p>
    <h2>Údaje uložené vo vašom zariadení</h2>
    <p>Niektoré funkcie, o ktoré sami požiadate, si ukladajú údaje do úložiska vášho prehliadača (localStorage). Ide o ukladanie nevyhnutné na poskytnutie funkcie, ktorú výslovne požadujete, preto podľa § 109 ods. 8 zákona č. 452/2021 Z. z. o elektronických komunikáciách nevyžaduje súhlas. Tieto údaje zostávajú vo vašom zariadení, neodosielame ich a nemáme k nim prístup.</p>
    <div class="scroll"><table class="ltable">
      <thead><tr><th>Názov</th><th>Na čo slúži</th><th>Kedy vznikne</th></tr></thead>
      <tbody>
        <tr><td class="mono">mojeLieky.v1</td><td>zoznam vašich liekov a dávkovanie</td><td>keď uložíte liek do Mojich liekov</td></tr>
        <tr><td class="mono">mojeLieky.karta.*</td><td>údaje karty liekov pre núdzu (meno, alergie, ochorenia, kontakt)</td><td>keď vyplníte kartu liekov pre núdzu</td></tr>
        <tr><td class="mono">mojeLieky.profily.v1, mojeLieky.v1.*</td><td>mená a zoznamy liekov ďalších členov rodiny</td><td>keď pridáte člena rodiny v Mojich liekoch</td></tr>
        <tr><td class="mono">limitTracker.v1, limitSettings.v1</td><td>váš prehľad doplatkov a nastavenie kalkulačky ochranného limitu</td><td>keď zapíšete nákup</td></tr>
        <tr><td class="mono">zobrazenie.v1</td><td>farebný režim, veľkosť písma a režim pre slabozrakých</td><td>keď zmeníte zobrazenie</td></tr>
        <tr><td class="mono">push.v1</td><td>identifikátor zariadenia pre notifikácie</td><td>keď zapnete notifikácie</td></tr>
        <tr><td class="mono">upozornenia.t</td><td>tajný odkaz na správu vašich e-mailových upozornení</td><td>keď potvrdíte prihlásenie alebo otvoríte odkaz na správu</td></tr>
        <tr><td>vyrovnávacia pamäť aplikácie</td><td>uložené stránky a údaje o liekoch, aby web fungoval aj bez internetu</td><td>pri návšteve webu</td></tr>
      </tbody>
    </table></div>
    <p>Všetko vymažete vymazaním údajov stránky v nastaveniach prehliadača. Jednotlivé položky odstránite aj priamo na webe (odobratím liekov, nákupov alebo tlačidlom Obnoviť pôvodné zobrazenie).</p>
    <h2 id="notifikacie">Upozornenia v telefóne (notifikácie)</h2>
    <p>Ak si zapnete notifikácie, uložíme technickú adresu vášho zariadenia pre doručovanie notifikácií (poskytuje ju prehliadač, napríklad Google, Apple alebo Mozilla), kódy liekov z Mojich liekov, vypočítané dátumy, kedy vám balenie dôjde, a ak si ich nastavíte, časy a dávky užívania, mená členov rodiny z Mojich liekov a časové pásmo zariadenia. Účel: posielať vám upozornenia na zmeny doplatkov, výpadky, lacnejšie alternatívy, blížiaci sa koniec balenia a pripomienky užitia lieku. Pripomienky užitia odosiela skript v službe GitHub Actions (GitHub, Inc., USA), ktorý na to údaje krátkodobo načíta. Právny základ: váš výslovný súhlas (čl. 6 ods. 1 písm. a) a čl. 9 ods. 2 písm. a) GDPR). Údaje uchovávame, kým notifikácie nevypnete, alebo kým prehliadač adresu nezruší; potom ich vymažeme. Údaje sú uložené u Cloudflare, Inc.; notifikácie doručuje služba výrobcu prehliadača.</p>
    <h2 id="asistent">AI asistent</h2>
    <p>Keď položíte otázku AI asistentovi, text otázky, predchádzajúce otázky a odpovede z tej istej konverzácie a prípadne kód lieku, zo stránky ktorého sa pýtate, spracuje jazykový model umelej inteligencie, ktorý vygeneruje odpoveď. Model beží v službe Cloudflare Workers AI (Cloudflare, Inc., USA); ak ho v budúcnosti nahradíme modelom Claude, odpoveď vygeneruje spoločnosť Anthropic PBC (USA). Otázky ani odpovede neukladáme; konverzácia sa uchováva len v tejto karte prehliadača (sessionStorage) a po jej zatvorení zmizne. Poskytovatelia modelov podľa svojich podmienok nepoužívajú tieto údaje na trénovanie modelov. Prenos do USA prebieha na základe primeraných záruk (štandardné zmluvné doložky). <strong>Nezadávajte meno, rodné číslo, adresu ani iné údaje, podľa ktorých by sa dalo zistiť, kto ste.</strong> Právny základ: plnenie vašej žiadosti o odpoveď a náš oprávnený záujem na poskytovaní služby (čl. 6 ods. 1 písm. b) a f) GDPR). Odpovede generuje umelá inteligencia a môžu byť nepresné.</p>
    <p>Funkcia <strong>AI kontrola mojich liekov</strong> pošle rovnakému modelu kódy liekov z vášho zoznamu a dávkovanie (bez mena a ďalších údajov), aby pripravil prehľad úspor, zmien a otázok pre lekára. Zoznam ani výsledok neukladáme. <strong>Čítanie odpovedí nahlas</strong> robí priamo váš prehliadač alebo operačný systém.</p>
    <p><strong>Karta liekov pre núdzu</strong>, graf doplatkov a obrázok s úsporou sa vytvárajú len vo vašom prehliadači. Údaje na karte (meno, alergie, ochorenia, kontakt) sa ukladajú len v tomto zariadení (localStorage) a nikam ich neposielame. Obrázok karty je na uzamknutej obrazovke viditeľný pre každého, kto drží váš telefón, preto zvážte, aké údaje naň dáte.</p>
    <p>Ak otázku položíte hlasom, reč prevedie na text priamo váš prehliadač alebo operačný systém (napríklad Google alebo Apple) podľa ich pravidiel; k nám príde len výsledný text otázky. Mikrofón sa zapne až po ťuknutí na tlačidlo a prehliadač si najprv vyžiada vaše povolenie.</p>
    <h2 id="foto">Rozpoznanie lieku z fotky</h2>
    <p>Ak na úvodnej stránke odfotíte balenie lieku alebo recept, prehliadač fotku zmenší a pošle ju jazykovému modelu umelej inteligencie v službe Cloudflare Workers AI (Cloudflare, Inc., USA), ktorý z nej vyčíta názov, silu a veľkosť balenia lieku. Fotku ani výsledok neukladáme; po spracovaní sa zahodí. Model má pokyn ignorovať osobné údaje, no fotka receptu ich môže obsahovať, preto <strong>meno, rodné číslo a adresu na recepte pred fotením zakryte</strong>. Ak by fotka obsahovala údaje o zdraví, spracúvajú sa len na váš výslovný pokyn (odfotenie a odoslanie) na účel, ktorý ste si vyžiadali (čl. 9 ods. 2 písm. a) GDPR). Prenos do USA prebieha na základe štandardných zmluvných doložiek.</p>
    <p>Rovnako spracúvame fotku <strong>bločku z lekárne</strong> v prehľade ochranného limitu: model z nej vyčíta dátum, názvy liekov, počty a sumy. Fotku ani výsledok neukladáme; rozpoznané položky sa po vašom potvrdení uložia len vo vašom prehliadači. Meno, číslo karty a ďalšie údaje na bločku model ignoruje, aj tak ich pred fotením odporúčame zakryť.</p>
    <h2 id="ceny">Skutočné doplatky v lekárňach</h2>
    <p>Pri čítaní bločku v prehľade ochranného limitu môžete zaškrtnúť, že chcete <strong>anonymne prispieť</strong> zaplatenými sumami. Vtedy na náš server (Cloudflare KV) odošleme len kód lieku, sumu zaplatenú za jedno balenie, obec a názov lekárne a mesiac nákupu. Neukladáme vašu IP adresu, fotku, dátum nákupu ani nič, čo by vás identifikovalo. Súhrn (najnižšia a bežná suma, obce) sa zobrazuje na stránkach liekov. Príspevok je dobrovoľný; bez zaškrtnutia sa nič neodošle. Údaje uchovávame najviac 300 posledných záznamov pre každý liek a zobrazujeme posledné 3 mesiace. Právny základ: oprávnený záujem informovať verejnosť o cenách; ide o anonymné údaje.</p>
    <h2 id="lekarne">Lekárne v okolí</h2>
    <p>Ak na stránke Lekárne v okolí použijete tlačidlo „Lekárne pri mne“, prehliadač po vašom povolení zistí polohu a vzdialenosti vypočíta priamo vo vašom zariadení; polohu nikam neposielame ani neukladáme. Mapa sa zobrazí až po kliknutí na „Zobraziť na mape“; vtedy sa mapové podklady načítajú zo serverov služby OpenFreeMap (ak prehliadač nepodporuje WebGL, zo serverov OpenStreetMap Foundation v Spojenom kráľovstve) a pri zapnutej satelitnej mape zo serverov Freemap.sk (ortofotomozaika GKÚ a NLC). Tieto servery pritom vidia vašu IP adresu.</p>
    <h2 id="prepojenie">Prepojenie zariadení</h2>
    <p>Ak zapnete prepojenie zariadení v Mojich liekoch, vaše údaje uložené v prehliadači (zoznamy liekov, členovia rodiny, karta pre núdzu, pripomienky a prehľad doplatkov) sa <strong>zašifrujú priamo vo vašom zariadení</strong> (AES-256-GCM) a na náš server (Cloudflare KV) sa uloží len zašifrovaný obsah. Kľúč na rozšifrovanie je iba v QR kóde a odkaze, ktorý zobrazí vaše zariadenie; na server sa neposiela, preto údaje nevieme prečítať ani my. Kto má odkaz alebo QR kód, vidí vaše údaje, preto ho zdieľajte len so svojimi zariadeniami alebo blízkymi. Zašifrované údaje sa automaticky vymažú, ak sa 13 mesiacov nepoužijú. Prepojenie zrušíte tlačidlom Zrušiť prepojenie.</p>
    <h2 id="prehliadky">Prehliadky podľa veku a nové ambulancie</h2>
    <p>Vek, pohlavie a dátumy prehliadok, ktoré zadáte na stránke Prehliadky zadarmo, aj odbor a okres zvolený na stránke Nové ambulancie sa ukladajú len vo vašom prehliadači (localStorage). Nikam ich neposielame. Dátumy vymažete tlačidlom na stránke, všetko ostatné vymazaním údajov prehliadača.</p>
    <h2>Moje lieky</h2>
    <p>Zoznam Moje lieky (aj zoznamy ďalších členov rodiny) a prehľad doplatkov pre ochranný limit sa ukladajú len vo vašom prehliadači (pozri vyššie). Ak zoznam liekov zdieľate odkazom, kódy liekov sú súčasťou odkazu a vidí ich každý, komu ho pošlete.</p>
    <h2>Upozornenia e-mailom</h2>
    <p>Ak sa prihlásite na upozornenia, spracúvame:</p>
    <ul>
      <li>vašu e-mailovú adresu,</li>
      <li>zoznam liekov, o ktorých vás máme informovať (kódy ŠÚKL),</li>
      <li>dátum prihlásenia a potvrdenia a údaj o tom, aké upozornenia sme vám už poslali,</li>
      <li>či chcete dostávať mesačný prehľad zmien (len ak ste ho zvolili).</li>
    </ul>
    <p><strong>Účel:</strong> zasielanie upozornení na zmeny doplatkov, výpadky dodávok a nové lacnejšie alternatívy vašich liekov. <strong>Právny základ:</strong> váš výslovný súhlas (čl. 6 ods. 1 písm. a) a čl. 9 ods. 2 písm. a) GDPR). Zoznam liekov môže nepriamo vypovedať o vašom zdraví, preto ho spracúvame len s vaším výslovným súhlasom a nepoužívame ho na žiadny iný účel.</p>
    <p><strong>Doba uchovávania:</strong> do odvolania súhlasu. Súhlas odvoláte kedykoľvek odkazom v každom e-maile, na stránke <a href="/upozornenia/sprava/">Správa upozornení</a> alebo e-mailom na {CONTACT}; údaje potom hneď vymažeme. Nepotvrdené prihlásenia mažeme po 7 dňoch.</p>
    <p><strong>Sprostredkovatelia:</strong> Cloudflare, Inc., USA (uloženie údajov) a Sendinblue SAS (Brevo), Francúzsko (odosielanie e-mailov); pre AI asistenta Cloudflare, Inc. (Workers AI), prípadne Anthropic PBC, USA. Prenos údajov do USA sa riadi rámcom ochrany údajov EÚ – USA (EU-U.S. Data Privacy Framework), resp. štandardnými zmluvnými doložkami. Údaje nepredávame ani neposkytujeme tretím stranám na marketing.</p>
    <h2 id="aplikacia">Mobilná aplikácia Doplatky liekov</h2>
    <p>Aplikácia pre iPhone a Android nepoužíva reklamu ani sledovanie a nevyžaduje účet. Sťahuje rovnaké verejné údaje o liekoch, lekárňach, ambulanciách a nemocniciach z doplatkyliekov.sk; pri tom Cloudflare, Inc. technicky spracúva IP adresu (pozri Prehliadanie webu).</p>
    <p>Prehľad doplatkov pre ochranný limit a zvolený okres sa ukladajú len v telefóne. Vymažete ich odinštalovaním aplikácie, nákupy aj priamo v nej.</p>
    <p>Polohu aplikácia zistí len po vašom povolení, o ktoré požiada až po ťuknutí na tlačidlo polohy na mape, v záložke Lekári alebo pri nemocniciach. Ak ste ju už povolili, mapa sa pri ďalšom otvorení zobrazí rovno vo vašom okolí. Použije ju na zobrazenie okolia a vzdialeností priamo v telefóne, nikam ju neposielame ani neukladáme. Mapové podklady načítava aplikácia zo serverov služby OpenFreeMap, ktoré pritom vidia vašu IP adresu a zobrazenú oblasť mapy; samotnú polohu im neposielame. Cesta k vybranému miestu sa počíta v telefóne. Tlačidlo Navigovať otvorí mapy v telefóne (Apple Maps alebo Google Maps) s cieľom cesty.</p>
    <p>Fotku balenia lieku alebo receptu spracúvame rovnako ako na webe (pozri Rozpoznanie lieku z fotky): aplikácia ju zmenší a pošle na rozpoznanie, fotku ani výsledok neukladáme. Fotoaparát a fotky sa otvoria až po vašom ťuknutí a povolení.</p>
    <p>Niektoré sekcie (napríklad 3D telo, zubár či očkovanie) aplikácia zobrazuje priamo zo stránok doplatkyliekov.sk; platia pre ne rovnaké pravidlá ako pre web, vrátane súhrnného merania návštevnosti a rýchlosti načítania službou Cloudflare Web Analytics bez cookies. Aktualizácie obsahu aplikácie sa sťahujú zo služby Expo (650 Industries, Inc., USA). Tá pritom spracúva IP adresu, typ zariadenia, náhodné číslo inštalácie aplikácie, ktoré vás neidentifikuje, a údaj o prípadnej neúspešnej aktualizácii; slúžia na doručenie aktualizácií, počítanie inštalácií a opravu chýb.</p>
    <h2 id="podnet">Podnety na zlepšenie</h2>
    <p>Na stránke <a href="/podnet/">Nahlásiť podnet</a> nám môžete napísať, čo máme zlepšiť. Podnet je anonymný: meno ani kontakt nepýtame. Spracúvame len druh podnetu, jeho text a adresu stránky, ktorej sa týka. Podnet odošle náš web mestovcislach.sk, ktorý má rovnakého prevádzkovateľa, a do našej schránky ho e-mailom doručí služba Brevo (Sendinblue SAS, Francúzsko). Na webe ho neukladáme ani nezverejňujeme.</p>
    <p>Počet podnetov z jednej IP adresy počítame v dočasnej pamäti Cloudflare, ktorá sa po hodine vymaže; k podnetu sa IP adresa nepripája. Podnet uchováme, kým ho vyhodnotíme, najdlhšie rok. Ak doň napíšete osobné údaje, použijeme ich len na posúdenie podnetu (oprávnený záujem, čl. 6 ods. 1 písm. f) GDPR) a na požiadanie ich vymažeme. Údaje o svojom zdraví doň, prosím, nepíšte.</p>
    <h2>Vaše práva</h2>
    <p>Máte právo na prístup k údajom, ich opravu, vymazanie, obmedzenie spracúvania, prenosnosť a právo kedykoľvek odvolať súhlas. Žiadosti posielajte na {CONTACT}. Máte tiež právo podať sťažnosť Úradu na ochranu osobných údajov Slovenskej republiky (dataprotection.gov.sk).</p>
  </section>"""
    write("/ochrana-sukromia/", page("Ochrana súkromia – doplatkyliekov.sk", "Ako doplatkyliekov.sk spracúva osobné údaje: bez sledovacích cookies, Moje lieky len v prehliadači, upozornenia e-mailom so súhlasom.", "/ochrana-sukromia/", body, breadcrumb_ld(crumb_items)))

    # --- Podmienky používania (Google Play ich od obchodníka vyžaduje pri appke, text schválil majiteľ 28. 12. 2026) ---
    crumb_items = [("Domov", "/"), ("Podmienky používania", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <h1 class="page-h1">Podmienky používania</h1>
    <p class="page-sub">Platné od 28. decembra 2026. Čo od webu a mobilnej aplikácie môžete čakať, odkiaľ sú údaje a kto za službu zodpovedá.</p>
  </section>
  <section class="article">
    <h2>Kto službu poskytuje</h2>
    <p>Web doplatkyliekov.sk a mobilnú aplikáciu prevádzkuje <strong>{OPERATOR}</strong>, Černyševského 10, 851 01 Bratislava – Petržalka, IČO 52 966 593, zapísaná v Obchodnom registri Mestského súdu Bratislava III, oddiel Sro, vložka č. 144477/B. Napísať nám môžete na <a href="mailto:{CONTACT}">{CONTACT}</a>.</p>
    <h2>Čo poskytujeme</h2>
    <p>Web aj aplikácia sú bezplatné, bez registrácie, bez reklamy a bez nákupov v aplikácii. Zobrazujú verejne dostupné údaje, pri ktorých uvádzame zdroj.</p>
    <h2>Presnosť údajov</h2>
    <p>Údaje preberáme z úradných a verejných zdrojov a pravidelne ich aktualizujeme. Môžu obsahovať chybu alebo meškať za zdrojom. Ak sa líšia od úradného zdroja, platí úradný zdroj. Nie sme štátny orgán a nekonáme v jeho mene.</p>
    <h2>Umelá inteligencia</h2>
    <p>Odpovede asistenta a iné výsledky označené ako výstup umelej inteligencie môžu byť nesprávne. Dôležité údaje si overte v uvedenom zdroji.</p>
    <h2>Nie je to zdravotná rada</h2>
    <p>Web a aplikácia nie sú zdravotnícka pomôcka a nenahrádzajú lekára ani lekárnika. Liek nemeňte, nevysadzujte ani nenahrádzajte bez porady s nimi.</p>
    <h2>Ceny a doplatky</h2>
    <p>Vychádzajú z úradného zoznamu Ministerstva zdravotníctva SR platného k uvedenému dátumu. Suma v lekárni sa môže líšiť, napríklad pre zľavu alebo ochranný limit.</p>
    <h2>Rozpoznanie z fotky</h2>
    <p>Názov lieku číta umelá inteligencia a môže sa pomýliť. Výsledok vždy porovnajte s krabičkou alebo receptom.</p>
    <h2>Používanie</h2>
    <p>Službu používajte v súlade so zákonom. Nepreťažujte ju automatickými požiadavkami a neobchádzajte jej ochranu. Údaje môžete citovať s uvedením zdroja. Práva k prevzatým údajom, mapám a fotografiám patria ich autorom a riadia sa ich licenciami.</p>
    <h2>Dostupnosť a zmeny</h2>
    <p>Službu môžeme meniť, dočasne prerušiť alebo ukončiť. Funkcie závislé od cudzích zdrojov nemusia byť stále dostupné. Zmenu podmienok zverejníme na tejto stránke s dátumom.</p>
    <h2>Zodpovednosť</h2>
    <p>Za bezplatnú službu zodpovedáme v rozsahu, ktorý určuje zákon. Tieto podmienky neobmedzujú práva, ktoré vám ako spotrebiteľovi dáva zákon.</p>
    <h2>Osobné údaje</h2>
    <p>Ako s nimi zaobchádzame, opisuje stránka <a href="/ochrana-sukromia/">Ochrana súkromia</a>.</p>
    <h2>Sťažnosti a právo</h2>
    <p>S otázkou alebo sťažnosťou sa obráťte najprv na <a href="mailto:{CONTACT}">{CONTACT}</a>. Podmienky sa riadia slovenským právom. Dohľad nad ochranou spotrebiteľa vykonáva Slovenská obchodná inšpekcia.</p>
  </section>"""
    write("/podmienky-pouzivania/", page("Podmienky používania – doplatkyliekov.sk", "Podmienky používania webu doplatkyliekov.sk a aplikácie Doplatky liekov: kto ich prevádzkuje, odkiaľ sú údaje a za čo zodpovedáme.", "/podmienky-pouzivania/", body, breadcrumb_ld(crumb_items)))

    # --- články ---
    articles = [
        ("ako-usetrit-na-liekoch", "Ako ušetriť na liekoch na predpis: 6 praktických krokov",
         "Šesť spôsobov, ako zaplatiť v lekárni menej za lieky na predpis: generiká, predpis názvom liečiva, ochranný limit a benefity poisťovní.",
         f"""<p>Doplatky za lieky sa pri dlhodobej liečbe sčítavajú. Pri lieku na tlak alebo cholesterol, ktorý užívate roky, môže rozdiel medzi najdrahšou a najlacnejšou verziou predstavovať desiatky eur ročne. V aktuálnom zozname je {gap_groups} skupín liekov, v ktorých lacnejšia verzia ušetrí aspoň 1&nbsp;€ na balení.</p>
    <h2>1. Zistite, koľko doplácate a koľko by ste mohli</h2>
    <p>Do <a href="/">vyhľadávania</a> zadajte názov lieku z balenia alebo receptu. Uvidíte všetky lieky s rovnakou účinnou látkou, silou a veľkosťou balenia, ktoré poisťovňa hradí rovnako, zoradené podľa doplatku.</p>
    <h2>2. Opýtajte sa lekárnika na lacnejšiu alternatívu</h2>
    <p>Lekárnik vám môže vydať liek s rovnakou účinnou látkou od iného výrobcu, ak lekár na recepte nevyznačil, že liek sa nesmie zamieňať. Stačí sa opýtať, či existuje verzia s nižším doplatkom.</p>
    <h2>3. Využite predpis názvom účinnej látky</h2>
    <p>Pri mnohých liekoch lekár predpisuje názov účinnej látky, nie konkrétnu značku. Vtedy si v lekárni môžete vybrať ktorýkoľvek liek s touto látkou. Na stránke každého lieku v časti <em>Predpis a úhrada</em> uvidíte, či to platí aj pre váš liek.</p>
    <h2>4. Skontrolujte, či máte nárok na ochranný limit</h2>
    <p>Dôchodcom, ľuďom s preukazom ŤZP, invalidným dôchodcom a deťom do 6 rokov vracia poisťovňa doplatky nad štvrťročný limit. Pozor, započítava sa len doplatok za najlacnejší náhradný liek. Viac v našom <a href="/ochranny-limit/">prehľade ochranného limitu</a>.</p>
    <h2>5. Pozrite si benefity svojej poisťovne</h2>
    <p>Zdravotné poisťovne majú vlastné programy, napríklad preplácanie doplatkov deťom alebo príspevky na lieky po splnení preventívnych prehliadok. Podmienky sa líšia, preto si ich overte priamo u svojej poisťovne.</p>
    <h2>6. Sledujte zmeny vopred</h2>
    <p>Doplatky sa menia každý mesiac. Ministerstvo zverejňuje nový zoznam vopred, takže zmeny vidíte skôr, než nastanú. Pozrite si <a href="/zmeny/">zmeny od budúceho mesiaca</a> alebo si lieky uložte do <a href="/moje-lieky/">Mojich liekov</a> a nechajte si poslať upozornenie.</p>
    <blockquote>O zmene lieku sa vždy poraďte s lekárom alebo lekárnikom, najmä ak užívate viac liekov naraz.</blockquote>"""),
        ("co-su-generika", "Čo sú generiká a sú rovnako účinné ako originál?",
         "Generikum obsahuje rovnakú účinnú látku ako originálny liek. Vysvetľujeme, ako sa schvaľuje, v čom sa líši a kedy byť pri zámene opatrný.",
         """<p>Generikum je liek, ktorý obsahuje rovnakú účinnú látku v rovnakom množstve a rovnakej liekovej forme ako pôvodný, takzvaný originálny liek. Na trh môže prísť po uplynutí patentovej ochrany originálu.</p>
    <h2>Ako sa schvaľuje</h2>
    <p>Výrobca generika musí liekovej agentúre preukázať, že jeho liek je s originálom <strong>bioekvivalentný</strong>: účinná látka sa v tele vstrebáva v rovnakom rozsahu a rovnakou rýchlosťou v rámci prísne stanovených limitov. Generiká podliehajú rovnakým požiadavkám na kvalitu a výrobu ako originály. Na Slovensku ich registruje Štátny ústav pre kontrolu liečiv alebo sú registrované centrálne pre celú Európsku úniu.</p>
    <h2>V čom sa môže líšiť</h2>
    <ul>
      <li>názvom, výrobcom, obalom, tvarom alebo farbou tablety,</li>
      <li>pomocnými látkami (napríklad farbivá či plnivá), čo je dôležité pri alergiách alebo intoleranciách,</li>
      <li>cenou a doplatkom, ktorý je často výrazne nižší.</li>
    </ul>
    <h2>Prečo je lacnejšie</h2>
    <p>Výrobca generika nemusí znova financovať vývoj a rozsiahle klinické štúdie účinnej látky, ktoré už absolvoval originál. Preto môže liek ponúknuť lacnejšie.</p>
    <h2>Kedy byť opatrnejší</h2>
    <p>Pri niektorých liekoch s úzkym terapeutickým rozpätím, napríklad pri niektorých liekoch na epilepsiu, na štítnu žľazu alebo na riedenie krvi, odporúčajú lekári zbytočne nestriedať výrobcov. Ak užívate takýto liek, zmenu vždy konzultujte s lekárom.</p>
    <blockquote>Na stránke každého lieku vidíte pri alternatívach označenie Originál alebo Generikum, takže hneď viete, o aký liek ide.</blockquote>"""),
        ("preco-sa-meni-doplatok", "Prečo sa mení doplatok za liek",
         "Doplatky za lieky sa menia každý mesiac. Vysvetľujeme, ako vzniká doplatok, čo je kategorizácia a prečo rovnaký liek môže zrazu stáť viac.",
         """<p>Doplatok je rozdiel medzi cenou lieku v lekárni a sumou, ktorú za liek uhradí zdravotná poisťovňa. Obe čísla určuje Zoznam kategorizovaných liekov, ktorý Ministerstvo zdravotníctva SR vydáva každý mesiac.</p>
    <h2>Čo je kategorizácia</h2>
    <p>Kategorizácia je proces, v ktorom ministerstvo rozhoduje, ktoré lieky budú hradené z verejného zdravotného poistenia, za akú najvyššiu cenu a v akej výške ich poisťovňa uhradí. Lieky s rovnakou účinnou látkou, silou a veľkosťou balenia tvoria skupinu, v ktorej poisťovňa hradí rovnakú alebo porovnateľnú sumu.</p>
    <h2>Prečo sa doplatok mení</h2>
    <ul>
      <li><strong>Zmena úhrady:</strong> keď na trh príde lacnejší liek, úhrada poisťovne pre celú skupinu sa môže znížiť. Výrobcovia drahších liekov, ktorí cenu neznížia, majú potom vyšší doplatok.</li>
      <li><strong>Zmena ceny:</strong> výrobca môže cenu lieku znížiť alebo zvýšiť v rámci povolenej maximálnej ceny.</li>
      <li><strong>Porovnávanie cien v EÚ:</strong> ministerstvo pravidelne porovnáva ceny liekov s ostatnými krajinami Únie a podľa toho upravuje maximálne ceny.</li>
      <li><strong>Vyradenie zo zoznamu:</strong> ak liek zo zoznamu vypadne, poisťovňa ho prestane hradiť a pacient platí celú cenu.</li>
    </ul>
    <h2>Ako sa dozviete o zmene vopred</h2>
    <p>Nový zoznam býva zverejnený pred začiatkom mesiaca, v ktorom platí. Na stránke <a href="/zmeny/">Zmeny doplatkov</a> porovnávame nový zoznam s aktuálnym. Pri každom lieku zároveň uvidíte graf vývoja doplatku za posledné mesiace.</p>"""),
    ]
    # --- mesačné články o zmenách (automaticky z histórie a nového zoznamu) ---
    MESIACE_NOM = ["január", "február", "marec", "apríl", "máj", "jún", "júl", "august", "september", "október", "november", "december"]
    month_articles = []

    def pri(n):
        return f"{n} lieku" if n == 1 else f"{n:,} liekoch".replace(",", " ")
    seq = list(history) + ([(nxt["platnostIso"][:7] + "-01", nxt["prices"])] if nxt else [])
    for (piso, prev), (iso, cur) in zip(seq, seq[1:]):
        y, m = int(iso[:4]), int(iso[5:7])
        upcoming = bool(nxt) and iso[:7] == nxt["platnostIso"][:7]
        ups, downs = [], []
        for kod, v in cur.items():
            if kod in prev and v[2] is not None and prev[kod][2] is not None:
                d = round(v[2] - prev[kod][2], 2)
                if abs(d) >= 0.01:
                    (ups if d > 0 else downs).append((d, kod, prev[kod][2], v[2]))
        gone = [k for k in prev if k not in cur]
        new = [k for k in cur if k not in prev]
        ups.sort(key=lambda t: -t[0])
        downs.sort(key=lambda t: t[0])

        def avg(pr):
            vals = [v[2] for v in pr.values() if v[2] is not None]
            return sum(vals) / len(vals) if vals else 0
        a0, a1 = avg(prev), avg(cur)
        zero0 = sum(1 for v in prev.values() if v[2] == 0)
        zero1 = sum(1 for v in cur.values() if v[2] == 0)
        datum = f"1. {MESIACE_GEN[m - 1]} {y}"

        def top(lst, n=10):
            out = []
            for d, kod, old, new_v in lst:
                if kod not in by_kod:
                    continue
                g_, p_ = by_kod[kod]
                out.append(f'<li><a href="/liek/{esc(p_["slug"])}/">{esc(p_["name"])}</a> ({esc(short_pack(p_["pack"]))}): '
                           f'{eur(old)} → <strong>{eur(new_v)}</strong> ({"+" if d > 0 else "−"}{eur(abs(d))})</li>')
                if len(out) >= n:
                    break
            return "".join(out)
        gone_names = [by_kod[k][1] for k in gone if k in by_kod][:12]
        verb = "stúpne" if upcoming else "stúpol"
        verb2 = "klesne" if upcoming else "klesol"
        html_body = f"""<p>{"Od" if upcoming else "Dňom"} {datum} {"začne platiť" if upcoming else "začal platiť"} nový Zoznam kategorizovaných liekov Ministerstva zdravotníctva SR. Porovnali sme ho s predchádzajúcim mesiacom: doplatok {verb} pri <strong>{pri(len(ups))}</strong>, {verb2} pri <strong>{pri(len(downs))}</strong>, zo zoznamu {"vypadne" if upcoming else "vypadlo"} {plural_lieky(len(gone))} a {"pribudne" if upcoming else "pribudlo"} {plural_lieky(len(new))}.</p>
    <p>Priemerný doplatok za balenie {"bude" if upcoming else "je"} {eur(a1)} (predtým {eur(a0)}). Bez doplatku {"bude" if upcoming else "je"} {plural_lieky(zero1).replace(str(zero1), f"{zero1:,}".replace(",", " "))} (predtým {f"{zero0:,}".replace(",", " ")}).</p>
    {f'<h2>Najväčšie zvýšenia doplatku</h2><ul>{top(ups)}</ul>' if top(ups) else ''}
    {f'<h2>Najväčšie zníženia doplatku</h2><ul>{top(downs)}</ul>' if top(downs) else ''}
    {('<h2>Vypadnú zo zoznamu</h2><p>Tieto lieky poisťovňa od ' + datum + ' nemusí hradiť: ' + ", ".join(f'<a href="/liek/{esc(p_["slug"])}/">{esc(p_["name"])}</a>' for p_ in gone_names) + (" a ďalšie." if len(gone) > len(gone_names) else ".") + ' Ak niektorý z nich užívate, poraďte sa s lekárom o náhrade.</p>') if upcoming and gone_names else ''}
    <h2>Čo môžete urobiť</h2>
    <ul>
      <li>Ak vám doplatok stúpol, vyhľadajte liek na <a href="/">úvodnej stránke</a>. Uvidíte, či existuje lacnejšia verzia s rovnakou látkou, silou a balením.</li>
      <li>Uložte si lieky do <a href="/moje-lieky/">Mojich liekov</a> a nechajte si posielať upozornenia e-mailom alebo do telefónu, keď sa doplatok zmení.</li>
      <li>Dôchodcom a ľuďom s preukazom ŤZP vráti poisťovňa doplatky nad <a href="/ochranny-limit/">ochranný limit</a>.</li>
    </ul>
    {'<p>Úplný zoznam zmien je na stránke <a href="/zmeny/">Zmeny doplatkov</a>.</p>' if upcoming else ''}
    <blockquote>Údaje pochádzajú zo Zoznamu kategorizovaných liekov MZ SR. O zmene lieku sa vždy poraďte s lekárom alebo lekárnikom.</blockquote>"""
        sl = f"zmeny-doplatkov-{MESIACE_SLUG[m - 1]}-{y}"
        t = f"Zmeny doplatkov za lieky od {datum}: čo {'zdražie' if upcoming else 'zdraželo'} a čo {'zlacnie' if upcoming else 'zlacnelo'}"
        d = (f"Od {datum}: doplatok {verb} pri {pri(len(ups))}, {verb2} pri {pri(len(downs))}. "
             f"Najväčšie zmeny a ako ušetriť.")
        month_articles.append((sl, t, d, html_body, iso))
    month_articles.reverse()
    articles_all = articles + [x[:4] for x in month_articles]
    article_dates = {x[0]: x[4] for x in month_articles}

    crumb_items = [("Domov", "/"), ("Články", None)]
    lis = "".join(f'<li><a href="/clanky/{sl}/"><strong>{esc(t)}</strong><span>{esc(d)}</span></a></li>' for sl, t, d, _ in articles)
    lis_m = "".join(f'<li><a href="/clanky/{sl}/"><strong>{esc(t)}</strong><span>{esc(d)}</span></a></li>' for sl, t, d, _, _ in month_articles)
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Návody a vysvetlenia</p>
    <h1 class="page-h1">Články</h1>
  </section>
  <ul class="article-list">{lis}</ul>
  <section class="intro"><h2>Zmeny doplatkov po mesiacoch</h2><p class="page-sub">Každý mesiac automaticky porovnávame nový zoznam ministerstva s predchádzajúcim.</p></section>
  <ul class="article-list">{lis_m}</ul>"""
    write("/clanky/", page("Články o liekoch a doplatkoch", "Návody, ako ušetriť na liekoch na predpis, čo sú generiká a prečo sa menia doplatky.", "/clanky/", body, breadcrumb_ld(crumb_items)))
    urls.append(("/clanky/", "0.6"))
    def more_articles(sl):
        """Mesačný prehľad odkazuje na susedné mesiace, návod na nasledujúce návody."""
        src = [x[:2] for x in month_articles] if sl in article_dates else [x[:2] for x in articles]
        i = [x[0] for x in src].index(sl)
        pick = ([src[i - 1]] if i else []) + src[i + 1:i + 3] if sl in article_dates else [src[(i + k) % len(src)] for k in range(1, min(4, len(src)))]
        return "".join(f'<li><a href="/clanky/{s_}/">{esc(t_)}</a></li>' for s_, t_ in pick) + \
            '<li><a href="/zmeny/">Zmeny doplatkov podľa najnovšieho zoznamu</a></li>'

    for sl, t, d, html_body in articles_all:
        path = f"/clanky/{sl}/"
        crumb_items = [("Domov", "/"), ("Články", "/clanky/"), (t, None)]
        ld = [breadcrumb_ld(crumb_items), {"@context": "https://schema.org", "@type": "Article", "headline": t,
              **({"datePublished": article_dates[sl]} if sl in article_dates else {}),
              "description": d, "inLanguage": "sk", "author": {"@type": "Organization", "name": OPERATOR},
              "publisher": {"@type": "Organization", "name": "doplatkyliekov.sk"}, "mainEntityOfPage": BASE + path}]
        body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Článok</p>
    <h1 class="page-h1">{esc(t)}</h1>
  </section>
  <section class="article">
    {html_body}
  </section>
  <section class="card"><h2>Ďalšie články</h2><ul class="plain">{more_articles(sl)}</ul></section>
  <p><a class="cta" href="/">Vyhľadať liek →</a></p>"""
        write(path, page(t, d, path, body, ld))
        urls.append((path, "0.6"))
    urls += [("/moje-lieky/", "0.5"), ("/o-nas/", "0.3"), ("/kontakt/", "0.3"), ("/ochrana-sukromia/", "0.2"), ("/podmienky-pouzivania/", "0.2"), ("/podnet/", "0.3")]

    # --- výhody poisťovní (overené ručne, treba pravidelne aktualizovať) ---
    VYHODY_OVERENE = "25. 10. 2026"
    # automatická denná kontrola zdrojových stránok (scripts/build_vyhody.py)
    vk = load("vyhody.json", {}) or {}
    vk_note = ""
    if vk.get("kontrola"):
        zm = [z for z in vk.get("zdroje", []) if z.get("stav") in ("zmena", "zmazana")]
        if zm:
            vk_note = ('<div class="alert warn" role="status"><strong>Poisťovňa upravila stránku s podmienkami</strong><p>'
                       + ", ".join(esc(z["nazov"]) for z in zm) + ": zmenu preverujeme. Kým prehľad aktualizujeme, overte si sumy "
                       'priamo na <a href="' + esc(zm[0]["url"]) + '" rel="nofollow">stránke poisťovne</a>.</p></div>')
        else:
            vk_note = (f'<p class="hint">Zdrojové stránky poisťovní automaticky kontrolujeme každý deň, naposledy {sk_date(vk["kontrola"])}: '
                       'sumy na nich sa od nášho overenia nezmenili.</p>')
    crumb_items = [("Domov", "/"), ("Výhody poisťovní", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Nad rámec zákona · overené {VYHODY_OVERENE}</p>
    <h1 class="page-h1">Ktorá poisťovňa vám vráti doplatky za lieky</h1>
    <p class="page-sub">Všetky tri zdravotné poisťovne preplácajú časť doplatkov za lieky na predpis ako dobrovoľný benefit. Podmienky sa líšia: kto má nárok, koľko a čo treba splniť. Tu je prehľad podľa ich oficiálnych stránok.</p>
    {vk_note}
  </section>
  <section class="card">
    <h2>Porovnanie</h2>
    <div class="scroll"><table class="ltable ins-table">
      <thead><tr><th>Poisťovňa</th><th>Deti</th><th>Dospelí</th><th>Hlavné podmienky</th></tr></thead>
      <tbody>
        <tr><td class="ins-name"><strong>Union</strong></td><td data-label="Deti">do 18 rokov <strong>bez limitu</strong>, ak je v Unione aj aspoň jeden zákonný zástupca</td><td data-label="Dospelí">spolu až <strong>300 €</strong> za celú dobu poistenia</td><td data-label="Podmienky">dospelí: preventívna prehliadka u zubára a všeobecného lekára (ženy 18–69 aj gynekológ, muži 50–69 aj urológ); žiadosť do 30. 6. nasledujúceho roka (deti)</td></tr>
        <tr><td class="ins-name"><strong>Dôvera</strong></td><td colspan="2" data-label="Deti aj dospelí">až <strong>400 € na každého člena rodiny</strong> (rodičia a deti do 18 rokov), jednorazový kredit na dobu poistenia; od 1. 4. 2026 navýšený o 100 €</td><td data-label="Podmienky">preventívka u všeobecného lekára a zubára; žiadosť do konca marca nasledujúceho roka; nie pre dlžníkov</td></tr>
        <tr><td class="ins-name"><strong>VšZP</strong></td><td data-label="Deti">Peňaženka zdravia MINI: do 18 rokov až <strong>100 € ročne</strong>; MAXI: deti s rodičmi spolu až <strong>450 € ročne</strong> (od 1. 5. 2026)</td><td data-label="Dospelí">až <strong>20 € ročne</strong></td><td data-label="Podmienky">pravidelné preventívne prehliadky; doklad o úhrade nahrať do aplikácie alebo ePobočky do 60 dní</td></tr>
      </tbody>
    </table></div>
    <p class="hint">Benefity sa vzťahujú na doplatky za lieky (a pri Unione a Dôvere aj dietetické potraviny) na predpis, čiastočne hradené poisťovňou a vydané v slovenskej lekárni. Voľnopredajné lieky ani zdravotnícke pomôcky sa nepreplácajú.</p>
  </section>
  <section class="card" id="kalkulacka">
    <h2>Ktorá poisťovňa sa vám oplatí</h2>
    <p class="page-sub">Zadajte, koľko vás je v rodine a koľko ročne doplácate za lieky. Ročný doplatok za vaše lieky vidíte v <a href="/moje-lieky/">Mojich liekoch</a>.</p>
    <form class="calc ins-calc" id="ins-form">
      <div class="ins-grid">
        <label>Dospelí (rodičia) <input type="number" id="ins-a" min="0" max="6" value="2" inputmode="numeric"></label>
        <label>Deti do 18 rokov <input type="number" id="ins-c" min="0" max="8" value="1" inputmode="numeric"></label>
        <label>Doplatky dospelých za rok (€) <input type="number" id="ins-da" min="0" step="1" value="240" inputmode="decimal"></label>
        <label>Doplatky detí za rok (€) <input type="number" id="ins-dc" min="0" step="1" value="150" inputmode="decimal"></label>
      </div>
      <div class="ins-out" id="ins-out" aria-live="polite"></div>
    </form>
    <p class="hint">Orientačný odhad podľa podmienok overených {VYHODY_OVERENE}. Predpokladá splnené preventívne prehliadky, rovnomerne rozdelené doplatky medzi členov rodiny a že rodičia aj deti sú v tej istej poisťovni. Union a Dôvera vracajú dospelým sumu raz za celú dobu poistenia, VšZP každý rok. Doplatky nad ochranný limit vracajú všetky poisťovne rovnako.</p>
  </section>
  <section class="article">
    <h2>Union</h2>
    <ul>
      <li><strong>Deti do 18 rokov:</strong> doplatky za lieky a dietetické potraviny v neobmedzenej výške. Dieťa a aspoň jeden zákonný zástupca musia byť poistení v Unione.</li>
      <li><strong>Dospelí:</strong> doplatky až do celkovej sumy 300 € za celú dobu poistenia. Podmienkou sú preventívne prehliadky: zubár v predchádzajúcom roku, všeobecný lekár v posledných dvoch rokoch alebo v aktuálnom roku, ženy 18–69 rokov gynekológ, muži 50–69 rokov urológ.</li>
      <li><strong>Ako:</strong> raz aktivujete benefit „Doplatky za lieky“ v mobilnej aplikácii alebo Online pobočke (IBAN a e-mail) a potom žiadate o vrátenie. Bločky netreba, údaje prídu z lekární do 8 týždňov.</li>
    </ul>
    <p>Zdroj: <a href="https://www.union.sk/doplatky-za-lieky-pre-vsetkych/" rel="nofollow">Union – Doplatky za lieky pre všetkých</a>, <a href="https://www.union.sk/vratenie-doplatkov-za-lieky-pre-deti/" rel="nofollow">Union – doplatky pre deti</a></p>
    <h2>Dôvera</h2>
    <ul>
      <li><strong>Kto:</strong> rodičia a ich deti do 18 rokov poistení v Dôvere (stačí, ak je poistené dieťa).</li>
      <li><strong>Koľko:</strong> až 400 € na každého člena rodiny, jednorazový kredit na celú dobu poistenia. Štvorčlenná rodina tak môže získať až 1 600 €.</li>
      <li><strong>Podmienky:</strong> preventívna prehliadka u všeobecného lekára a u zubára u osoby, ktorej sa doplatky preplácajú. Nevzťahuje sa na hormonálnu antikoncepciu, pomôcky a voľnopredajné lieky. Dlžníci na poistnom nárok nemajú.</li>
      <li><strong>Ako:</strong> v aplikácii Dôvera alebo elektronickej pobočke v časti Benefity → 400 € za lieky → Preplatiť. Žiadosť do konca marca nasledujúceho roka.</li>
      <li>Pri dôchodcoch, deťoch do 6 rokov a deťoch so ŤZP sa doplatok najprv posudzuje v rámci <a href="/ochranny-limit/">ochranného limitu</a>.</li>
    </ul>
    <p>Zdroj: <a href="https://www.dovera.sk/poistenec/benefity/vsetky/400-eur-za-lieky" rel="nofollow">Dôvera – 400 € za lieky</a></p>
    <h2>Všeobecná zdravotná poisťovňa (VšZP)</h2>
    <ul>
      <li><strong>Peňaženka zdravia MINI:</strong> poistenec do 18 rokov až 100 € ročne na doplatky za lieky, od 18 rokov až 20 €.</li>
      <li><strong>Peňaženka zdravia MAXI:</strong> deti a ich rodičia spolu až 450 € ročne na doplatky za lieky a dietetické potraviny (od 1. 5. 2026, predtým 200 €).</li>
      <li><strong>Podmienky:</strong> pravidelné preventívne prehliadky (potvrdzujú sa čestným vyhlásením a VšZP ich overuje). Liek musí byť predpísaný na vaše meno a vydaný v slovenskej lekárni.</li>
      <li><strong>Ako:</strong> v mobilnej aplikácii VšZP alebo ePobočke nahráte fotografiu dokladu o úhrade (s QR kódom) do 60 dní od nákupu. Nevyčerpaná suma sa do ďalšieho roka neprenáša.</li>
    </ul>
    <p>Zdroj: <a href="https://www.vszp.sk/o-nas/informacie-media/tlacove-spravy/az-450-eur-doplatky-za-lieky-dieteticke-potraviny-vszp-historicky-navysuje-financne-prispevky-penazenke-zdravia.html" rel="nofollow">VšZP – tlačová správa o Peňaženke zdravia</a>, <a href="https://www.vszp.sk/o-nas/podmienky-pouzivania-elektronickych-sluzieb/vseobecne-podmienky-k-produktu-penazenka-zdravia.html" rel="nofollow">VšZP – všeobecné podmienky Peňaženky zdravia</a></p>
    <h2>Čo platí pre všetkých</h2>
    <p>Okrem dobrovoľných benefitov vracajú všetky poisťovne podľa zákona doplatky nad <a href="/ochranny-limit/">ochranný limit</a> dôchodcom, ľuďom s preukazom ŤZP a deťom do 6 rokov. A najviac ušetríte, keď si vyberiete liek s nižším doplatkom: <a href="/">vyhľadajte svoj liek</a>.</p>
    <blockquote>Podmienky benefitov si poisťovne menia aj počas roka. Pred žiadosťou si ich overte priamo u svojej poisťovne. Prehľad sme naposledy overili {VYHODY_OVERENE}.</blockquote>
  </section>"""
    ins_js = """<script>
(function () {
  var f = document.getElementById('ins-form'); if (!f) return;
  var out = document.getElementById('ins-out');
  function v(id, max) { var x = parseFloat((document.getElementById(id).value || '0').replace(',', '.')); return Math.max(0, Math.min(max, isFinite(x) ? x : 0)); }
  function eur(n) { return Math.round(n).toLocaleString('sk-SK') + ' €'; }
  function calc() {
    var A = Math.round(v('ins-a', 6)), C = Math.round(v('ins-c', 8)), da = v('ins-da', 100000), dc = v('ins-dc', 100000);
    var res = [];
    function per(years) {
      // Union: deti bez limitu (ak je v Unione aj rodič), dospelí spolu 300 € na osobu za celú dobu poistenia
      var u = (A > 0 ? dc * years : 0) + Math.min(da * years, 300 * A);
      // Dôvera: 400 € na člena rodiny za celú dobu poistenia (rovnomerné rozdelenie)
      var dvA = A ? Math.min(da * years, 400 * A) : 0, dvC = C ? Math.min(dc * years, 400 * C) : 0;
      // VšZP: každý rok MINI (deti 100 €, dospelí 20 €) alebo MAXI (rodina s deťmi spolu 450 €) – berieme výhodnejšie
      var mini = Math.min(dc, 100 * C) + Math.min(da, 20 * A), maxi = C > 0 && A > 0 ? Math.min(dc + da, 450) : 0;
      return { u: u, d: dvA + dvC, v: Math.max(mini, maxi) * years };
    }
    var y1 = per(1), y3 = per(3), total1 = da + dc;
    var rows = [['Union', y1.u, y3.u], ['Dôvera', y1.d, y3.d], ['VšZP', y1.v, y3.v]];
    var best = rows.slice().sort(function (a, b) { return b[2] - a[2]; })[0];
    var tied = rows.filter(function (r) { return best[2] - r[2] < 1; });
    var t = '<table class="ltable"><thead><tr><th>Poisťovňa</th><th>Vráti za 1. rok</th><th>Spolu za 3 roky</th></tr></thead><tbody>' +
      rows.map(function (r) { return '<tr' + (tied.length === 1 && r === best && r[2] > 0 ? ' class="best"' : '') + '><td><strong>' + r[0] + '</strong></td><td class="num">' + eur(r[1]) + '</td><td class="num">' + eur(r[2]) + '</td></tr>'; }).join('') +
      '</tbody></table>';
    var who = tied.length === 1 ? 'najviac vrátila <b>' + best[0] + '</b>' : (tied.length === 3 ? 'všetky tri poisťovne vrátili rovnako' : 'rovnako najviac vrátili <b>' + tied.map(function (r) { return r[0]; }).join(' a ') + '</b>');
    var note = total1 > 0 ? '<p class="result">Pri doplatkoch ' + eur(total1) + ' ročne by vám za 3 roky ' + who + ', približne <b>' + eur(best[2]) + '</b> z ' + eur(total1 * 3) + '.' +
      (A === 0 && C > 0 ? ' Pri Unione musí byť poistený aj rodič.' : '') + '</p>' : '<p class="result">Zadajte ročné doplatky.</p>';
    out.innerHTML = '<div class="scroll">' + t + '</div>' + note;
  }
  f.addEventListener('input', calc); f.addEventListener('submit', function (e) { e.preventDefault(); }); calc();
})();
</script>"""
    write("/vyhody-poistovni/", page("Ktorá poisťovňa vráti doplatky za lieky – Union, Dôvera, VšZP",
                                     "Porovnanie benefitov zdravotných poisťovní na doplatky za lieky: Union deťom bez limitu, Dôvera 400 € na člena rodiny, VšZP Peňaženka zdravia. Kalkulačka, ktorá poisťovňa sa vám oplatí.",
                                     "/vyhody-poistovni/", body, breadcrumb_ld(crumb_items), ins_js))
    urls.append(("/vyhody-poistovni/", "0.8"))

    # --- AI asistent ---
    crumb_items = [("Domov", "/"), ("AI asistent", None)]
    nd_q = f"Čo sa mení od {zm_counts[3]}?" if zm_counts else "Čo sa mení od budúceho mesiaca?"
    sugg = ["Koľko doplatím za Concor 10 mg?", "Je lacnejšia náhrada za Xarelto 20 mg?", "Ktoré lieky na tlak sú bez doplatku?",
            "Koľko mi vráti poisťovňa, ak som dôchodca?", nd_q, "Ktoré lieky na cukrovku majú výpadok?"]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">{IC["spark"]} AI asistent · beta</p>
    <h1 class="page-h1">Opýtajte sa na lieky a doplatky</h1>
    <p class="page-sub">Asistent hľadá v celom obsahu webu: doplatky a lacnejšie alternatívy, zmeny od budúceho mesiaca, výpadky, lieky podľa ochorenia, ochranný limit aj návody.</p>
  </section>
  <div class="ai-notice" role="note">
    <strong>Odpovedá umelá inteligencia.</strong> Jazykový model odpovedá z údajov tohto webu a môže sa mýliť, preto si údaje overte na stránke lieku. Nenahrádza lekára ani lekárnika. Nezadávajte meno, rodné číslo ani iné osobné údaje. <a href="/ochrana-sukromia/#asistent">Ako spracúvame otázky</a>
  </div>
  <p class="ai-ctx" id="ai-ctx" hidden>Pýtate sa na liek <b>…</b></p>
  <section class="ai-chat" aria-label="Konverzácia s asistentom">
    <div class="ai-log" id="ai-log" aria-live="polite"></div>
    <form class="ai-form" id="ai-form" autocomplete="off">
      <label for="ai-q" class="sr-only">Vaša otázka</label>
      <textarea id="ai-q" rows="1" maxlength="600" placeholder="Napíšte otázku…"></textarea>
      <button type="button" id="ai-mic" class="ai-mic" aria-label="Položiť otázku hlasom" title="Položiť otázku hlasom" hidden><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg></button>
      <button type="submit" id="ai-send" aria-label="Odoslať otázku"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg></button>
    </form>
    <div class="ai-sugg" id="ai-sugg"><p class="eyebrow">Skúste sa opýtať</p>{"".join(f'<button type="button">{esc(x)}</button>' for x in sugg)}</div>
    <button type="button" class="linkish ai-new" id="ai-new" hidden>Začať novú konverzáciu</button>
  </section>"""
    write("/asistent/", page("AI asistent – otázky o liekoch a doplatkoch",
                             "Opýtajte sa AI asistenta na doplatky, lacnejšie alternatívy, zmeny, výpadky liekov a ochranný limit. Odpovedá z údajov MZ SR a ŠÚKL.",
                             "/asistent/", body, breadcrumb_ld(crumb_items), '<script src="/asistent.js" defer></script>', alts=alt_paths("ai")))
    urls.append(("/asistent/", "0.7"))

    # --- cudzojazyčné stránky asistenta a ochranného limitu ---
    for L in LANGS.values():
        sugg = [x.format(next=L["date"](nxt["platnostIso"])) if "{next}" in x else x for x in L["ai_sugg"]] if nxt else \
            [L["ai_sugg_nonext"] if "{next}" in x else x for x in L["ai_sugg"]]
        body = f"""{crumbs_l(L, [(L["home_lbl"], L["root"]), (L["ai_crumb"], None)])}
  <section class="intro">
    <p class="eyebrow">{IC["spark"]} {L["ai_eyebrow"]}</p>
    <h1 class="page-h1">{L["ai_h1"]}</h1>
    <p class="page-sub">{L["ai_sub"]}</p>
  </section>
  <div class="ai-notice" role="note">
    {L["ai_notice"]}
  </div>
  <p class="ai-ctx" id="ai-ctx" hidden>{L["ai_ctx"]} <b>…</b></p>
  <section class="ai-chat" aria-label="{esc(L["ai_chat"])}">
    <div class="ai-log" id="ai-log" aria-live="polite"></div>
    <form class="ai-form" id="ai-form" autocomplete="off">
      <label for="ai-q" class="sr-only">{L["ai_q"]}</label>
      <textarea id="ai-q" rows="1" maxlength="600" placeholder="{esc(L["ai_ph"])}"></textarea>
      <button type="button" id="ai-mic" class="ai-mic" aria-label="{esc(L["ai_mic"])}" title="{esc(L["ai_mic"])}" hidden><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg></button>
      <button type="submit" id="ai-send" aria-label="{esc(L["ai_send"])}"><svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg></button>
    </form>
    <div class="ai-sugg" id="ai-sugg"><p class="eyebrow">{L["ai_try"]}</p>{"".join(f'<button type="button">{esc(x)}</button>' for x in sugg)}</div>
    <button type="button" class="linkish ai-new" id="ai-new" hidden>{L["ai_new"]}</button>
  </section>"""
        write(L["ai"], page_l(L, L["ai_title"], L["ai_desc"], L["ai"], body, alt_paths("ai"), script='<script src="/asistent.js" defer></script>'))
        urls.append((L["ai"], "0.6"))

        body = crumbs_l(L, [(L["home_lbl"], L["root"]), (L["lim_crumb"], None)]) + lim_l(L["lim_body"])
        script_l = """<script>
(function () {
  var M = %s, f = document.getElementById('calc'); if (!f) return;
  var sk = document.getElementById('skupina'), pr = document.getElementById('prijem'), wrap = document.getElementById('prijem-wrap');
  var su = document.getElementById('suma'), out = document.getElementById('vysledok');
  function eur(n) { return n.toLocaleString('%s', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' €'; }
  function calc() {
    var g = sk.value, low = pr.value === 'nizky', s = parseFloat((su.value || '0').replace(',', '.')) || 0;
    wrap.hidden = (g === 'dieta' || g === 'iny');
    if (g === 'iny') { out.innerHTML = M.none; return; }
    var limit = g === 'dieta' ? 0 : low ? 0 : (g === 'ztp' ? 12 : 30);
    var back = Math.max(0, s - limit);
    var txt = M.limit.replace('{l}', eur(limit));
    if (limit === 0) txt += M.zero;
    else if (back >= 3) txt += M.back.replace('{b}', eur(back));
    else if (back > 0) txt += M.carry.replace('{b}', eur(back));
    else txt += M.notyet;
    out.innerHTML = txt;
  }
  f.addEventListener('input', calc); f.addEventListener('change', calc); f.addEventListener('submit', function (e) { e.preventDefault(); });
  calc();
})();
</script>""" % (json.dumps(L["lim_js"], ensure_ascii=False), L["num"])
        write(L["limit"], page_l(L, lim_l(L["lim_title"]), lim_l(L["lim_desc"]), L["limit"], body, alt_paths("limit"), script=script_l))
        urls.append((L["limit"], "0.6"))

    # --- správa upozornení (zrušenie, odobratie liekov) ---
    body = f"""{crumbs([("Domov", "/"), ("Upozornenia e-mailom", None)])}
  <section class="intro">
    <p class="eyebrow">Upozornenia e-mailom</p>
    <h1 class="page-h1">Správa upozornení</h1>
    <p class="page-sub">Tu upravíte, na ktoré lieky vám posielame upozornenia, alebo ich úplne zrušíte. Pri zrušení vymažeme váš e-mail aj zoznam liekov.</p>
  </section>
  <section class="card" id="sprava-root" aria-live="polite">
    <p class="page-sub">Načítavam…</p>
  </section>
  <section class="card" id="sprava-link">
    <h2>Nemáte odkaz na správu?</h2>
    <p class="page-sub">Zadajte e-mail, na ktorý chodia upozornenia. Ak je prihlásený, pošleme naň odkaz, cez ktorý upozornenia upravíte alebo zrušíte. Odkaz nájdete aj v každom e-maile s upozornením.</p>
    <form class="alert-form" id="manage-link-form" novalidate>
      <div class="fields">
        <label class="hp" aria-hidden="true">Web <input name="web" tabindex="-1" autocomplete="off"></label>
        <input type="email" name="email" autocomplete="email" placeholder="vas@email.sk" aria-label="E-mailová adresa" required>
        <button type="submit">Poslať odkaz</button>
      </div>
      <p class="form-msg" aria-live="polite"></p>
    </form>
  </section>"""
    html_page = page("Správa upozornení – doplatkyliekov.sk", "Úprava alebo zrušenie e-mailových upozornení na zmeny doplatkov a výpadky liekov.",
                     "/upozornenia/sprava/", body, script='<script src="/sprava.js" defer></script>')
    write("/upozornenia/sprava/", html_page.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta name="robots" content="noindex">'))

    # --- na vytlačenie: plagát A4 pre ambulancie a lekárne + leták A5 s QR kódom ---
    try:
        import segno
    except ImportError:
        import subprocess
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--user", "segno"], timeout=180, check=False)
        importlib.invalidate_caches()
        import site as _site
        sys.path.append(_site.getusersitepackages())
        segno = importlib.import_module("segno")
    qr_svg = segno.make(BASE + "/", error="m").svg_inline(scale=1, border=0, dark="#000", light=None, omitsize=True).replace("<svg ", '<svg role="img" aria-label="QR kód: doplatkyliekov.sk" ')
    chronic = [x for c in CONDITIONS if c[0] not in ("antibiotika", "pohlavne-hormony", "bolest-zapal") for x in c[3]]
    cand = []
    for g in groups:
        its = [x for x in sorted_items(g) if x["dop"] is not None]
        if len(its) < 2 or not g["f"].startswith("p.o.") or not any(g["a"].startswith(x) for x in chronic):
            continue
        mn, mx = its[0], its[-1]
        gap = mx["dop"] - mn["dop"]
        if gap >= 2 and mx["dop"] <= 40 and mx["konc"] <= 120 and pack_count(mn["pack"]):
            cand.append((gap, g, mn, mx, len(its)))
    cand.sort(key=lambda t: -t[0])
    seen_s, poster_rows = set(), []
    for gap, g, mn, mx, n in cand:
        if g["s"] in seen_s:
            continue
        seen_s.add(g["s"])
        sila = re.sub(r"^.*?x\s*", "", short_pack(mn["pack"])) or g["f"]
        poster_rows.append(f'<tr><td><strong>{esc(g["s"][:1].upper() + g["s"][1:])}</strong> {esc(sila)}<small>{pack_count(mn["pack"])} ks · {n} verzií</small></td>'
                           f'<td class="num">{eur(mn["dop"])} – {eur(mx["dop"])}</td><td class="num save">až {eur(gap)}</td></tr>')
        if len(poster_rows) >= 12:
            break
    mesiac = f"{MESIACE_NOM[int(cur_iso[5:7]) - 1]} {cur_iso[:4]}" if cur_iso else ""
    flyer = f"""<div class="flyer">
      <p class="fl-brand">{CAPSULE}<span>doplatky<b>liekov</b>.sk</span></p>
      <h2>Rovnaký liek, nižší doplatok</h2>
      <p class="fl-lead">Za lieky s rovnakou účinnou látkou môžete v lekárni platiť veľmi rozdielne sumy. Porovnajte si to zadarmo.</p>
      <ul>
        <li>Zadajte názov lieku z balenia alebo receptu</li>
        <li>Uvidíte lacnejšie verzie, ktoré poisťovňa hradí rovnako</li>
        <li>Upozorníme vás na zmenu doplatku alebo výpadok</li>
      </ul>
      <div class="fl-qr">{qr_svg}<p>Naskenujte fotoaparátom<br><b>doplatkyliekov.sk</b></p></div>
      <p class="fl-note">Bezplatná informačná stránka podľa údajov Ministerstva zdravotníctva SR. Nie je reklamou na lieky. O zmene lieku sa poraďte s lekárom alebo lekárnikom.</p>
    </div>"""
    crumb_items = [("Domov", "/"), ("Na vytlačenie", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro no-print">
    <p class="eyebrow">Pre ambulancie, lekárne a kluby dôchodcov</p>
    <h1 class="page-h1">Na vytlačenie</h1>
    <p class="page-sub">Plagát A4 s najväčšími rozdielmi v doplatkoch sa aktualizuje každý mesiac podľa nového zoznamu ministerstva. Leták A5 sa tlačí dvakrát na jeden list A4. Obidva môžete voľne tlačiť a vyvesiť.</p>
    <div class="print-btns"><button type="button" data-print="poster">Vytlačiť plagát A4</button><button type="button" data-print="flyer">Vytlačiť letáky A5</button></div>
  </section>
  <section class="poster" id="poster" aria-label="Plagát A4">
    <header class="po-head">
      <p class="fl-brand">{CAPSULE}<span>doplatky<b>liekov</b>.sk</span></p>
      <h2>Za rovnaký liek môžete platiť menej</h2>
      <p>Lieky s rovnakou účinnou látkou, silou a balením hradí poisťovňa rovnako, ale doplatok v lekárni sa líši. Najväčšie rozdiely pri bežných liekoch na dlhodobú liečbu, {esc(mesiac)}:</p>
    </header>
    <table class="po-table">
      <thead><tr><th>Účinná látka a sila</th><th>Doplatok v lekárni</th><th>Rozdiel na balení</th></tr></thead>
      <tbody>{"".join(poster_rows)}</tbody>
    </table>
    <div class="po-foot">
      <div class="fl-qr">{qr_svg}<p>Váš liek si porovnajte na<br><b>doplatkyliekov.sk</b></p></div>
      <p>Opýtajte sa lekárnika na lacnejšiu verziu. Môže vám ju vydať, ak lekár na recepte nevyznačil, že liek sa nesmie zamieňať. O zmene lieku sa poraďte s lekárom alebo lekárnikom.<br><small>Údaje: Zoznam kategorizovaných liekov MZ SR platný od {esc(PLATNOST)}. Informačný materiál, nie reklama na lieky; poradie určuje len rozdiel v doplatku.</small></p>
    </div>
  </section>
  <section class="flyers" id="flyers" aria-label="Letáky A5">
    {flyer}
    {flyer.replace('role="img" aria-label="QR kód: doplatkyliekov.sk"', 'aria-hidden="true"')}
  </section>
  <style>
    .print-btns {{ display: flex; flex-wrap: wrap; gap: 10px; }}
    .print-btns button {{ font: inherit; font-weight: 600; cursor: pointer; border-radius: 999px; border: 0; background: var(--accent); color: var(--accent-ink); padding: 12px 20px; }}
    .poster, .flyer {{ background: #fff; color: #111; border-radius: 14px; box-shadow: 0 10px 40px -20px #000; font-family: var(--font-body, Onest, sans-serif); }}
    .poster {{ padding: 28px; display: grid; gap: 18px; max-width: 820px; }}
    .poster h2, .flyer h2 {{ font-family: var(--font-display); color: #12211d; font-size: 30px; line-height: 1.1; margin: 0; }}
    .poster p, .flyer p, .flyer li {{ color: #222; }}
    .fl-brand {{ display: flex; align-items: center; gap: 10px; font-family: var(--font-display); font-size: 18px; color: #111; margin: 0; }}
    .fl-brand b {{ color: #087a5f; }}
    .fl-brand .capsule rect {{ stroke: #087a5f; }} .fl-brand .capsule path {{ fill: #087a5f; }}
    .po-table {{ width: 100%; border-collapse: collapse; font-size: 15px; }}
    .po-table th {{ text-align: left; font-size: 12px; text-transform: uppercase; letter-spacing: .08em; color: #555; border-bottom: 2px solid #087a5f; padding: 6px 8px; }}
    .po-table td {{ border-bottom: 1px solid #ddd; padding: 7px 8px; vertical-align: top; color: #111; }}
    .po-table td small {{ display: block; color: #666; font-size: 12px; }}
    .po-table .num {{ font-family: var(--font-mono); white-space: nowrap; }}
    .po-table .save {{ color: #b34a00; font-weight: 700; }}
    .po-foot {{ display: grid; grid-template-columns: auto 1fr; gap: 18px; align-items: center; border-top: 2px solid #087a5f; padding-top: 14px; }}
    .po-foot small {{ color: #555; }}
    .fl-qr {{ display: flex; align-items: center; gap: 12px; }}
    .fl-qr svg {{ width: 110px; height: 110px; padding: 6px; background: #fff; }}
    .fl-qr p {{ margin: 0; font-size: 14px; }}
    .flyers {{ display: grid; gap: 18px; }}
    .flyer {{ padding: 26px; display: grid; gap: 12px; max-width: 560px; }}
    .flyer .fl-lead {{ font-size: 17px; }}
    .flyer ul {{ margin: 0; padding-left: 20px; display: grid; gap: 6px; }}
    .flyer li::marker {{ color: #087a5f; }}
    .fl-note {{ font-size: 12px; color: #555 !important; }}
    @media (max-width: 560px) {{ .po-foot {{ grid-template-columns: 1fr; }} .poster {{ padding: 18px; }} .po-table {{ font-size: 13px; }} }}
    @media print {{
      @page {{ size: A4; margin: 0; }}
      .site-head, .bottom-nav, footer, .crumbs, .no-print, .skip {{ display: none !important; }}
      body.p-poster .flyers, body.p-flyer .poster {{ display: none !important; }}
      html, body {{ height: auto !important; min-height: 0 !important; padding: 0 !important; background: #fff !important; }}
      .wrap, main {{ display: block !important; padding: 0 !important; margin: 0 !important; max-width: none !important; min-height: 0 !important; }}
      .flyers {{ display: block !important; }}
      .poster, .flyer {{ box-shadow: none; border-radius: 0; max-width: none; }}
      .poster {{ padding: 10mm 12mm; }}
      .flyers {{ padding: 6mm 10mm; }}
      .flyers {{ gap: 0; }}
      .flyer {{ height: 135mm; box-sizing: border-box; border: 1px dashed #bbb; padding: 10mm 14mm; break-inside: avoid; }}
      .poster {{ gap: 10px; }}
      .poster h2 {{ font-size: 24pt; }}
      .po-head p {{ font-size: 11pt; }}
      .po-table {{ font-size: 10.5pt; }}
      .po-table td {{ padding: 4px 6px; }}
      .po-table td small {{ font-size: 8.5pt; }}
      .po-foot {{ font-size: 10.5pt; padding-top: 8px; break-inside: avoid; }}
      .fl-qr svg {{ width: 30mm; height: 30mm; }}
    }}
  </style>"""
    script_pr = """<script>
document.querySelectorAll('[data-print]').forEach(function (b) {
  b.addEventListener('click', function () {
    document.body.classList.remove('p-poster', 'p-flyer');
    document.body.classList.add('p-' + b.dataset.print);
    window.print();
  });
});
</script>"""
    write("/na-vytlacenie/", page("Plagát a letáky na vytlačenie – doplatkyliekov.sk",
                                  "Plagát A4 s najväčšími rozdielmi v doplatkoch za lieky a leták A5 s QR kódom pre ambulancie, lekárne a kluby dôchodcov.",
                                  "/na-vytlacenie/", body, breadcrumb_ld(crumb_items), script_pr))
    urls.append(("/na-vytlacenie/", "0.4"))

    # --- dáta pre novinárov, ťahák pre ambulancie, kalkulačka na vloženie (scripts/build_extras.py) ---
    from build_extras import build_extras
    og_jobs = []
    if ny_path:
        og_jobs.append((SITE / "og" / f"novy-rok-{ny['rok']}.jpg", f"Nový rok {ny['rok']}", f"Čo sa mení od 1. januára {ny['rok']}",
                        f"Zdražie {plural_lieky(ny['up'])}, {ny['gone']} vypadne zo zoznamu · dietetické potraviny, pomôcky, ochranný limit",
                        str(ny["down"]), "liekov zlacnie"))
    (SITE / "vlozit").mkdir(parents=True, exist_ok=True)
    for fn in ("okno.js", "embed.js"):
        shutil.copy(ROOT / "templates" / fn, SITE / "vlozit" / fn)
    build_extras({"esc": esc, "eur": eur, "page": page, "write": write, "crumbs": crumbs, "breadcrumb_ld": breadcrumb_ld,
                  "SITE": SITE, "ROOT": ROOT, "BASE": BASE, "PLATNOST": PLATNOST, "cur_iso": cur_iso, "groups": groups, "nxt": nxt,
                  "vyp": vyp, "history": history, "urls": urls, "subst_slug": subst_slug, "month_articles": month_articles,
                  "segno": segno, "sk_date": sk_date, "type_label": type_label, "versioned": versioned, "og_jobs": og_jobs})

    # --- stiahnuté lieky a bezpečnostné oznamy ŠÚKL, zdravotnícke pomôcky ---
    build_oznamy.build_page({"zvysok": zvysok, "esc": esc, "page": page, "write": write, "crumbs": crumbs, "breadcrumb_ld": breadcrumb_ld,
                             "urls": urls, "SITE": SITE}, sukl_oz, oz_recalls, oz_dhpc, by_kod)
    from build_zp_pages import build_zp_pages
    build_zp_pages({"FILTER_JS": FILTER_JS, "esc": esc, "eur": eur, "page": page, "write": write, "crumbs": crumbs, "breadcrumb_ld": breadcrumb_ld,
                    "urls": urls, "SITE": SITE, "DATA": DATA, "slugify": slugify, "plural": plural, "odb": odb})
    from build_info_pages import build_info_pages
    build_info_pages({"esc": esc, "page": page, "write": write, "crumbs": crumbs, "breadcrumb_ld": breadcrumb_ld,
                      "urls": urls, "DATA": DATA})
    from build_ockovanie import build_ockovanie
    build_ockovanie({"esc": esc, "eur": eur, "page": page, "write": write, "crumbs": crumbs, "breadcrumb_ld": breadcrumb_ld, "urls": urls,
                     "products": products, "io_texts": io_texts, "io_kod": io_kod, "platnost": PLATNOST})
    from build_zubar import build_zubar
    build_zubar({"esc": esc, "page": page, "write": write, "crumbs": crumbs, "breadcrumb_ld": breadcrumb_ld,
                 "urls": urls, "DATA": DATA})
    nov = {"esc": esc, "eur": eur, "page": page, "write": write, "crumbs": crumbs, "breadcrumb_ld": breadcrumb_ld, "urls": urls, "DATA": DATA,
           "SITE": SITE, "norm": norm, "platnost": PLATNOST, "sk_date": sk_date}
    from build_prehliadky import build_prehliadky
    from build_nove_ambulancie import build_nove_ambulancie
    bb.build_balenie(nov, bal_rows)
    build_prehliadky(nov)
    build_nove_ambulancie(nov)
    bp.build_pozor(nov, products, pil_map, pozor)
    from build_kviz import build_kviz
    build_kviz(nov, products, groups, bal_rows, vyp, load("zmeny_posledne.json"), sk_date_long, og_jobs)
    from build_vynimky import build_vynimky
    build_vynimky({"esc": esc, "page": page, "write": write, "crumbs": crumbs, "breadcrumb_ld": breadcrumb_ld, "urls": urls})
    from build_hladanie import build_hladanie
    build_hladanie({"SITE": SITE, "CONDITIONS": CONDITIONS})
    # spojené lekárne musia byť hotové pred nemocnicami (najbližšie lekárne a mapa Slovenska v úvode)
    lek_src = DATA / "lekarne.json"
    if lek_src.exists():
        reg_src = DATA / "lekarne_reg.json"
        if reg_src.exists():
            # spojenie s registrami krajov: úradný prevádzkový čas, telefón, zatvorené dni, chýbajúce lekárne
            from merge_lekarne import merge
            lj = json.loads(lek_src.read_text(encoding="utf-8"))
            rj = json.loads(reg_src.read_text(encoding="utf-8"))
            rows_m, reg_site, n_match, n_new = merge(lj["lekarne"], rj.get("lekarne"))
            lj["lekarne"] = rows_m
            lj["zdroj"] = lj.get("zdroj", "") + "; registre zdravotníckych zariadení samosprávnych krajov (e-VÚC), stav " + rj.get("datum", "")
            (SITE / "lekarne.json").write_text(json.dumps(lj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            (SITE / "lekarne_reg.json").write_text(json.dumps({"datum": rj.get("datum", ""), "r": reg_site}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            print(f"lekárne: {n_match} spárovaných s registrom, {n_new} pridaných z registra, spolu {len(rows_m)}")
        else:
            shutil.copyfile(lek_src, SITE / "lekarne.json")
    from build_nemocnice_pages import build_nemocnice_pages, EXTRA_ROWS as NM_EXTRA_ROWS, ZZS_ROWS as NM_ZZS_ROWS
    nem_paths, _ = build_nemocnice_pages({"FILTER_JS": FILTER_JS, "esc": esc, "page": page, "write": write, "crumbs": crumbs, "breadcrumb_ld": breadcrumb_ld,
                                          "urls": urls, "DATA": DATA, "slugify": slugify, "BASE": BASE})
    from build_telo import build_telo
    build_telo({"esc": esc, "page": page, "write": write, "crumbs": crumbs, "breadcrumb_ld": breadcrumb_ld, "urls": urls})
    from build_dp_pages import build_dp_pages
    build_dp_pages({"FILTER_JS": FILTER_JS, "esc": esc, "eur": eur, "page": page, "write": write, "crumbs": crumbs, "breadcrumb_ld": breadcrumb_ld,
                    "urls": urls, "SITE": SITE, "DATA": DATA, "slugify": slugify, "odb": odb})

    # --- lekárne v okolí (OpenStreetMap) ---
    if lek_src.exists():
        # výdajne pomôcok a optiky (OSM, build_lekarne.py) + pobočky poisťovní (build_pobocky.py) → /miesta.json
        miesta, n_vyd, n_pob = [], 0, 0
        if (DATA / "vydajne.json").exists():
            vy = json.loads((DATA / "vydajne.json").read_text(encoding="utf-8"))["vydajne"]
            miesta += vy
            n_vyd = len(vy)
        if (DATA / "pobocky.json").exists():
            pb = json.loads((DATA / "pobocky.json").read_text(encoding="utf-8"))["pobocky"]
            miesta += pb
            n_pob = len(pb)
        (SITE / "miesta.json").write_text(json.dumps({"m": miesta}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        # ambulancie a pohotovosti z registrov VÚC (build_ambulancie.py) → /lekari.json (načíta sa až pri výbere kategórie)
        n_amb = n_aps = n_nem = n_lp = 0
        if (DATA / "lekari.json").exists():
            lk = json.loads((DATA / "lekari.json").read_text(encoding="utf-8"))
            n_amb, n_aps, n_nem = len(lk["lekari"]), len(lk["pohotovosti"]), len(lk.get("nemocnice", []))
            n_lp = len(lk.get("lp_miesta", {}))
            (SITE / "lekari.json").write_text(json.dumps({"d": lk["datum"], "o": lk["odbory"], "l": lk["lekari"]},
                                                         ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            # malý súbor pre pohotovosti, nemocnice a pohotovostné lekárne (rozpis na 45 dní dopredu)
            lim = (dt.date.today() + dt.timedelta(days=45)).isoformat()
            (SITE / "sluzba.json").write_text(json.dumps({
                "d": lk["datum"], "p": lk["pohotovosti"], "n": [r[:8] + [nem_paths.get(r[7], "")] for r in lk.get("nemocnice", [])] + NM_EXTRA_ROWS,
                "z": NM_ZZS_ROWS, "lm": lk.get("lp_miesta", {}),
                "lr": {d: v for d, v in (lk.get("lp_rozpis") or {}).items() if d <= lim}}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        ICONS_MAP = {
            "lekarne": '<path d="M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z"/>',
            "pomocky": '<path d="M7 3h4v2H9v5.2l5.7 7.3H17v2h-3.3L9 13.4V21H7z"/><circle cx="16.5" cy="6.5" r="2.5"/>',
            "optiky": '<path d="M2 12.5a4.5 4.5 0 0 0 9 0h2a4.5 4.5 0 0 0 9 0V11h-1.2L18.5 6H17l2 5h-5.1a2 2 0 0 0-3.8 0H5l2-5H5.5L3.2 11H2zm4.5 2.5A2.5 2.5 0 0 1 4 12.5h5A2.5 2.5 0 0 1 6.5 15zm11 0a2.5 2.5 0 0 1-2.5-2.5h5a2.5 2.5 0 0 1-2.5 2.5z"/>',
            "poistovne": '<path d="M12 2 3 6v2h18V6zM5 10h2v7H5zm4 0h2v7H9zm4 0h2v7h-2zm4 0h2v7h-2zM3 19h18v2H3z"/>',
            "pohotovost": '<path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm-1.6 4.8h3.2v3.6h3.6v3.2h-3.6v3.6h-3.2v-3.6H6.8v-3.2h3.6z"/>',
            "nemocnice": '<path d="M4 21V5l8-3 8 3v16h-6v-5h-4v5zm6.5-14v2h-2v2.5h2v2h3v-2h2V9h-2V7z"/>',
            "lekari": '<path d="M5 3h3v2H7v5a3 3 0 0 0 6 0V5h-1V3h3v7a5 5 0 0 1-4 4.9V16a3 3 0 0 0 6 0v-2.2a2.5 2.5 0 1 1 2 0V16a5 5 0 0 1-10 0v-1.1A5 5 0 0 1 5 10z"/>',
        }
        n_lek = len(json.loads(lek_src.read_text(encoding="utf-8"))["lekarne"])
        n_of = {"lekarne": n_lek, "pomocky": sum(1 for x in (vy if n_vyd else []) if x[7] == "zp"),
                "optiky": sum(1 for x in (vy if n_vyd else []) if x[7] in ("opt", "sluch")), "poistovne": n_pob,
                "pohotovost": n_aps, "lekari": n_amb, "nemocnice": n_nem}
        typ_opts = [("lekarne", "Lekárne", "#087a5f")] + ([("pohotovost", "Pohotovosť", "#c0262d")] if n_aps else []) \
            + ([("lekari", "Lekári", "#1d5fbf")] if n_amb else []) + ([("nemocnice", "Nemocnice", "#8a2357")] if n_nem else []) + ([("pomocky", "Pomôcky", "#0b6b8a"), ("optiky", "Optiky", "#6a4bb3")] if n_vyd else []) \
            + ([("poistovne", "Poisťovne", "#b34700")] if n_pob else [])
        cats_html = "".join(
            f'<button type="button" role="radio" class="mapa-cat" data-typ="{v}" aria-checked="{"true" if v == "lekarne" else "false"}" style="--c:{c}">'
            f'<span class="mapa-cap"><svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor" aria-hidden="true">{ICONS_MAP[v]}</svg></span>'
            f'<span class="mapa-cl-t">{t}</span><span class="mapa-n">{n_of[v]}</span></button>' for v, t, c in typ_opts)
        crumb_items = [("Domov", "/"), ("Lekárne, lekári a pohotovosti", None)]
        body = f"""{crumbs(crumb_items)}
  <header class="mapa-head">
    <h1 class="mapa-h1">Lekárne, lekári a pohotovosti v okolí</h1>
    <p class="mapa-sub">Lekárne, ambulantné pohotovosti, ambulancie lekárov podľa odbornosti, výdajne zdravotníckych pomôcok, optiky a pobočky VšZP, Dôvery a Union na jednej mape.</p>
  </header>
  <section class="mapa" id="lek-root" aria-label="Mapa lekární, lekárov a pobočiek">
    <div class="mapa-map" id="lek-map" aria-label="Mapa"></div>
    <div class="mapa-top">
      <form class="mapa-search" id="lek-form" role="search">
        <svg class="mapa-s-ic" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6.5" fill="none" stroke="currentColor" stroke-width="2.2"/><path d="m15.5 15.5 5 5" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"/></svg>
        <input id="lek-q" type="search" placeholder="Obec, ulica alebo názov" aria-label="Hľadať obec, ulicu alebo názov" autocomplete="off" role="combobox" aria-autocomplete="list" aria-controls="lek-sug" aria-expanded="false">
        <button type="button" id="lek-geo" class="mapa-loc" aria-label="Nájsť miesta pri mne" title="Nájsť miesta pri mne"><svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><circle cx="12" cy="12" r="4" fill="currentColor"/><circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" stroke-width="2"/><path d="M12 1v4M12 19v4M1 12h4M19 12h4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button>
        <ul id="lek-sug" class="mapa-sug" role="listbox" aria-label="Návrhy" hidden></ul>
      </form>
      <div class="mapa-cats" role="radiogroup" aria-label="Čo hľadáte">{cats_html}</div>
    </div>
    <div class="mapa-sheet" id="lek-sheet" data-state="peek">
      <div class="mapa-sheet-head" id="lek-sheet-head">
        <button type="button" class="mapa-grip" id="lek-grip" aria-label="Rozbaliť zoznam" aria-expanded="false" aria-controls="lek-list"><span></span></button>
        <div class="mapa-ctx" id="lek-ctx" hidden><svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21z" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="9.5" r="2.5" fill="currentColor"/></svg><span><span id="lek-ctx-l">Okolie:</span> <b id="lek-ctx-n"></b></span><button type="button" id="lek-ctx-x" class="mapa-ctx-btn">Zmeniť miesto</button></div>
        <p id="lek-msg" class="mapa-count" aria-live="polite">Načítavam miesta…</p>
        <button type="button" class="mapa-here" id="lek-here" hidden>Hľadať v tejto časti mapy</button>
        <div class="mapa-filters">
          <button type="button" class="mapa-chip" id="lek-open" aria-pressed="false"><span class="mapa-dot"></span>Otvorené teraz</button>
          {'<button type="button" class="mapa-chip" id="lek-duty" aria-pressed="false">Pohotovostná služba dnes</button>' if n_lp else ''}
          {'<button type="button" class="mapa-chip" id="lek-zzs" aria-pressed="false" hidden>Stanice záchrannej služby</button>' if NM_ZZS_ROWS else ''}
          <label class="mapa-odb" hidden><span class="sr-only">Odbornosť lekára</span><select id="lek-odb"><option value="">Všetky odbornosti</option></select></label>
          <div class="mapa-ins" id="lek-ins" hidden>
            <button type="button" class="mapa-chip" data-ins="" aria-pressed="true">Všetky</button><button type="button" class="mapa-chip" data-ins="vszp" aria-pressed="false">VšZP</button><button type="button" class="mapa-chip" data-ins="dovera" aria-pressed="false">Dôvera</button><button type="button" class="mapa-chip" data-ins="union" aria-pressed="false">Union</button>
          </div>
        </div>
      </div>
      <ol class="mapa-list" id="lek-list" aria-label="Miesta v oblasti mapy"></ol>
    </div>
  </section>
  <p class="hint mapa-src">Lekárne, výdajne pomôcok a optiky: © prispievatelia OpenStreetMap (ODbL), nemusia byť úplné; pomôcky vydávajú aj mnohé lekárne. Pobočky a ich hodiny: weby VšZP, Dôvery a Union, aktualizované mesačne. Ambulancie, neprítomnosti lekárov a pohotovosti: registre zdravotníckych zariadení samosprávnych krajov (e-VÚC), aktualizované týždenne; ambulancie Košického kraja dopĺňame postupne od decembra 2026. Hodiny si pred cestou overte. Mapové podklady: OpenFreeMap a OpenMapTiles z údajov OpenStreetMap, načítavajú sa z ich serverov; vaša poloha sa nikam neposiela.</p>
  <style>{MAPA_CSS}</style>
  <link rel="preconnect" href="https://tiles.openfreemap.org" crossorigin>
  <link rel="preload" href="/vendor/leaflet/leaflet.js" as="script">"""
        write("/lekarne/", page("Lekárne, lekári a pohotovosti v okolí – mapa", "Najbližšie lekárne, ambulantné pohotovosti, lekári podľa odbornosti, výdajne zdravotníckych pomôcok, optiky a pobočky VšZP, Dôvery a Union podľa polohy alebo obce: adresa, hodiny, neprítomnosti a navigácia.",
                                "/lekarne/", body, breadcrumb_ld(crumb_items), '<script src="/lekarne.js" defer></script>'))
        urls.append(("/lekarne/", "0.6"))

    # --- kto je môj lekár (zdravotné obvody, /api/obvod) ---
    crumb_items = [("Domov", "/"), ("Kto je môj obvodný lekár", None)]
    radios = "".join(f'<label class="ob-r"><input type="radio" name="o" value="{v}"{" checked" if v == 1 else ""}><span>{t}</span></label>'
                     for v, t in ((1, "Všeobecný lekár"), (2, "Pediater"), (3, "Gynekológ"), (4, "Zubár")))
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Zdravotné obvody</p>
    <h1 class="page-h1">Kto je môj obvodný lekár</h1>
    <p class="page-sub">Zadajte obec a ulicu trvalého pobytu. Ukážeme všeobecného lekára, pediatra, gynekológa alebo zubára, ktorému kraj pridelil váš obvod. Ten vás nesmie odmietnuť pre plný stav pacientov.</p>
  </section>
  <section class="card">
    <form id="ob-form" class="ob-form" autocomplete="off">
      <fieldset class="ob-rs"><legend class="lbl">Aký lekár</legend>{radios}</fieldset>
      <label class="lbl" for="ob-q">Obec trvalého pobytu</label>
      <div class="ob-qw"><input id="ob-q" class="filter" type="search" placeholder="napr. Malacky" role="combobox" aria-autocomplete="list" aria-controls="ob-sug" aria-expanded="false">
      <ul id="ob-sug" class="ob-sug" role="listbox" aria-label="Návrhy obcí" hidden></ul></div>
      <div id="ob-ul-box" hidden><label class="lbl" for="ob-ul">Ulica</label><input id="ob-ul" class="filter" type="search" placeholder="napr. Hlavná"></div>
    </form>
    <p id="ob-msg" class="hint" aria-live="polite"></p>
    <ul id="ob-out" class="ob-out"></ul>
  </section>
  <section class="article">
    <h2>Čo je zdravotný obvod</h2>
    <p>Samosprávny kraj určuje každej ambulancii všeobecného lekára, pediatra, gynekológa a zubára ulice, z ktorých nesmie odmietnuť pacienta len preto, že už má veľa pacientov. Platí to pre ľudí s trvalým, prechodným alebo tolerovaným pobytom v obvode. Lekára si však môžete vybrať slobodne: ak vás prijme, môžete chodiť k lekárovi aj mimo svojho obvodu.</p>
    <h2>Čo ak vás obvodný lekár odmietne</h2>
    <p>Zákon mu dovoľuje odmietnuť vás z iného dôvodu, napríklad ak by pre osobný vzťah k vám nevedel objektívne posúdiť váš zdravotný stav. Obráťte sa vtedy na svoj samosprávny kraj. Dôvod odmietnutia preverí a určí lekára, ktorý s vami uzatvorí dohodu.</p>
    <p>Ordinačný čas ukazujeme na dnešný deň podľa registra kraja. Ambulancie inej odbornosti a pohotovosti nájdete na <a href="/lekarne/?typ=lekari">mape lekárov</a>. Koľko lekárov vo vašom okrese chýba, ukazuje <a href="/dostupnost-lekarov/">dostupnosť lekárov v okresoch</a>.</p>
  </section>
  <p class="hint">Zdroj: registre zdravotných obvodov samosprávnych krajov (e-VÚC), načítavané pri vyhľadaní. Pri nejasnostiach kontaktujte odbor zdravotníctva vášho kraja. Pravidlá odmietnutia: <a href="https://www.slov-lex.sk/ezbierky/pravne-predpisy/SK/ZZ/2004/576/" rel="nofollow">zákon č. 576/2004 Z. z.</a>, § 12 ods. 9, 10 a 12, overené 26. 12. 2026.</p>
  <style>
  .ob-rs{{border:0;padding:0;margin:0 0 14px;display:flex;flex-wrap:wrap;gap:8px}}
  .ob-r{{position:relative}}
  .ob-r input{{position:absolute;opacity:0;inset:0;margin:0}}
  .ob-r span{{display:inline-flex;align-items:center;min-height:44px;padding:6px 16px;border-radius:999px;border:1.5px solid var(--line-strong);background:var(--raise,#fff);cursor:pointer;font-weight:500}}
  .ob-r input:checked+span{{background:var(--accent);border-color:var(--accent);color:var(--accent-ink,#fff)}}
  .ob-r input:focus-visible+span{{outline:3px solid var(--ink);outline-offset:2px}}
  .ob-qw{{position:relative}}
  .ob-sug{{position:absolute;z-index:5;left:0;right:0;top:calc(100% + 4px);list-style:none;margin:0;padding:6px;background:var(--surface-solid,#fff);border:1px solid var(--line-strong);border-radius:12px;box-shadow:0 20px 40px -18px rgba(0,0,0,.35)}}
  .ob-sug li{{padding:10px 12px;border-radius:8px;cursor:pointer}}
  .ob-sug li:hover,.ob-sug li.act{{background:var(--accent-soft)}}
  .ob-sug li.none{{cursor:default;color:var(--muted)}}
  #ob-ul-box{{margin-top:12px}}
  .ob-out{{list-style:none;padding:0;margin:8px 0 0;display:grid;gap:12px}}
  .ob-item{{border:1px solid var(--line);border-radius:12px;padding:14px 16px}}
  .ob-meta{{margin:6px 0 0;color:var(--muted);display:flex;flex-wrap:wrap;gap:4px 14px}}
  .ob-cas{{color:var(--ink);font-weight:500}}
  .ob-ul{{margin-top:8px}} .ob-ul summary{{cursor:pointer;color:var(--accent);font-weight:500}} .ob-ul p{{margin:6px 0 0;font-size:16px;color:var(--muted)}}
  .ob-acts{{margin:10px 0 0;display:flex;flex-wrap:wrap;gap:8px 18px}}
  </style>"""
    write("/kto-je-moj-lekar/", page("Kto je môj obvodný lekár – zdravotné obvody podľa ulice",
                                     "Zistite, ktorý všeobecný lekár, pediater, gynekológ a zubár má na starosti vašu ulicu. Podľa registrov zdravotných obvodov samosprávnych krajov.",
                                     "/kto-je-moj-lekar/", body, breadcrumb_ld(crumb_items), '<script src="/obvod.js" defer></script>'))
    urls.append(("/kto-je-moj-lekar/", "0.6"))

    # --- vyhlásenie o prístupnosti ---
    crumb_items = [("Domov", "/"), ("Prístupnosť", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Vyhlásenie o prístupnosti</p>
    <h1 class="page-h1">Prístupnosť webu</h1>
    <p class="page-sub">Chceme, aby web doplatkyliekov.sk mohol používať každý, aj ľudia so zrakovým, sluchovým, pohybovým alebo kognitívnym znevýhodnením a starší ľudia.</p>
  </section>
  <section class="article">
    <h2>Čo web ponúka</h2>
    <ul>
      <li><strong>Zobrazenie</strong> (tlačidlo Aa v hornej lište): tmavý, svetlý alebo automatický režim podľa zariadenia, zväčšenie písma až na 150 % a režim pre slabozrakých s vysokým kontrastom, väčším písmom, podčiarknutými odkazmi a bez animácií.</li>
      <li>Ovládanie klávesnicou vrátane viditeľného zvýraznenia aktívneho prvku a odkazu „Preskočiť na obsah“.</li>
      <li>Štruktúrované nadpisy, popisy formulárov a orientačných prvkov pre čítačky obrazovky.</li>
      <li>Grafy majú textový popis a najdôležitejšie hodnoty sú uvedené aj v texte pod nimi.</li>
      <li>Rozloženie sa prispôsobí mobilu aj zväčšeniu v prehliadači bez vodorovného posúvania.</li>
      <li>Rešpektujeme nastavenie zariadenia „obmedziť pohyb“.</li>
      <li>AI asistent umožňuje klásť otázky vlastnými slovami namiesto prehľadávania tabuliek; odpovede sa čítačke obrazovky oznamujú automaticky.</li>
    </ul>
    <h2>Stav súladu</h2>
    <p>Web sa snaží spĺňať úroveň AA pravidiel WCAG 2.2 a harmonizovanej normy EN 301 549. Je čiastočne v súlade: prístupnosť sme kontrolovali vlastným testovaním, nie nezávislým auditom.</p>
    <p>Známe obmedzenia:</p>
    <ul>
      <li>Grafy vývoja doplatkov sú obrázky s textovým popisom; jednotlivé mesačné hodnoty čítačka obrazovky neprečíta.</li>
      <li>Údaje preberáme zo zoznamu ministerstva v pôvodnom znení, preto názvy balení obsahujú skratky (napríklad „tbl flm“ = filmom obalené tablety).</li>
      <li>Odkazy na externé stránky (ŠÚKL, ministerstvo) nemáme pod kontrolou.</li>
    </ul>
    <h2>Spätná väzba</h2>
    <p>Ak narazíte na prekážku, napíšte nám na <a href="mailto:{CONTACT}">{CONTACT}</a>. Pokúsime sa ju odstrániť alebo vám požadovanú informáciu poskytneme inak.</p>
    <p>Vyhlásenie bolo vypracované {sk_date(dt.date.today().isoformat())}.</p>
  </section>"""
    write("/pristupnost/", page("Vyhlásenie o prístupnosti – doplatkyliekov.sk",
                                "Ako je web doplatkyliekov.sk prístupný: svetlý a tmavý režim, zväčšenie písma, režim pre slabozrakých, ovládanie klávesnicou.",
                                "/pristupnost/", body, breadcrumb_ld(crumb_items)))
    urls.append(("/pristupnost/", "0.3"))

    # --- úvodná stránka zo šablóny ---
    tpl = (ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    # úvod zjednodušený 15. 11. 2026: tri rýchle odkazy (ostatné je v menu a nižšie na stránke)
    if zm_counts:
        n_up, n_down, n_gone, nd_txt = zm_counts
        zm_tile = ("/zmeny/", "trend", f"Zmeny od {nd_txt}", f"{n_down} zlacnení, {n_up} zdražení · {plural_lieky(n_vyp)} s výpadkom", "")
    else:
        zm_tile = ("/zmeny/", "trend", "Zmeny a výpadky", f"{plural_lieky(n_vyp)} s prerušenými dodávkami", "")
    # banner pred zmenou zoznamu (napr. 1. 1. 2027): od zverejnenia nového zoznamu do dňa jeho platnosti
    banner_html = ""
    if zm_counts:
        n_up, n_down, n_gone, nd_txt = zm_counts
        parts = [f"{n_down} {'liek zlacnie' if n_down == 1 else 'lieky zlacnejú' if 2 <= n_down <= 4 else 'liekov zlacnie'}"] if n_down else []
        if n_up:
            parts.append(f"{n_up} {'zdražie' if n_up == 1 else 'zdražejú' if 2 <= n_up <= 4 else 'zdražie'}")
        if n_gone:
            parts.append(f"{n_gone} {'vypadne' if n_gone == 1 else 'vypadnú' if 2 <= n_gone <= 4 else 'vypadne'} zo zoznamu")
        banner_html = (f'<a class="change-banner" href="{ny_path if ny_path and ny_banner else "/zmeny/"}"><strong>Od {nd_txt} sa menia doplatky</strong>'
                       f'<span>{", ".join(parts) or "zmeny v zozname liekov"}. Skontrolujte, či sa týkajú vašich liekov →</span></a>')
    # prelom roka (od zverejnenia januárového zoznamu do 31. 1.): banner „Doplatky od januára RRRR“ so súhrnom aj po 1. 1.
    if ny_path and ny_banner:
        Yb, plati_b = ny["rok"], dt.date.today().isoformat() >= ny["platnost"]
        def _v(n, kmen):  # 1 liek zlacnie/zlacnel, 2–4 lieky zlacnejú/zlacneli, 5 liekov zlacnie/zlacnelo
            fut = {"zlacn": ("zlacnie", "zlacnejú"), "zdraž": ("zdražie", "zdražejú"), "vypad": ("vypadne", "vypadnú")}[kmen]
            past = {"zlacn": "zlacnel", "zdraž": "zdražel", "vypad": "vypadol" if n == 1 else "vypadl"}[kmen]
            if plati_b:
                return past if n == 1 else past + ("i" if 2 <= n <= 4 else "o")
            return fut[1] if 2 <= n <= 4 else fut[0]
        parts = [f"{plural_lieky(ny['down'])} {_v(ny['down'], 'zlacn')}", f"{ny['up']} {_v(ny['up'], 'zdraž')}",
                 f"{ny['gone']} {_v(ny['gone'], 'vypad')} zo zoznamu"]
        lim_b = ", vyššie hranice ochranného limitu" if Yb in PMMZ else ""
        banner_html = (f'<a class="change-banner" href="{ny_path}"><strong>Doplatky od januára {Yb}</strong>'
                       f'<span>{", ".join(parts)}{lim_b}. {"Pozrite si, čo sa zmenilo" if plati_b else "Skontrolujte, či sa týkajú vašich liekov"} →</span></a>')
    tiles = [
        ("/moje-lieky/", "mine", "Moje lieky", "Uložte si lieky, upozorníme vás na zmenu", ""),
        ("/bez-doplatku/", "zero", "Lieky bez doplatku", f"{plural_lieky(zero_total)} plne hradených", ""),
        zm_tile,
    ]
    tiles_html = "".join(f'<a class="tile{cls}" href="{h}">{IC[ic]}<strong>{esc(t)}</strong><span>{esc(sub)}</span></a>'
                         for h, ic, t, sub, cls in tiles)
    # karta s odkazom na mapu (lekárne, výdajne pomôcok, optiky, pobočky poisťovní)
    def _cnt(fn, key, typs=None):
        try:
            src = SITE / fn if fn == "lekarne.json" and (SITE / fn).exists() else DATA / fn
            rows = json.loads(src.read_text(encoding="utf-8"))[key]
            return sum(1 for x in rows if typs is None or x[7] in typs)
        except Exception:  # noqa: BLE001
            return 0
    m_lek, m_zp = _cnt("lekarne.json", "lekarne"), _cnt("vydajne.json", "vydajne", ("zp",))
    m_opt, m_pob = _cnt("vydajne.json", "vydajne", ("opt", "sluch")), _cnt("pobocky.json", "pobocky")
    m_amb, m_aps = _cnt("lekari.json", "lekari"), _cnt("lekari.json", "pohotovosti")
    pin = lambda x, y, c, ic: (f'<g transform="translate({x} {y})"><rect x="-17" y="-10" width="34" height="20" rx="10" fill="#fff"/>'
                               f'<rect x="-15" y="-8" width="15" height="16" rx="8" fill="{c}"/><rect x="-8" y="-8" width="8" height="16" fill="{c}"/>'
                               f'<path d="{ic}" fill="#fff" transform="translate(-12.5 -5.5) scale(.45)"/><circle cx="7.5" cy="0" r="2.6" fill="#1f9d55"/></g>')
    cross = "M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z"
    mapa_svg = ('<svg class="mp-art" viewBox="0 0 320 180" preserveAspectRatio="xMidYMid slice" aria-hidden="true" focusable="false">'
                '<rect width="320" height="180" rx="18" fill="#e4ede8"/>'
                '<path d="M-10 128C60 110 92 150 160 120s110-60 180-40" stroke="#fff" stroke-width="14" fill="none" stroke-linecap="round"/>'
                '<path d="M70-10 96 70l-20 120M210-10l-14 80 40 120M-10 52h340" stroke="#fff" stroke-width="7" fill="none"/>'
                '<path d="M240 130c20-8 44-6 60 4v46h-80z" fill="#cfe3d8"/><circle cx="34" cy="30" r="22" fill="#d6e6dd"/>'
                + pin(86, 44, "#087a5f", cross) + pin(206, 68, "#087a5f", cross) + pin(130, 104, "#0b6b8a", cross)
                + pin(262, 112, "#b34700", cross) + pin(52, 142, "#6a4bb3", cross)
                + '<circle cx="164" cy="74" r="16" fill="#1a73e8" opacity=".18"/><circle cx="164" cy="74" r="7" fill="#1a73e8" stroke="#fff" stroke-width="3"/></svg>')
    cats_links = [("", "Lekárne", m_lek, "#087a5f"), ("?typ=pohotovost", "Pohotovosť", m_aps, "#c0262d"), ("?typ=lekari", "Lekári", m_amb, "#1d5fbf"),
                  ("?typ=pomocky", "Pomôcky", m_zp, "#0b6b8a"),
                  ("?typ=optiky", "Optiky", m_opt, "#6a4bb3"), ("?typ=poistovne", "Poisťovne", m_pob, "#b34700")]
    mapa_html = (f'<section class="mapa-promo" aria-labelledby="mp-h"><a class="mp-main" href="/lekarne/">{mapa_svg}'
                 f'<span class="mp-txt"><strong id="mp-h">Lekárne, lekári a pohotovosti v okolí</strong>'
                 f'<span>Najbližšia lekáreň, pohotovosť, lekár podľa odbornosti, výdajňa pomôcok, optika alebo pobočka poisťovne. Kto má otvorené a ako sa tam dostať.</span>'
                 f'<span class="mp-go">Otvoriť mapu</span></span></a>'
                 f'<nav class="mp-cats" aria-label="Mapa podľa druhu">'
                 + "".join(f'<a href="/lekarne/{q}" style="--c:{c}"><i></i>{t}<b>{n}</b></a>' for q, t, n, c in cats_links if n)
                 + '</nav></section>')
    conds_html = "".join(f'<a href="/choroby/{c[0]}/">{esc(c[1][:1].upper() + c[1][1:])}</a>' for c in CONDITIONS[:8])
    # dizajn „Nočný pulz“ (29. 11. 2026): ukážka výsledku vedľa vyhľadávania a bežiaci pás najväčších úspor;
    # výber rovnaký ako „Kde sa najviac preplatí“ (index.html): tablety ústami, rozdiel aspoň 2 €, bez opioidov
    tops_b = []
    for g in groups:
        l = sorted_items(g)
        if len(l) < 2 or not g["f"].startswith("p.o.") or re.match(r"^(N02A|N07B)", g["a"] or ""):
            continue
        mx = max(l, key=lambda x: x["dop"])
        if mx["dop"] - l[0]["dop"] >= 2 and mx["dop"] <= 40 and (mx["konc"] or 0) <= 120:
            tops_b.append((mx["dop"] - l[0]["dop"], g, mx, l))
    tops_b.sort(key=lambda t: -t[0])
    demo_html = ticker_html = ""
    if tops_b:
        gap, g, mx, l = next((t for t in tops_b if len(t[3]) >= 4), tops_b[0])
        share = round(100 * mx["dop"] / mx["konc"]) if mx["konc"] else 0
        show = l[:3] + [mx] if mx not in l[:3] else l[:4]
        rows_d = "".join(
            f'<span class="hd-n{" me" if x is mx else ""}">{esc(x["name"])}</span>'
            f'<span class="hd-t"><i class="{"best" if x is l[0] else "me" if x is mx else ""}" style="width:{max(3, round(100 * x["dop"] / mx["dop"]))}%"></i></span>'
            f'<span class="hd-v{" best" if x is l[0] else " me" if x is mx else ""}">{eur(x["dop"])}</span>' for x in show)
        yearly = (f'<span class="hd-chip c-save"><b>−{eur(gap * 12)}</b><small>ročne pri 1 balení mesačne</small></span>'
                  if is_chronic(g) else "")
        demo_html = (
                     f'<a class="hero-demo" href="/liek/{esc(mx["slug"])}/" aria-label="Ukážka porovnania: {esc(mx["name"])}, doplatok {eur(mx["dop"])}, '
                     f'najlacnejšia náhrada {esc(l[0]["name"])} za {eur(l[0]["dop"])}">'
                     f'<span class="hd-card" aria-hidden="true"><span class="hd-head"><span><b>{esc(mx["name"])}</b>'
                     f'<small>{esc(g["a"])} · {esc(g["s"].upper())}</small></span>'
                     f'<span class="hd-ring" style="--p:{share}"><span><b>{share} %</b><small>z ceny platíte</small></span></span></span>'
                     f'<span class="hd-rows">{rows_d}</span>'
                     f'<span class="hd-foot"><span>Úspora na balení</span><b>−{eur(gap)}</b></span></span>'
                     f'<span aria-hidden="true">{yearly}<span class="hd-chip c-zero"><b>{f"{zero_total:,}".replace(",", " ")}</b><small>liekov za 0 €</small></span>'
                     f'<span class="hd-chip c-ai">{IC["spark"]}<small>AI prečíta krabičku aj recept</small></span></span></a>')
        items_t = "".join(f'<li><a href="/liek/{esc(t[2]["slug"])}/">{esc(t[2]["name"])} <s>{eur(t[2]["dop"])}</s> → {esc(t[3][0]["name"])} '
                          f'<b>{eur(t[3][0]["dop"])}</b></a></li>' for t in tops_b[:8])
        ticker_html = (f'<section class="ticker" aria-label="Najväčšie úspory: rovnaká látka, nižší doplatok"><div class="tk-track">'
                       f'<ul>{items_t}</ul><ul aria-hidden="true">{items_t.replace("<a ", "<a tabindex=\"-1\" ")}</ul></div></section>')
    for k, v in {"PREFS_HEAD": PREFS_HEAD, "HEADER": site_header("/"), "APPKA": appka_html(), "VIDEA": videa_html(), "TILES": tiles_html, "BANNER": banner_html, "MAPA": mapa_html, "CONDS": conds_html,
                 "DEMO": demo_html, "TICKER": ticker_html,
                 "FRESH": (f'<p class="fresh">Doplatky podľa zoznamu ministerstva platného od {sk_date(cur_iso) if cur_iso else esc(PLATNOST)}'
                           f' · údaje sme naposledy overili {sk_date(dt.date.today().isoformat())} · <a href="/ako-pocitame/">Ako počítame</a></p>'),
                 "FOOTER": podnet_pas("/") + site_footer(esc(PLATNOST)), "BOTTOM": bottom_nav("/"), "PANELS": site_panels("/")}.items():
        tpl = tpl.replace(f"<!--{k}-->", v)
    tpl = tpl.replace('<link rel="canonical" href="https://doplatkyliekov.sk/">', '<link rel="canonical" href="https://doplatkyliekov.sk/">\n' + hreflang_links(alt_paths("root")))
    (SITE / "index.html").write_text(versioned(tpl), encoding="utf-8")
    # --- cudzojazyčné úvodné stránky (preklad slovenskej šablóny, scripts/langs.py) ---
    tpl_src = (ROOT / "templates" / "index.html").read_text(encoding="utf-8")
    for L in LANGS.values():
        tl = tpl_src
        generic = {
            '<html lang="sk">': f'<html lang="{L["code"]}">',
            '<link rel="canonical" href="https://doplatkyliekov.sk/">': f'<link rel="canonical" href="{BASE}{L["root"]}">\n' + hreflang_links(alt_paths("root")),
            '<meta property="og:url" content="https://doplatkyliekov.sk/">': f'<meta property="og:url" content="{BASE}{L["root"]}">',
            '<meta property="og:locale" content="sk_SK">': f'<meta property="og:locale" content="{L["locale"]}">',
            '"inLanguage":"sk"': f'"inLanguage":"{L["code"]}"',
            "new Intl.NumberFormat('sk-SK',": f"new Intl.NumberFormat('{L['num']}',",
            "link.href = '/liek/' + ": f"link.href = '{L['drug']}' + ",
            "const DRUG_BASE = '/liek/';": f"const DRUG_BASE = '{L['drug']}';",
        }
        for a2, b2 in list(generic.items()) + list(L["home"].items()):
            if a2 not in tl:
                raise SystemExit(f"Preklad úvodnej stránky ({L['code']}): v šablóne chýba text: {a2[:70]}")
            tl = tl.replace(a2, b2)
        tiles_l = L["tiles"](L["date"](nxt["platnostIso"]) if nxt else "", n_vyp, zero_total)
        tiles_l_html = "".join(f'<a class="tile{cls}" href="{h}">{IC[ic]}<strong>{esc(t)}</strong><span>{esc(sub)}</span></a>'
                               for h, ic, t, sub, cls in tiles_l)
        for k, v in {"PREFS_HEAD": PREFS_HEAD, "HEADER": site_header_l(L, L["root"]), "TILES": tiles_l_html, "CONDS": conds_html, "APPKA": "", "VIDEA": "", "DEMO": "", "TICKER": "", "BANNER": "", "FRESH": "",
                     "FOOTER": site_footer_l(L, esc(PLATNOST), alt_paths("root")), "BOTTOM": bottom_nav_l(L, L["root"]),
                     "PANELS": site_panels_l(L, L["root"])}.items():
            tl = tl.replace(f"<!--{k}-->", v)
        write(L["root"], tl)
        urls.append((L["root"], "0.8"))



    # --- výsledky prihlásenia na upozornenia ---
    for sl, title, text in [
        ("potvrdene", "Prihlásenie je potvrdené", "Ďakujeme. Keď sa zmení doplatok niektorého z vašich liekov, výrobca ohlási výpadok alebo pribudne lacnejšia alternatíva, pošleme vám e-mail. Upozornenia môžete kedykoľvek upraviť alebo zrušiť na stránke Správa upozornení alebo odkazom v každom e-maile."),
        ("odhlasene", "Boli ste odhlásený", "Upozornenia vám už posielať nebudeme a vaše údaje sme vymazali. Zoznam Moje lieky vo vašom prehliadači zostáva."),
        ("chyba", "Odkaz je neplatný alebo vypršal", "Odkaz na potvrdenie platí 7 dní. Prihláste sa prosím znova na stránke Moje lieky."),
    ]:
        body = f"""  <section class="intro">
    <p class="eyebrow">Upozornenia e-mailom</p>
    <h1 class="page-h1">{esc(title)}</h1>
    <p class="page-sub">{esc(text)}</p>
    <p><a class="cta" href="/moje-lieky/">Moje lieky →</a> {'<a class="cta" href="/upozornenia/sprava/">Správa upozornení →</a>' if sl == "potvrdene" else ""}</p>
  </section>"""
        html_page = page(title, text, f"/upozornenia/{sl}/", body, script='<script src="/sprava.js" defer></script>' if sl == "potvrdene" else "").replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta name="robots" content="noindex">')
        write(f"/upozornenia/{sl}/", html_page)

    # --- 404 ---
    body404 = """  <section class="intro">
    <h1 class="page-h1">Stránka sa nenašla</h1>
    <p class="page-sub">Liek mohol z úradného zoznamu vypadnúť alebo sa zmenil jeho názov. Skúste ho vyhľadať znova.</p>
    <p><a class="cta" href="/">Vyhľadať liek →</a></p>
  </section>"""
    (SITE / "404.html").write_text(versioned(page("Stránka sa nenašla", "Stránka sa nenašla.", "/404", body404)), encoding="utf-8")

    # --- údaje pre AI asistenta (/ai/…) ---
    def strip_html(t):
        t = re.sub(r"<(br|/p|/li|/h2|/h3|/tr)[^>]*>", "\n", t)
        t = re.sub(r"<[^>]+>", "", t)
        t = html.unescape(t)
        return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", t)).strip()

    ai_dir = SITE / "ai"
    shutil.rmtree(ai_dir, ignore_errors=True)
    (ai_dir / "g").mkdir(parents=True)
    gi_of = {}
    for gi, g in enumerate(groups):
        gi_of[id(g)] = gi
    search_items = [[p["kod"], p["name"], gi_of[id(g)]] for g, p in products]
    group_meta = [[g["s"], g["f"], g["a"]] for g in groups]
    (ai_dir / "search.json").write_text(json.dumps({"platnost": PLATNOST, "next": nxt["platnostIso"] if nxt else None,
                                                    "items": search_items, "groups": group_meta},
                                                   ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    shards = defaultdict(dict)
    for gi, g in enumerate(groups):
        rows = []
        for x in sorted(g["i"], key=lambda x: (x["dop"] is None, x["dop"] or 0)):
            flags = []
            if x.get("po"):
                flags.append("predpisuje len: " + ", ".join(odb.get(c, c) for c in x["po"]))
            if x.get("io"):
                flags.append("indikačné obmedzenie" + (" so súhlasom poisťovne" if "ZP" in x["io"] else ""))
            if x.get("gp"):
                flags.append("predpis názvom látky")
            if x.get("olpl"):
                flags.append("recept s modrým pruhom")
            c = next_change(x)
            nx = None if not c else ("vypadne" if c["gone"] else c["dop"])
            st = vyp.get(x["kod"])
            rows.append([x["kod"], x["name"], x["pack"], x["dop"], x["konc"], x["uzp"], x.get("pdop"), type_label(x.get("typ")),
                         x["slug"], "; ".join(flags), nx, [st["stav"], st["od"]] if st else None])
        shards[gi // 100][str(gi)] = {"s": g["s"], "f": g["f"], "a": g["a"], "atc": (atc_chain(g["a"])[-1][1] if atc_chain(g["a"]) else ""),
                                      "latka": f"/latka/{subst_slug[g['s']]}/",
                                      "cond": [c[2] for c in conditions_for(g["a"])], "i": rows}
    for n, d in shards.items():
        (ai_dir / "g" / f"{n}.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    conds_ai = {}
    for slug, short, title, prefixes, intro in CONDITIONS:
        gs_all = [g for g in groups if any(g["a"].startswith(x) for x in prefixes)]
        by_s = defaultdict(list)
        for g in gs_all:
            by_s[g["s"]].append(g)
        subs = []
        for s_, gs in by_s.items():
            its = [x for g in gs for x in g["i"] if x["dop"] is not None]
            if its:
                gaps = [sorted_items(g) for g in gs]
                gap = max([it[-1]["dop"] - it[0]["dop"] for it in gaps if len(it) > 1] + [0])
                subs.append([s_, min(x["dop"] for x in its), len(its), round(gap, 2), f"/latka/{subst_slug[s_]}/"])
        subs.sort(key=lambda r: -r[2])
        conds_ai[slug] = {"nazov": title, "kluc": short, "url": f"/choroby/{slug}/", "popis": intro, "latky": subs[:40],
                          "hu": COND_HU.get(slug, []), "uk": COND_UK.get(slug, [])}
    (ai_dir / "conds.json").write_text(json.dumps(conds_ai, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    docs = []
    for sl, t, d, html_body in articles + [x[:4] for x in month_articles[:6]]:
        for part in re.split(r"(?=<h2>)", html_body):
            txt = strip_html(part)
            if txt:
                docs.append({"t": t, "u": f"/clanky/{sl}/", "x": txt[:1800]})
    docs += [
        {"t": f"Ochranný limit {LIMIT_ROK}", "u": "/ochranny-limit/", "k": "ochranný limit spoluúčasť dôchodca dôchodok vráti vrátenie preplatok ŤZP invalidný dieťa štvrťrok príjem védelmi limit nyugdíjas nyugdíj visszatérítés visszafizet gyerek negyedév захисний ліміт пенсіонер пенсія повернення повертає інвалідність дитина квартал дохід", "x": (
            f"Ochranný limit (limit spoluúčasti) na štvrťrok v roku {LIMIT_ROK}: dieťa do 6 rokov 0 € bez ohľadu na príjem; "
            f"držiteľ preukazu ŤZP alebo invalidný dôchodca a starobný alebo predčasný starobný dôchodca 0 € ak má dôchodok do {LIM_MES} € mesačne "
            f"a celkový príjem do {LIM_STV} € za štvrťrok; pri vyššom príjme ŤZP a invalidní dôchodcovia 12 €, starobní dôchodcovia 30 €. "
            "Hranice dôchodku a príjmu sú 60 % a 180 % priemernej mzdy spred dvoch rokov a menia sa každý rok od 1. januára; limity 0, 12 a 30 € sú stále rovnaké. "
            + "".join(f"Na rok {r} sú hranice {m} € mesačne a {q} € za štvrťrok. " for r in PMMZ if r > LIMIT_ROK for m, q in [limit_hranice(r)]) +
            "Do limitu sa počíta len doplatok za najlacnejší náhradný liek (započítateľný doplatok), nie celý zaplatený doplatok. "
            "Poisťovňa sčíta doplatky sama z údajov lekární, netreba posielať bločky. Sumu nad limit vráti do 90 dní po skončení štvrťroka, "
            "preplatok pod 3 € sa prenáša do ďalšieho štvrťroka. Ľudia s nulovým limitom a deti do 6 rokov doplatok za najlacnejší náhradný liek "
            "v lekárni vôbec neplatia. Započítavajú sa lieky, pomôcky a dietetické potraviny na predpis čiastočne hradené poisťovňou, voľnopredajné nie. "
            "Na stránke Ochranný limit je kalkulačka a prehľad, kam si môžete zapisovať nákupy. "
            "Príklad 1: starobný dôchodca s dôchodkom 700 € mesačne a bez iných príjmov má štvrťročný príjem 2 100 € (700 × 3), "
            f"čo je pod {LIM_STV} €, a dôchodok je pod {LIM_MES} €, preto má limit 0 €: poisťovňa mu vráti všetky započítateľné doplatky za štvrťrok "
            "a doplatok za najlacnejší náhradný liek by nemal platiť už v lekárni. "
            "Príklad 2: starobný dôchodca s dôchodkom 1 100 € mesačne má limit 30 €; ak mu za štvrťrok vznikli započítateľné doplatky 50 €, "
            "poisťovňa mu vráti 20 €.")},
        {"t": "Ako vymeniť liek za lacnejší", "u": "/clanky/ako-usetrit-na-liekoch/", "k": "vymeniť zameniť lacnejší lekárnik recept generikum csere cserélni gyógyszerész generikum замінити заміна фармацевт аптека генерик рецепт", "x": (
            "Lekárnik môže vydať liek s rovnakou účinnou látkou, silou a veľkosťou balenia od iného výrobcu, ak lekár na recepte nevyznačil, "
            "že liek sa nesmie zamieňať. Ak lekár predpisuje názvom účinnej látky, môžete si vybrať ktorýkoľvek liek s touto látkou. "
            "O zmene sa poraďte s lekárom alebo lekárnikom, najmä pri liekoch na epilepsiu, štítnu žľazu alebo riedenie krvi.")},
        {"t": "Čo je doplatok", "u": "/", "x": (
            "Doplatok je maximálna suma, ktorú pacient zaplatí v lekárni za liek na predpis. Zvyšok konečnej ceny hradí zdravotná poisťovňa (úhrada). "
            "Lekáreň môže dať zľavu. Lieky s rovnakou látkou, silou a balením poisťovňa hradí rovnako, líšia sa doplatkom. "
            "Údaje sú zo Zoznamu kategorizovaných liekov Ministerstva zdravotníctva SR, ktorý sa mení každý mesiac. Voľnopredajné lieky v ňom nie sú.")},
        {"t": "Moje lieky", "u": "/moje-lieky/", "x": (
            "Na stránke lieku kliknite na Pridať do Mojich liekov. Zoznam sa uloží len v prehliadači. Ukáže doplatky, lacnejšie alternatívy, "
            "ročný doplatok podľa dávkovania, zmeny od budúceho mesiaca a výpadky. Dá sa vytlačiť pre lekára alebo zdieľať odkazom.")},
        {"t": "Upozornenia e-mailom", "u": "/upozornenia/sprava/", "k": "upozornenie email odhlásiť zrušiť prihlásiť", "x": (
            "Na stránke lieku alebo v Mojich liekoch zadajte e-mail a súhlas. Po potvrdení e-mailom vám pošleme upozornenie, keď sa zmení doplatok, "
            "výrobca ohlási výpadok alebo pribudne lacnejšia alternatíva. Upozornenia upravíte alebo zrušíte na stránke Správa upozornení "
            "alebo odkazom v každom e-maile.")},
        {"t": "Aplikácia a zobrazenie", "u": "/pristupnost/", "x": (
            "Web sa dá pridať na plochu telefónu ako aplikácia (Safari: Zdieľať, Pridať na plochu). Tlačidlo Aa v hornej lište mení farebný režim "
            "(tmavý, svetlý, podľa zariadenia), veľkosť písma a zapína režim pre slabozrakých s vysokým kontrastom.")},
        {"t": "O webe a zdroje údajov", "u": "/o-nas/", "x": (
            f"Web doplatkyliekov.sk prevádzkuje {OPERATOR}. Nie je prepojený s výrobcami, lekárňami ani poisťovňami a nie je reklamou na lieky. "
            f"Zdroje: Zoznam kategorizovaných liekov MZ SR (platný od {PLATNOST}) a hlásenia ŠÚKL o prerušení dodávok. Kontakt: {CONTACT}.")},
    ]
    if zm_counts:
        n_up, n_down, n_gone, nd_txt = zm_counts
        mon = MESIACE_GEN[int(nxt["platnostIso"][5:7]) - 1]
        docs.append({"t": f"Zmeny doplatkov od {nd_txt}", "u": "/zmeny/",
                     "k": f"zmeny mení zmena budúci mesiac {mon} nový zoznam zdražie zlacnie stúpne klesne vypadne változás változik november december jövő hónap drágul olcsóbb зміни зміниться наступного місяця подешевшає подорожчає листопада грудня", "x": (
            f"Podľa nového zoznamu ministerstva od 1. {mon} {nxt['platnostIso'][:4]}: doplatok stúpne pri {n_up} liekoch, klesne pri {n_down}, "
            f"zo zoznamu hradených liekov vypadne {n_gone}. "
            + ("Najväčšie zvýšenia: " + "; ".join(f"{p['name']} z {eur(p['dop'])} na {eur(c['dop'])} (/liek/{p['slug']}/)" for d, g, p, c in zm_ups[:6]) + ". " if zm_ups else "")
            + ("Najväčšie zníženia: " + "; ".join(f"{p['name']} z {eur(p['dop'])} na {eur(c['dop'])} (/liek/{p['slug']}/)" for d, g, p, c in zm_downs[:6]) + ". " if zm_downs else "")
            + ("Vypadnú zo zoznamu: " + "; ".join(f"{p['name']} (/liek/{p['slug']}/)" for g, p in zm_gone[:6]) + ". " if zm_gone else "")
            + "Zoznam všetkých zmien je na stránke Zmeny doplatkov (/zmeny/).")})
    docs.append({"t": "Výhody poisťovní: vrátenie doplatkov", "u": "/vyhody-poistovni/",
                 "k": "poisťovňa benefit výhody union dôvera všzp vrátenie preplatenie deti rodina peňaženka zdravia biztosító kedvezmény visszatérítés gyerekek család страхова пільги повернення діти сім'я union dôvera всзп",
                 "x": ("Benefity nad rámec zákona (overené 25. 10. 2026): Union vracia deťom do 18 rokov doplatky za lieky a dietetické potraviny bez limitu, "
                       "ak je v Unione aj aspoň jeden zákonný zástupca; dospelým spolu až 300 € za celú dobu poistenia pri splnení preventívnych prehliadok; "
                       "žiada sa v aplikácii alebo Online pobočke. Dôvera: až 400 € na každého člena rodiny (rodičia a deti do 18 rokov), jednorazový kredit, "
                       "podmienka preventívka u všeobecného lekára a zubára, žiadosť v aplikácii do konca marca nasledujúceho roka. VšZP Peňaženka zdravia: "
                       "deti do 18 rokov až 100 € ročne (MINI), deti s rodičmi spolu až 450 € ročne (MAXI), dospelí až 20 € ročne; doklad o úhrade nahrať do "
                       "aplikácie do 60 dní; podmienkou sú preventívne prehliadky. Voľnopredajné lieky a pomôcky sa nepreplácajú. Podmienky si overte u poisťovne.")})
    docs.append({"t": "Výpadky liekov", "u": "/vypadky/", "k": "výpadok výpadky nedostupný chýba prerušené dodávky kiesés hiány nem kapható szállítás", "x": (
        f"Podľa hlásení ŠÚKL má prerušené alebo ukončené dodávky {plural_lieky(n_vyp)} hradených poisťovňou. "
        "Pri každom je uvedená dostupná alternatíva s rovnakou látkou. Dostupnosť v konkrétnej lekárni sa líši.")})
    docs.append({"t": "Doplatky v číslach", "u": "/statistiky/", "x": (
        f"V zozname je {plural_lieky(len(products))}, bez doplatku {zero_total}. "
        + (f"Jednoduchý priemer doplatku za balenie bol {eur(months[0][1])} v {MESIACE[int(months[0][0][5:7]) - 1]} {months[0][0][:4]} "
           f"a {eur(months[-1][1])} v {MESIACE[int(months[-1][0][5:7]) - 1]} {months[-1][0][:4]}." if len(months) >= 2 else ""))})
    (ai_dir / "docs.json").write_text(json.dumps(docs, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    # --- náhľadové obrázky na zdieľanie (vyžaduje Pillow; ak chýba, skúsi ho doinštalovať) ---
    try:
        try:
            import og as ogmod  # noqa: PLC0415
        except ImportError:
            import subprocess  # noqa: PLC0415
            subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "--user", "pillow"], timeout=180, check=False)
            import site as _site  # noqa: PLC0415
            importlib.invalidate_caches()
            sys.path.append(_site.getusersitepackages())
            import og as ogmod  # noqa: PLC0415
        ogd = SITE / "og"
        ogmod.render(ogd / "default.jpg", "Porovnanie doplatkov", "Rovnaká účinná látka, nižší doplatok.",
                     f"{plural_lieky(len(products))} hradených poisťovňou · lacnejšie alternatívy, zmeny, výpadky")
        for s_, gs in by_subst.items():
            its = [x for g in gs for x in g["i"] if x["dop"] is not None]
            if not its:
                continue
            ch = atc_chain(gs[0]["a"])
            gap = max([sorted_items(g)[-1]["dop"] - sorted_items(g)[0]["dop"] for g in gs if len(sorted_items(g)) > 1] + [0])
            lo = min(x["dop"] for x in its)
            ogmod.render(ogd / "latka" / f"{subst_slug[s_]}.jpg", "Účinná látka", s_,
                         f"{plural_lieky(len(its))}" + (f" · {ch[-1][1]}" if ch else ""),
                         "bez doplatku" if lo == 0 else f"od {eur(lo)}",
                         "najnižší doplatok" + (f", rozdiel až {eur(gap)}" if gap >= 0.5 else ""),
                         big_color=(69, 240, 192) if lo == 0 else (255, 178, 107))
        for slug, short, title, prefixes, intro in CONDITIONS:
            its = [x for g in groups if any(g["a"].startswith(px) for px in prefixes) for x in g["i"] if x["dop"] is not None]
            if its:
                ogmod.render(ogd / "choroby" / f"{slug}.jpg", "Lieky podľa ochorenia", title, f"{plural_lieky(len(its))} hradených poisťovňou",
                             str(sum(1 for x in its if x["dop"] == 0)), "liekov bez doplatku", big_color=(69, 240, 192))
        for job in og_jobs:
            ogmod.render(*job, big_color=(69, 240, 192))
        print("Náhľadové obrázky vytvorené.")
    except Exception as e:  # noqa: BLE001
        print("Náhľadové obrázky sa nevytvorili:", e)

    # --- presmerovania zaniknutých stránok liekov (liek vypadol zo zoznamu → stránka látky) ---
    # data/stranky_archiv.json: {slug lieku: cesta k stránke látky}; ukladá ho denná aktualizácia (git add -A data)
    arch_f = DATA / "stranky_archiv.json"
    arch = json.loads(arch_f.read_text(encoding="utf-8")) if arch_f.exists() else {}
    cur_paths = {u for u, _ in urls}
    for g in groups:
        for x in g["i"]:
            if x.get("slug") and g["s"] in subst_slug:
                arch[x["slug"]] = f"/latka/{subst_slug[g['s']]}/"
    gone = arch.pop("_zaniknute", {})  # slug → dátum, odkedy stránka neexistuje
    today_iso = dt.date.today().isoformat()
    for sl in arch:
        if f"/liek/{sl}/" in cur_paths:
            gone.pop(sl, None)
        else:
            gone.setdefault(sl, today_iso)
    redir = []
    # Cloudflare Pages dovolí najviac 2000 statických presmerovaní (6 na liek, s lomkou aj bez): prednosť majú naposledy vypadnuté
    for sl in sorted(gone, key=lambda k: gone[k], reverse=True)[:320]:
        lp = arch[sl]
        for src, dst in ((f"/liek/{sl}/", lp if lp in cur_paths else "/"), (f"/hu/gyogyszer/{sl}/", "/hu/"), (f"/uk/liky/{sl}/", "/uk/")):
            redir += [(src, dst), (src.rstrip("/"), dst)]
    # Cloudflare v produkcii _redirects pre tieto cesty neuplatňuje (v náhľade áno), preto aj statická stránka
    # s vysvetlením, odkazom na látku, kanonickou adresou látky a noindex – nie chyba 404
    latka_name = {f"/latka/{v}/": k for k, v in subst_slug.items()}
    for sl in sorted(gone, key=lambda k: gone[k], reverse=True)[:600]:
        lp = arch[sl] if arch[sl] in cur_paths else "/"
        ln = latka_name.get(lp)
        when = gone[sl]
        msg = (f'<section class="intro"><p class="eyebrow">Liek mimo zoznamu</p><h1 class="page-h1">Tento liek už poisťovňa nehradí</h1>'
               f'<p class="page-sub">Liek z tejto adresy od {sk_date(when)} nie je v zozname liekov hradených zdravotnou poisťovňou '
               f'(môže sa ešte predávať, no zaplatíte plnú cenu).</p></section>'
               f'<section class="card"><h2>Čo teraz</h2><p>'
               + (f'Pozrite <a href="{lp}">hradené lieky s látkou {esc(ln)}</a> a porovnajte doplatky. ' if ln else
                  '<a href="/">Vyhľadajte liek</a> podľa názvu alebo účinnej látky. ')
               + 'O zmene lieku sa poraďte s lekárom alebo lekárnikom.</p></section>')
        html_ = page("Liek už nie je hradený poisťovňou", "Tento liek už nie je v zozname liekov hradených poisťovňou.",
                     lp, msg, "")
        html_ = html_.replace("<head>", '<head>\n<meta name="robots" content="noindex,follow">', 1)
        write(f"/liek/{sl}/", html_)
    try:
        arch_f.write_text(json.dumps({**arch, "_zaniknute": gone}, ensure_ascii=False, separators=(",", ":"), sort_keys=True), encoding="utf-8")
    except OSError:
        pass
    (SITE / "_redirects").write_text("".join(f"{a} {b} 301\n" for a, b in redir), encoding="utf-8")
    print(f"Presmerovania zaniknutých stránok liekov: {len(redir) // 6}")

    # --- sitemap ---
    # lastmod len podľa skutočnej zmeny: pri liekoch a látkach posledný mesiac, v ktorom sa zmenila cena alebo zloženie
    # skupiny; keby sa každý mesiac zmenil pri všetkých stránkach, Google by ho prestal brať vážne
    grp_lm = {}
    for g in groups:
        kods, prev, last = [x["kod"] for x in g["i"]], None, None
        for iso, pr in history:
            now = [pr.get(k) for k in kods]
            if prev is not None and now != prev:
                last = iso
            prev = now
        grp_lm[id(g)] = max(last or "", STRANKY_UPRAVENE)
    url_lm = {f"/liek/{p['slug']}/": grp_lm[id(g)] for g, p in products}
    url_lm.update({f"/latka/{subst_slug[s]}/": max(grp_lm[id(g)] for g in gs) for s, gs in by_subst.items()})
    url_lm.update({f"/clanky/{x[0]}/": max(min(x[4], dt.date.today().isoformat()), STRANKY_UPRAVENE) for x in month_articles})
    url_lm["/vypadky/"] = max(vdate or "", STRANKY_UPRAVENE)
    for u in ("/", "/zmeny/", "/lieky/", "/skupiny/", "/bez-doplatku/", "/statistiky/", "/index-doplatkov/", ny_path):
        url_lm[u] = max(lastmod or "", STRANKY_UPRAVENE)

    def lm(u):
        return f"<lastmod>{url_lm.get(u, STRANKY_UPRAVENE)}</lastmod>"
    # maďarské a ukrajinské stránky liekov (vyše 9 tisíc) nie sú v mape stránok, aby Google najprv spracoval slovenské;
    # stránky ostávajú funkčné a Google ich nájde cez odkazy hreflang (rozhodnutie 12. 11. 2026)
    sm_urls = [(u, pr) for u, pr in urls if not re.match(r"^/(hu/gyogyszer|uk/liky)/.+", u)]
    sm = "".join(f"<url><loc>{BASE}{esc(u)}</loc>{lm(u)}<priority>{pr}</priority></url>\n" for u, pr in sm_urls)
    (SITE / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + sm + "</urlset>\n", encoding="utf-8")

    inline_home_css()

    n_atc = len([u for u, _ in urls if u.startswith("/skupina/")])
    print(f"Vygenerované: {len(products)} stránok liekov, {len(by_subst)} látok, {n_atc} skupín, "
          f"sitemap s {len(sm_urls)} z {len(urls)} adries. História: {len(history)} mesiacov, "
          f"budúci zoznam: {'áno' if nxt else 'nie'}, výpadky: {len(vyp)}.")


if __name__ == "__main__":
    build()
