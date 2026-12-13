"""Stránka /ockovanie/: povinné očkovanie, ktoré očkovacie látky hradí poisťovňa a komu, a za čo sa platí.

- Povinné pravidelné očkovanie: očkovací kalendár ÚVZ SR na rok 2026 (príloha 1), vyhláška MZ SR č. 585/2008 Z. z. – ručne (KALENDAR).
- Hradené očkovacie látky: automaticky zo Zoznamu kategorizovaných liekov MZ SR (ATC J07 v data/full.json) vrátane cien,
  doplatku a textu indikačného obmedzenia (komu je vakcína hradená) z data/ref.json.
- Zaočkovanosť: administratívna kontrola očkovania ÚVZ SR (ZAOCK) – ručne, s dátumom a zdrojom.
"""
import re

KALENDAR = [
    ("3. mesiac (od 10. týždňa)", "Hexavakcína (záškrt, tetanus, čierny kašeľ, žltačka B, hemofilové nákazy, detská obrna) + pneumokoky", "1. dávka"),
    ("5. mesiac", "Hexavakcína + pneumokoky", "2. dávka"),
    ("11. mesiac", "Hexavakcína + pneumokoky", "3. dávka"),
    ("15. – 18. mesiac", "Osýpky, mumps, ružienka (MMR)", "1. dávka"),
    ("5. rok", "Osýpky, mumps, ružienka (MMR)", "2. dávka"),
    ("6. rok", "Záškrt, tetanus, čierny kašeľ, detská obrna", "preočkovanie"),
    ("13. rok", "Záškrt, tetanus, čierny kašeľ, detská obrna", "preočkovanie"),
    ("od 30 rokov, potom každých 15 rokov", "Záškrt a tetanus (dospelí)", "preočkovanie"),
]
KALENDAR_ZDROJ = ("https://www.uvzsr.sk/web/uvz/ockovaci-kalendar-na-rok-2026", "ÚVZ SR, očkovací kalendár na rok 2026")
ZAOCK = {"k": "31. 8. 2024", "rozpatie": "93,9 – 96,1", "kraje": "90,1 – 97,5", "najnizsi_kraj": "Trenčiansky kraj",
         "najnizsi_okres": ("Spišská Nová Ves", "77,4", "preočkovanie v 13. roku proti záškrtu, tetanu, čiernemu kašľu a detskej obrne"),
         "zdroj": ("https://www.teraz.sk/slovensko/t-cervenova-zaockovanost-deti-na/875614-clanok.html", "TASR podľa ÚVZ SR, 3. 5. 2025")}
# skrátený názov ochorenia podľa ATC (pre stĺpec „Proti čomu“)
PROTI = [("J07AJ", "čierny kašeľ (+ záškrt, tetanus)"), ("J07AL", "pneumokoky"), ("J07AM", "záškrt a tetanus"), ("J07BB", "chrípka"),
         ("J07BC01", "žltačka typu B"), ("J07BC02", "žltačka typu A"), ("J07BD", "osýpky, mumps, ružienka"), ("J07BH", "rotavírusy"),
         ("J07BM", "HPV (rakovina krčka maternice a iné)"), ("J07BX05", "RSV"), ("J07CA02", "záškrt, tetanus, čierny kašeľ, detská obrna"),
         ("J07CA09", "hexavakcína (6 ochorení)"), ("J07", "iné")]


def _proti(atc):
    return next(t for a, t in PROTI if atc.startswith(a))


def _komu(txt):
    """Skrátený text indikačného obmedzenia: bez úvodnej formuly, prvá veta/odsek."""
    t = re.sub(r"\s+", " ", txt or "").strip()
    t = re.sub(r"^Vakcína ako (plne )?hradená liečba sa (môže )?indik(uje|ovať)( na)?:?\s*", "", t)
    t = re.sub(r"vyhlášky( Ministerstva zdravotníctva Slovenskej republiky)? č\. ?585/ ?2008 Z\. z\.[^.;]*?(\(ďalej len „vyhláška“\))?", "vyhlášky", t)
    if not t or (len(t) > 1 and t[1] == ")"):
        return t
    return t[:1].upper() + t[1:]


