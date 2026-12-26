"""Stránka /zubar/: čo u zubára platí poisťovňa a čo doplácate, zubné ambulancie a pohotovosti podľa krajov.

Pravidlá úhrady sú ručne overené (ZUBAR nižšie, s dátumom a zdrojmi): zákon č. 577/2004 Z. z. (§ 2, § 3 ods. 5 – 7,
príloha č. 2), revízne pravidlá stomatologických výkonov VšZP účinné od 1. 4. 2026, verejná ochrankyňa práv (RTG pri
preventívke), NCZI (účasť na preventívnych prehliadkach). Počty ambulancií a zubných pohotovostí sa berú automaticky
z data/lekari.json (registre e-VÚC, build_ambulancie.py).
"""
import json
from urllib.parse import quote

ZUBAR = {
    "overene": "12. 12. 2026",
    "preventivka_pct": "46,3",
    "preventivka_rok": "2024",
    "zdroje": [
        ("https://www.slov-lex.sk/ezbierky/pravne-predpisy/SK/ZZ/2004/577/", "Zákon č. 577/2004 Z. z. o rozsahu zdravotnej starostlivosti (§ 2, § 3, príloha č. 2)"),
        ("https://www.slov-lex.sk/ezbierky/pravne-predpisy/SK/ZZ/2004/576/", "Zákon č. 576/2004 Z. z. o zdravotnej starostlivosti (§ 12 ods. 9 a 10, obvodný zubár a plný stav), overené 26. 12. 2026"),
        ("https://www.vszp.sk/files/poskytovatelia/zdravotna-starostlivost/revizne-pravidla/reviznepravidla-stomatologia-pdf.pdf", "VšZP: revízne pravidlá stomatologických výkonov, účinné od 1. 4. 2026"),
        ("https://vop.gov.sk/wp-content/uploads/2025/07/Tlacova-sprava-VOP-23.-07.-2025.pdf", "Verejná ochrankyňa práv: RTG pri preventívnej prehliadke (23. 7. 2025)"),
        ("https://www.nczisk.sk/Documents/aktuality/tlacove_spravy/2025/TS_Ustne_zdravie_a_preventivne_prehliadky_06102025.pdf", "NCZI: Ústne zdravie a preventívne prehliadky (6. 10. 2025)"),
        ("https://eur-lex.europa.eu/eli/reg/2024/1849/oj", "Nariadenie (EÚ) 2024/1849 (koniec amalgámu)"),
    ],
}

KRAJ = [("bsk", "Bratislavský kraj"), ("ttsk", "Trnavský kraj"), ("tsk", "Trenčiansky kraj"), ("nsk", "Nitriansky kraj"),
        ("zsk", "Žilinský kraj"), ("bbsk", "Banskobystrický kraj"), ("psk", "Prešovský kraj"), ("ksk", "Košický kraj")]
MAPA = "/lekarne/?typ=lekari&odb=" + quote("Zubné lekárstvo")


def _sk_date(iso):
    try:
        y, m, d = str(iso)[:10].split("-")
        return f"{int(d)}. {int(m)}. {y}"
    except ValueError:
        return ""


def build_zubar(c):
    esc, page, write, crumbs, breadcrumb_ld, urls, DATA = c["esc"], c["page"], c["write"], c["crumbs"], c["breadcrumb_ld"], c["urls"], c["DATA"]
    Z = ZUBAR
    amb, poh, datum = {}, {}, ""
    src = DATA / "lekari.json"
    if src.exists():
        d = json.loads(src.read_text(encoding="utf-8"))
        odb = d.get("odbory") or []
        datum = _sk_date(d.get("datum", ""))
        for x in d.get("lekari") or []:
            o = odb[x[4]] if isinstance(x[4], int) and 0 <= x[4] < len(odb) else ""
            if "Zubné lekárstvo" in o:
                amb[x[6]] = amb.get(x[6], 0) + 1
        for x in d.get("pohotovosti") or []:
            if "zubn" in (str(x[2]) + str(x[5])).lower():
                poh.setdefault(x[6], []).append(x)
    n_amb, n_poh = sum(amb.values()), sum(len(v) for v in poh.values())
    fmt = lambda v: f"{v:,}".replace(",", " ")

    # --- zubári a pohotovosti podľa krajov ---
    kraje_html = ""
    if n_amb:
        mx = max(amb.values()) or 1
        rows = "".join(
            f'<tr><th scope="row">{esc(kn)}<span class="kp-bar" style="--p:{round(100 * amb.get(k, 0) / mx)}%"><i></i></span></th>'
            f'<td class="mono">{fmt(amb.get(k, 0))}</td><td class="mono">{len(poh.get(k, []))}</td></tr>' for k, kn in KRAJ)
        kraje_html = f"""<section class="card" id="kraje">
    <h2>Zubári a zubné pohotovosti v krajoch</h2>
    <table class="kp-t"><thead><tr><th scope="col">Kraj</th><th scope="col">Zubné ambulancie</th><th scope="col">Pohotovosti</th></tr></thead>
      <tbody>{rows}</tbody></table>
    <p><a class="chip" href="{MAPA}">Zubári na mape</a> <a class="chip" href="/kto-je-moj-lekar/">Môj obvodný zubár</a></p>
    <p class="hint">Počet ambulancií zubného lekárstva (vrátane tých, ktoré majú aj ďalšiu odbornosť) v registroch zdravotníckych zariadení samosprávnych krajov (e-VÚC), stav k {datum}. Nie všetky majú zmluvu so všetkými poisťovňami, to si overte pri objednaní.</p>
  </section>"""

    poh_html = ""
    if n_poh:
        grp = []
        for k, kn in KRAJ:
            lst = sorted(poh.get(k, []), key=lambda x: str(x[3]))
            if not lst:
                continue
            lis = "".join(f'<li><strong>{esc(str(x[3]) or str(x[2]))}</strong>'
                          f'{f" <small>{esc(x[4])}</small>" if x[4] else ""}</li>' for x in lst)
            grp.append(f'<details class="card kp-g"><summary><span>{esc(kn)}</span><small>{len(lst)}</small></summary><ul class="plain kp-list">{lis}</ul></details>')
        poh_html = f"""<h2 class="kp-h" id="pohotovost">Zubná pohotovosť</h2>
  <p class="kp-p">Pri akútnej bolesti mimo ordinačných hodín vášho zubára. Pohotovosť ošetrí akútny problém (bolesť, opuch, úraz), nie plánované ošetrenie. Za návštevu sa platí poplatok podľa § 38a zákona č. 577/2004 Z. z. Čas uvádzame podľa registra kraja; pred cestou si ho overte telefonicky.</p>
  {"".join(grp)}
  <p class="hint"><a href="/lekarne/?typ=pohotovost">Všetky pohotovosti na mape</a> · zdroj: registre e-VÚC, stav k {datum}.</p>"""

    art = (f'<!--art--><div class="kp-hero">'
           + (f'<div class="kp-big"><b>{fmt(n_amb)}</b><span>zubných ambulancií</span></div>' if n_amb else "")
           + f'<div class="kp-big s"><b>{Z["preventivka_pct"]} %</b><span>ľudí bolo na preventívke ({Z["preventivka_rok"]})</span></div>'
           + (f'<div class="kp-big s"><b>{n_poh}</b><span>zubných pohotovostí</span></div>' if n_poh else "")
           + '</div><!--/art-->')
    zdroje = "".join(f'<li><a href="{esc(u)}" rel="nofollow">{esc(t)}</a></li>' for u, t in Z["zdroje"])
    crumb_items = [("Domov", "/"), ("Zubár", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Zubná starostlivosť</p>
    <h1 class="page-h1">Zubár: čo platí poisťovňa a čo doplácate</h1>
    <p class="page-sub">Ktoré ošetrenia u zubára sú bez doplatku, za čo si priplatíte a prečo sa oplatí ísť každý rok na preventívnu prehliadku.</p>
    {art}
  </section>
  <section class="card kp-key">
    <h2>To najdôležitejšie</h2>
    <p><strong>Choďte raz ročne na preventívnu prehliadku.</strong> Je bez doplatku a je podmienkou, aby ste mali bez doplatku aj základné ošetrenie zubného kazu (plombu) v nasledujúcom roku. Kto prehliadku vynechá, platí plombu podľa cenníka ambulancie.</p>
  </section>
  <section class="card">
    <h2>Bez doplatku</h2>
    <ul class="kp-how">
      <li><strong>Preventívna prehliadka:</strong> deti a mladiství do 18 rokov <strong>2-krát ročne</strong>, dospelí <strong>raz ročne</strong>, tehotné ženy 2-krát počas tehotenstva (na začiatku 1. a 3. trimestra). Medzi dvoma prehliadkami musia byť aspoň 4 mesiace.</li>
      <li><strong>Röntgen zubov pri prehliadke</strong> (malá snímka aj panoramatická) má byť podľa verejnej ochrankyne práv plne hradený poisťovňou. Ak za neho zubár pýta peniaze, požiadajte o výmenný lístok na iné pracovisko alebo si vypýtajte doklad a podajte podnet na samosprávny kraj.</li>
      <li><strong>Základné ošetrenie zubného kazu</strong> (plomba z hradeného materiálu), ak ste boli na preventívnej prehliadke v predchádzajúcom kalendárnom roku. Prehliadka u iného zubára sa započíta, stačí, aby o nej mal váš zubár záznam.</li>
      <li><strong>Umŕtvenie (lokálna anestézia)</strong> pri trhaní zuba, chirurgickom zákroku a odstránení živej zubnej drene, u detí do 10 rokov aj pri ďalších výkonoch.</li>
      <li><strong>Akútne ošetrenie a trhanie zuba</strong> hradí poisťovňa bez ohľadu na preventívnu prehliadku.</li>
    </ul>
  </section>
  <section class="card">
    <h2>S doplatkom</h2>
    <ul class="kp-how">
      <li><strong>Lepší materiál plomby.</strong> Od 1. 7. 2026 sa amalgám (čierna plomba) podľa nariadenia EÚ používa len výnimočne. Hradená výplň je zo skloionomérneho cementu. Bielu kompozitnú (fotokompozitnú) plombu poisťovňa uhradí len do výšky základnej výplne a rozdiel platíte vy.</li>
      <li><strong>Ošetrenie koreňových kanálikov:</strong> poisťovňa ho na jednom zube uhrádza raz za 5 rokov, niektoré časti ošetrenia sú len s čiastočnou úhradou.</li>
      <li><strong>Zubné náhrady:</strong> snímateľnú náhradu (protézu) poisťovňa čiastočne uhradí raz za 3 roky, fixnú (korunka, mostík) raz za 5 rokov. Zvyšok ceny platíte vy, rozdiel býva vysoký.</li>
      <li><strong>Dentálna hygiena</strong> sa z poistenia nehradí. Poisťovne na ňu prispievajú, ak ste boli na preventívnej prehliadke, pozrite <a href="/vyhody-poistovni/">výhody poisťovní</a>.</li>
      <li><strong>Plomba bez preventívnej prehliadky v minulom roku:</strong> platíte celú cenu podľa cenníka ambulancie.</li>
    </ul>
  </section>
  <section class="card">
    <h2>Pred ošetrením a po ňom</h2>
    <ul class="kp-how">
      <li><strong>Pýtajte sa na cenu vopred.</strong> Ošetrenie alebo materiál nad rámec poistenia môže zubár účtovať len s vaším predchádzajúcim súhlasom. Poisťovňa potom zaplatí hradenú časť a rozdiel doplácate vy.</li>
      <li><strong>Po ošetrení podpisujete</strong> potvrdenie o tom, čo vám urobili, koľko to stálo a koľko ste doplatili. Prečítajte si ho, kým ho podpíšete.</li>
      <li><strong>Výkony, ktoré vykázal zubár poisťovni,</strong> si môžete skontrolovať v elektronickej pobočke svojej poisťovne.</li>
      <li><strong>Neoprávnený poplatok</strong> (napríklad za hradený výkon) rieši lekár samosprávneho kraja. Ponechajte si doklad o zaplatení.</li>
    </ul>
  </section>
  {kraje_html}
  {poh_html}
  <section class="card">
    <h2>Kde zistiť viac</h2>
    <ul class="plain kp-links">
      <li><a href="{MAPA}">Zubári na mape</a> <small>ordinačné hodiny a neprítomnosť</small></li>
      <li><a href="/kto-je-moj-lekar/">Kto je môj obvodný zubár</a> <small>ten vás nesmie odmietnuť pre plný stav</small></li>
      <li><a href="/vyhody-poistovni/">Výhody poisťovní</a> <small>príspevky na dentálnu hygienu a doplatky</small></li>
      <li><a href="/ochranny-limit/">Ochranný limit</a> <small>doplatky za lieky (na zubára sa nevzťahuje)</small></li>
    </ul>
    <p class="hint">Rozsah úhrady jednotlivých výkonov sa môže líšiť podľa zmluvy zubára s poisťovňou. Ak si nie ste istí, opýtajte sa svojej poisťovne. Údaje overené {Z["overene"]}.</p>
    <p class="hint">Zdroje:</p>
    <ul class="hint">{zdroje}</ul>
  </section>
  <style>
  .kp-how{{padding-left:1.1em;display:grid;gap:8px}}
  .kp-key{{border-left:4px solid var(--accent)}}
  .kp-h{{margin:28px 4px 10px;font-size:22px}}
  .kp-p{{margin:0 4px 12px}}
  details.kp-g.card{{display:block;padding:0;margin:0 0 10px}}
  .kp-g summary{{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:16px 18px;cursor:pointer;font-weight:600;list-style:none}}
  .kp-g summary::-webkit-details-marker{{display:none}}
  .kp-g summary::after{{content:"+";font-size:24px;line-height:1;color:var(--accent)}}
  .kp-g[open] summary::after{{content:"–"}}
  .kp-g summary small{{margin-left:auto;color:var(--muted);font-weight:400}}
  .kp-g ul.kp-list{{padding:0 18px 12px;margin:0}}
  .kp-list li{{padding:8px 0;border-top:1px solid var(--line)}}
  .kp-list small{{display:block;color:var(--muted)}}
  .kp-t{{width:100%;border-collapse:collapse;margin:14px 0}}
  .kp-t th,.kp-t td{{text-align:left;padding:10px 6px;border-top:1px solid var(--line)}}
  .kp-t td{{text-align:right;white-space:nowrap}}
  .kp-t thead th{{font-size:16px;color:var(--muted);font-weight:500}}
  .kp-t thead th:not(:first-child){{text-align:right}}
  .kp-t th[scope=row]{{font-weight:500}}
  .kp-bar{{display:block;height:6px;border-radius:99px;background:color-mix(in srgb,var(--ink) 8%,transparent);margin-top:6px;overflow:hidden}}
  .kp-bar i{{display:block;height:100%;width:var(--p);border-radius:inherit;background:linear-gradient(90deg,#38bdf8,#818cf8)}}
  .kp-links li{{padding:6px 0}} .kp-links small{{color:var(--muted);margin-left:6px}}
  </style>"""
    faq = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": "Koľkokrát ročne je preventívna prehliadka u zubára zadarmo?",
         "acceptedAnswer": {"@type": "Answer", "text": "Deti a mladiství do 18 rokov dvakrát ročne, dospelí raz ročne, tehotné ženy dvakrát počas tehotenstva. Prehliadku hradí zdravotná poisťovňa."}},
        {"@type": "Question", "name": "Kedy je plomba u zubára bez doplatku?",
         "acceptedAnswer": {"@type": "Answer", "text": "Základné ošetrenie zubného kazu z hradeného materiálu je bez doplatku, ak ste boli na preventívnej prehliadke v predchádzajúcom kalendárnom roku (§ 3 ods. 5 zákona č. 577/2004 Z. z.). Za lepší materiál, napríklad bielu kompozitnú plombu, doplácate rozdiel."}},
        {"@type": "Question", "name": "Ako často poisťovňa prispieva na zubnú náhradu?",
         "acceptedAnswer": {"@type": "Answer", "text": "Na snímateľnú náhradu raz za 3 roky a na fixnú raz za 5 rokov, vždy len čiastočne. Zvyšok ceny platí pacient."}},
    ]}
    ld = [breadcrumb_ld(crumb_items), faq]
    write("/zubar/", page("Zubár: čo platí poisťovňa a čo doplácate",
                          "Preventívna prehliadka u zubára je bez doplatku, dospelí raz ročne, deti dvakrát. Kedy je plomba zadarmo, za čo doplácate a kde je zubná pohotovosť.",
                          "/zubar/", body, ld))
    urls.append(("/zubar/", "0.6"))
    return 1