def build_ockovanie(c):
    esc, eur, page, write, crumbs, breadcrumb_ld, urls = c["esc"], c["eur"], c["page"], c["write"], c["crumbs"], c["breadcrumb_ld"], c["urls"]
    products, io_texts, io_kod, platnost = c["products"], c["io_texts"], c["io_kod"], c.get("platnost", "")
    vac = sorted(((g, p) for g, p in products if g["a"].startswith("J07")), key=lambda t: (_proti(t[0]["a"]), t[1]["name"]))
    rows = []
    for g, p in vac:
        codes = io_kod.get(p["kod"], [])
        komu = "".join(f"<li>{esc(_komu(io_texts.get(k, '')))}</li>" for k in codes if io_texts.get(k))
        komu_html = (f'<details class="oc-komu"><summary>Komu je hradená</summary><ul>{komu}</ul></details>' if komu
                     else "<small>podmienky úhrady nájdete na stránke vakcíny</small>")
        dop = p.get("dop") or 0
        rows.append(f'<tr><th scope="row"><a href="/liek/{esc(p["slug"])}/">{esc(p["name"])}</a><small>{esc(_proti(g["a"]))}</small>{komu_html}</th>'
                    f'<td class="mono">{eur(p.get("konc"))}</td><td class="mono {"oc-zero" if not dop else ""}">{"0 €" if not dop else eur(dop)}</td></tr>')
    n_free = sum(1 for _, p in vac if not p.get("dop"))
    kal = "".join(f'<tr><th scope="row">{esc(a)}</th><td>{esc(b)}<small>{esc(d)}</small></td></tr>' for a, b, d in KALENDAR)
    Z = ZAOCK
    crumb_items = [("Domov", "/"), ("Očkovanie", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Prevencia</p>
    <h1 class="page-h1">Očkovanie: čo je zadarmo a čo platíte</h1>
    <p class="page-sub">Povinné očkovanie detí platí poisťovňa celé. Pri ostatných vakcínach záleží na veku a zdravotnom stave: pozrite, komu ich poisťovňa hradí a koľko stoja.</p>
    <!--art--><div class="kp-hero"><div class="kp-big"><b>{len(vac)}</b><span>hradených vakcín v zozname</span></div><div class="kp-big s"><b>{n_free}</b><span>bez doplatku</span></div><div class="kp-big s w"><b>{Z["rozpatie"].split(" – ")[0]} %</b><span>zaočkovanosť detí, najslabší ročník</span></div></div><!--/art-->
  </section>
  <section class="card">
    <h2>Povinné očkovanie (hradí poisťovňa)</h2>
    <table class="kp-t oc-kal"><thead><tr><th scope="col">Kedy</th><th scope="col">Proti čomu</th></tr></thead><tbody>{kal}</tbody></table>
    <p class="hint">Očkuje všeobecný lekár pre deti a dorast, dospelých všeobecný lekár. Ak sa termín nestihne, lekár postupuje podľa náhradnej schémy vyhlášky č. 585/2008 Z. z. Zdroj: <a href="{KALENDAR_ZDROJ[0]}" rel="nofollow">{KALENDAR_ZDROJ[1]}</a>.</p>
  </section>
  <section class="card" id="vakciny">
    <h2>Ktoré vakcíny hradí poisťovňa</h2>
    <p>Vakcíny v zozname kategorizovaných liekov poisťovňa uhradí <strong>len skupinám uvedeným v indikačnom obmedzení</strong>, napríklad v rámci povinného očkovania, deťom určitého veku, seniorom alebo chronicky chorým. Ak do skupiny nepatríte, platíte celú cenu.</p>
    <div class="oc-tw"><table class="kp-t oc-t"><thead><tr><th scope="col">Vakcína</th><th scope="col">Cena</th><th scope="col">Doplatok</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>
    <p class="hint">Cena a doplatok za balenie podľa Zoznamu kategorizovaných liekov MZ SR{f" platného od {esc(platnost)}" if platnost else ""}; aktualizuje sa automaticky každý mesiac. Doplatok platí pre tých, ktorým je vakcína hradená.</p>
  </section>
  <section class="card">
    <h2>Za čo platíte</h2>
    <ul class="kp-how">
      <li><strong>Vakcíny mimo zoznamu</strong>, napríklad proti kliešťovej encefalitíde, meningokokom, ovčím kiahňam alebo cestovné očkovania, platíte celé. Cenu povie lekár alebo lekáreň.</li>
      <li><strong>Hradená vakcína mimo určenej skupiny</strong>, napríklad očkovanie proti HPV po 15. roku alebo proti pneumokokom zdravému dospelému pod 59 rokov, je za plnú cenu.</li>
      <li><strong>Poisťovne na očkovanie prispievajú</strong> v rámci bonusových programov. Napríklad VšZP od januára 2026 prepláca polovicu ceny vakcíny proti RSV pre tých, ktorým nie je hradená. Prehľad príspevkov nájdete vo <a href="/vyhody-poistovni/">výhodách poisťovní</a>.</li>
    </ul>
  </section>
  <section class="card">
    <h2>Zaočkovanosť detí</h2>
    <p>Pri administratívnej kontrole očkovania k {Z["k"]} bola zaočkovanosť kontrolovaných ročníkov detí na Slovensku <strong>{Z["rozpatie"]} %</strong>, v krajoch {Z["kraje"]} % (najnižšie {Z["najnizsi_kraj"]}). Pri niektorých očkovaniach klesla pod 95 %, ktoré sa považuje za hranicu kolektívnej imunity. Najnižšiu hodnotu mal okres {Z["najnizsi_okres"][0]}: {Z["najnizsi_okres"][1]} % pri {Z["najnizsi_okres"][2]}.</p>
    <p class="hint">Zdroj: <a href="{Z["zdroj"][0]}" rel="nofollow">{Z["zdroj"][1]}</a>. Zaočkovanosť podľa jednotlivých okresov zverejňujú regionálne úrady verejného zdravotníctva.</p>
  </section>
  <section class="card">
    <h2>Kde zistiť viac</h2>
    <ul class="plain kp-links">
      <li><a href="{KALENDAR_ZDROJ[0]}" rel="nofollow">Očkovací kalendár ÚVZ SR</a> <small>povinné, odporúčané a dobrovoľné očkovania</small></li>
      <li><a href="/vyhody-poistovni/">Výhody poisťovní</a> <small>príspevky na očkovanie</small></li>
      <li><a href="/lekarne/?typ=lekari">Lekári na mape</a> <small>všeobecní lekári a pediatri</small></li>
    </ul>
  </section>
  <style>
  .kp-how{{padding-left:1.1em;display:grid;gap:8px}}
  .kp-t{{width:100%;border-collapse:collapse;margin:14px 0}}
  .kp-t th,.kp-t td{{text-align:left;vertical-align:top;padding:10px 6px;border-top:1px solid var(--line)}}
  .kp-t thead th{{font-size:16px;color:var(--muted);font-weight:500}}
  .kp-t th[scope=row]{{font-weight:500}}
  .kp-t small{{display:block;color:var(--muted);font-weight:400}}
  .oc-kal th[scope=row]{{width:34%}}
  .oc-t td{{text-align:right;white-space:nowrap}} .oc-t thead th:not(:first-child){{text-align:right}}
  .oc-zero{{color:var(--save);font-weight:600}}
  .oc-komu summary{{cursor:pointer;color:var(--accent);font-size:15px;font-weight:400;margin-top:4px}}
  .oc-komu ul{{margin:6px 0 0;padding-left:1.1em;font-weight:400;font-size:15px;display:grid;gap:6px}}
  .kp-links li{{padding:6px 0}} .kp-links small{{color:var(--muted);margin-left:6px}}
  </style>"""
    faq = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": "Platí sa za povinné očkovanie detí?",
         "acceptedAnswer": {"@type": "Answer", "text": "Nie. Povinné pravidelné očkovanie podľa očkovacieho kalendára hradí zdravotná poisťovňa v plnej výške."}},
        {"@type": "Question", "name": "Komu poisťovňa hradí očkovanie proti HPV?",
         "acceptedAnswer": {"@type": "Answer", "text": "Podľa zoznamu kategorizovaných liekov je vakcína proti HPV hradená dievčatám aj chlapcom, ak prvú dávku dostanú v 13. až 15. roku života; hradená je dvojdávková schéma."}},
        {"@type": "Question", "name": "Komu je hradené očkovanie proti pneumokokom?",
         "acceptedAnswer": {"@type": "Answer", "text": "Deťom v rámci povinného očkovania, ľuďom od 59 rokov, chronicky chorým a obyvateľom zariadení sociálnych služieb podľa indikačného obmedzenia vakcíny."}},
    ]}
    write("/ockovanie/", page("Očkovanie – čo hradí poisťovňa, komu a koľko stoja vakcíny",
                              f"Povinné očkovanie detí hradí poisťovňa celé. {len(vac)} vakcín v zozname kategorizovaných liekov: komu sú hradené, cena a doplatok. Zaočkovanosť detí na Slovensku.",
                              "/ockovanie/", body, [breadcrumb_ld(crumb_items), faq]))
    urls.append(("/ockovanie/", "0.6"))
    return 1
