"""Kvíz Nočná lekáreň (/kviz/, od 30. 12. 2026): osem otázok na hru, za správnu odpoveď sa v 3D lekárni rozsvieti regál.

Pravidlá obsahu: žiadne názvy liekov (zákon č. 147/2001 Z. z., § 8), len pravidlá, nároky a čísla s úradným zdrojom.
Čísla zo zoznamu ministerstva sa počítajú pri každom builde; pevné fakty sú rovnaké ako na stránkach, na ktoré otázka odkazuje.
Nová otázka: abc(...) alebo odhad(...) v otazky(); `tema` bráni tomu, aby hra mala veľa otázok z jednej oblasti.
"""
import json

N_HRA = 8
Z577, Z576, Z363 = "zákon č. 577/2004 Z. z.", "zákon č. 576/2004 Z. z.", "zákon č. 363/2011 Z. z."
SKUPINY = {"C": "Na srdce a tlak", "N": "Na nervový systém", "L": "Na nádory a imunitu", "A": "Na trávenie a cukrovku", "B": "Na krv", "J": "Na infekcie", "D": "Na kožu", "R": "Na dýchanie"}


def abc(tema, q, moznosti, a, vysvetlenie, zdroj, odkaz):
    assert 0 <= a < len(moznosti)
    return {"t": tema, "q": q, "o": moznosti, "a": a, "v": vysvetlenie, "z": zdroj, "h": odkaz}


def odhad(tema, q, od, do, spravne, tol, jedn, vysvetlenie, zdroj, odkaz):
    assert od <= spravne <= do
    return {"t": tema, "q": q, "s": [od, do, spravne, tol, jedn], "v": vysvetlenie, "z": zdroj, "h": odkaz}


def otazky(c, products, groups, bal_rows, vyp, zmeny, den):
    DATA, plat = c["DATA"], c["platnost"]
    cislo = lambda n: f"{n:,}".replace(",", "\u00a0")
    zoznam = f"zoznam MZ SR od {plat}"
    n = len(products)
    dop = [p["dop"] for _, p in products if p["dop"] is not None]
    nula = sum(1 for d in dop if d == 0)
    priem = sum(dop) / len(dop)
    sk = [[x["dop"] for x in g["i"] if x["dop"] is not None] for g in groups]
    sk = [v for v in sk if len(v) > 1]
    euro = sum(1 for v in sk if max(v) - min(v) >= 1)
    desat = round(10 * euro / len(sk))
    O = []
    # --- počíta sa zo zoznamu ministerstva ---
    O.append(odhad("cisla", "Koľko percent hradených liekov nemá žiadny doplatok?", 0, 100, round(100 * nula / n), 8, "%",
                   f"Bez doplatku je {cislo(nula)} z {cislo(n)} balení.", zoznam, "/bez-doplatku/"))
    slova = {1: "V jednom", 2: "V dvoch", 3: "V troch", 4: "V štyroch", 5: "V piatich", 6: "V šiestich", 7: "V siedmich", 8: "V ôsmich", 9: "V deviatich"}
    if desat in slova:
        volby = sorted({desat, *([desat - 4, desat - 2, desat + 3] if desat >= 5 and desat <= 6 else [desat + 2, desat + 4, desat + 5] if desat < 5 else [desat - 2, desat - 4, desat - 6])} & set(slova))
        O.append(abc("cisla", "Rovnaká látka, sila aj balenie, iný výrobca. V koľkých prípadoch z desiatich sa doplatok líši aspoň o euro?", [slova[x] for x in volby], volby.index(desat),
                     f"Líši sa v {euro} z {len(sk)} skupín, v ktorých je z čoho vyberať.", f"{zoznam}, vlastný výpočet", "/statistiky/"))
    v, m = sum(1 for r in bal_rows if r["rok"] > 0), sum(1 for r in bal_rows if r["rok"] < 0)
    if v > 1.3 * m:
        O.append(abc("cisla", "Tá istá látka a sila v malom a vo veľkom balení. Ktoré vyjde za rok častejšie lacnejšie?", ["Malé", "Veľké", "Pol na pol"], 1,
                     f"Veľké balenie je lacnejšie pri {v} látkach a silách, malé pri {m}. O veľkosti balenia rozhoduje lekár.", f"{zoznam}, vlastný výpočet", "/vyhodnejsie-balenie/"))
    if zmeny and abs(len(zmeny["up"]) - len(zmeny["down"])) > 3:
        u, d, g = len(zmeny["up"]), len(zmeny["down"]), len(zmeny["gone"])
        O.append(abc("cisla", f"Čo je v zozname liekov od {den(zmeny['platnost'])} častejšie?", ["Vyšší doplatok ako predtým", "Nižší doplatok ako predtým"], 0 if u > d else 1,
                     f"Zvýšení je {u}, znížení {d}. Zo zoznamu vypadáva alebo vypadlo {g} liekov.", f"zoznam MZ SR od {den(zmeny['platnost'])}", "/zmeny/"))
    n_vyp = sum(1 for _, p in products if vyp.get(p["kod"], {}).get("stav") in ("R", "Z"))  # rovnako ako stránka /vypadky/
    if n_vyp > 50:
        O.append(odhad("cisla", "Pri koľkých hradených liekoch sú teraz prerušené alebo ukončené dodávky?", 0, 1500, n_vyp, 150, "liekov",
                       "Výrobcovia výpadky hlásia Štátnemu ústavu pre kontrolu liečiv. Často je dostupný iný liek s rovnakou látkou.", "hlásenia ŠÚKL", "/vypadky/"))
    O.append(odhad("cisla", "Aký je priemerný doplatok za jedno balenie v zozname?", 0, 60, round(priem), 5, "€",
                   "Je to jednoduchý priemer všetkých balení. Dvíhajú ho najmä veľmi drahé lieky, bežné stoja menej.", f"{zoznam}, vlastný výpočet", "/statistiky/"))
    O.append(abc("cisla", "Koľko balení liekov má zoznam, ktoré hradí poisťovňa?", [f"Asi {cislo(int(round(n / 10, -2)) or 100)}", f"Asi {cislo(round(n, -2))}", f"Asi {cislo(round(n * 10, -3))}"], 1,
                 f"Presne {cislo(n)}. Patria k nim aj lieky, ktoré sa podávajú len v nemocnici.", zoznam, "/lieky/"))
    poc = {}
    for g, _ in products:
        poc[g["a"][:1]] = poc.get(g["a"][:1], 0) + 1
    por = [k for k in sorted(poc, key=lambda k: -poc[k]) if k in SKUPINY]
    ost = [k for k in ("J", "D", "R") if k != por[0]][:2]
    O.append(abc("cisla", "Na čo je v zozname najviac liekov?", [SKUPINY[ost[0]], SKUPINY[por[0]], SKUPINY[ost[1]]], 1,
                 f"Je ich {cislo(poc[por[0]])}. Porovnanie: {SKUPINY[ost[0]].lower()} {cislo(poc[ost[0]])}, {SKUPINY[ost[1]].lower()} {cislo(poc[ost[1]])}.", zoznam, "/skupiny/"))
    # --- lieky a doplatky ---
    O += [
        abc("lieky", "Ako často vychádza nový zoznam hradených liekov?", ["Každý mesiac", "Každý štvrťrok", "Raz za rok"], 0, "Preto sa doplatok toho istého lieku môže od prvého dňa mesiaca zmeniť.", "Ministerstvo zdravotníctva SR", "/clanky/preco-sa-meni-doplatok/"),
        abc("lieky", "Môže od vás lekáreň pýtať menej, než je doplatok v zozname?", ["Nie, suma je pevná", "Áno, môže dať zľavu"], 1, "Doplatok v zozname je najvyššia suma. Zaplatíte rovnako alebo menej.", "Ministerstvo zdravotníctva SR", "/ako-pocitame/"),
        abc("lieky", "Čo má generikum rovnaké ako pôvodný liek?", ["Farbu a tvar tablety", "Účinnú látku a jej množstvo", "Názov a obal"], 1, "Rovnaká je aj lieková forma. Líšiť sa môže názov, vzhľad a pomocné látky.", "Štátny ústav pre kontrolu liečiv", "/clanky/co-su-generika/"),
        abc("lieky", "Kedy vám lekárnik nemôže vydať iný liek s rovnakou látkou?", ["Keď lekár zámenu na recepte zakázal", "Keď je iný liek lacnejší", "Nemôže nikdy"], 0, "Inak sa stačí opýtať. Pri pochybnostiach sa poraďte s lekárom.", Z363, "/clanky/ako-usetrit-na-liekoch/"),
        abc("lieky", "Kto určuje veľkosť balenia na recepte?", ["Lekárnik", "Lekár", "Poisťovňa"], 1, "Pri dlhodobej liečbe sa preto oplatí opýtať sa na väčšie balenie práve lekára.", "doplatkyliekov.sk, výhodnejšie balenie", "/vyhodnejsie-balenie/"),
    ]
    # --- ochranný limit ---
    O += [
        abc("limit", "Kúpite si drahší z rovnakých liekov. Čo sa vám započíta do ochranného limitu?", ["Celý doplatok", "Doplatok najlacnejšieho náhradného lieku", "Nič"], 1, "Rozdiel oproti najlacnejšiemu náhradnému lieku vám poisťovňa nevráti.", Z363, "/ochranny-limit/"),
        abc("limit", "Aký ochranný limit má dieťa do šiestich rokov?", ["0 €", "12 € za štvrťrok", "30 € za štvrťrok"], 0, "Nezáleží na príjme rodičov. Doplatok za najlacnejší náhradný liek sa neplatí už v lekárni.", Z363, "/ochranny-limit/"),
        abc("limit", "Dôchodca má nárok na vrátenie doplatkov nad limit. Čo musí urobiť?", ["Poslať poisťovni bločky", "Podať žiadosť", "Nič, poisťovňa to spočíta sama"], 2, "Údaje má z lekární. Peniaze zvyčajne pošle na účet.", Z363, "/ochranny-limit/"),
        abc("limit", "Do koľkých dní po skončení štvrťroka vráti poisťovňa sumu nad limit?", ["Do 30", "Do 90", "Do 180"], 1, "Sumu nižšiu ako 3 € prenesie do ďalšieho štvrťroka.", Z363, "/ochranny-limit/"),
        abc("limit", "Počítajú sa do ochranného limitu lieky kúpené bez receptu?", ["Áno", "Nie"], 1, "Počítajú sa len lieky, pomôcky a dietetické potraviny na predpis, ktoré poisťovňa čiastočne hradí.", Z363, "/ochranny-limit/"),
    ]
    # --- zubár ---
    O += [
        abc("zubar", "Ako často má dospelý nárok na hradenú prehliadku u zubára?", ["Raz za dva roky", "Raz za rok", "Dvakrát za rok"], 1, "V tehotenstve má žena nárok na dve prehliadky.", Z577, "/zubar/"),
        abc("zubar", "Ako často má na hradenú prehliadku u zubára nárok dieťa?", ["Raz za rok", "Dvakrát za rok", "Štyrikrát za rok"], 1, "Platí to do 18 rokov. Medzi dvoma prehliadkami majú byť aspoň štyri mesiace.", Z577, "/zubar/"),
        abc("zubar", "Čo sa stane, keď vynecháte ročnú prehliadku u zubára?", ["Nič", "Na ďalší rok platíte aj základnú plombu", "Poisťovňa vám zvýši odvody"], 1, "Prehliadka je podmienkou, aby poisťovňa zaplatila základné ošetrenie zubného kazu.", Z577, "/zubar/"),
        abc("zubar", "Ako často poisťovňa prispeje na snímateľnú zubnú náhradu?", ["Raz za rok", "Raz za 3 roky", "Raz za 10 rokov"], 1, "Na korunku alebo mostík prispeje raz za 5 rokov. Zvyšok ceny platíte vy.", Z577, "/zubar/"),
        abc("zubar", "Ktorý materiál sa od 1. júla 2026 smie v plombách používať len výnimočne?", ["Amalgám", "Kompozit", "Skloionomérny cement"], 0, "Ide o čiernu plombu. Obmedzenie platí v celej Európskej únii.", "nariadenie (EÚ) 2024/1849", "/zubar/"),
    ]
    # --- prehliadky a očkovanie ---
    O += [
        abc("prevencia", "Od koľkých rokov má žena nárok na hradenú mamografiu?", ["Od 40", "Od 45", "Od 50"], 1, "Od 45 do 74 rokov raz za dva roky.", "VšZP, skríningová mamografia", "/prehliadky/"),
        abc("prevencia", "Ako často má dospelý nárok na preventívnu prehliadku u všeobecného lekára?", ["Každý rok", "Raz za 2 roky", "Raz za 5 rokov"], 1, "Evidovaní darcovia krvi, orgánov a tkanív môžu ísť každý rok.", Z577, "/prehliadky/"),
        odhad("prevencia", "Na koľko prehliadok u pediatra má nárok dieťa do jedného roka?", 0, 20, 9, 1, "", "Aspoň tri z nich majú byť v prvých troch mesiacoch.", Z577, "/prehliadky/"),
        abc("prevencia", "Od koľkých rokov je hradený test na skryté krvácanie do stolice?", ["Od 40", "Od 50", "Od 65"], 1, "Do 75 rokov raz za dva roky. Vyhodnotí ho všeobecný lekár.", "VšZP, skríningové programy", "/prehliadky/"),
        abc("prevencia", "Ako často je po päťdesiatke hradená preventívna kolonoskopia?", ["Raz za 2 roky", "Raz za 5 rokov", "Raz za 10 rokov"], 2, "Pri zvýšenom riziku raz za 5 rokov, a to v každom veku.", Z577, "/prehliadky/"),
        abc("prevencia", "Od akého veku má muž bez rakoviny v rodine nárok na prehliadku u urológa?", ["Nad 30 rokov", "Nad 50 rokov", "Nad 65 rokov"], 1, "Raz za tri roky. Ak mal rakovinu prostaty otec, brat alebo syn, už nad 40 rokov.", Z577, "/prehliadky/"),
        abc("ockovanie", "Ako často sa majú dospelí dať preočkovať proti tetanu?", ["Každých 5 rokov", "Každých 15 rokov", "Stačí raz za život"], 1, "Spolu so záškrtom, od 30 rokov. Vakcínu platí poisťovňa.", "ÚVZ SR, očkovací kalendár 2026", "/ockovanie/"),
        abc("ockovanie", "V ktorom veku je hradené očkovanie proti vírusu HPV?", ["V 6. až 8. roku života", "V 13. až 15. roku života", "Až od 18 rokov"], 1, "Pre dievčatá aj chlapcov, vtedy stačia dve dávky.", "zoznam MZ SR, podmienky úhrady", "/ockovanie/"),
        abc("ockovanie", "Kedy dostane dieťa prvú dávku povinného očkovania?", ["Hneď po narodení", "V 3. mesiaci", "Po prvom roku"], 1, "Od 10. týždňa. Jedna vakcína chráni pred šiestimi chorobami, spolu s ňou sa očkuje proti pneumokokom.", "ÚVZ SR, očkovací kalendár 2026", "/ockovanie/"),
    ]
    # --- lekári, nemocnice, kúpele, výnimky ---
    O += [
        abc("lekari", "Môže vás obvodný lekár odmietnuť, lebo má plno?", ["Áno", "Nie"], 1, "Pre pacientov zo svojho obvodu plný stav nie je dôvod. Iný dôvod na odmietnutie preverí samosprávny kraj.", f"{Z576}, § 12", "/kto-je-moj-lekar/"),
        abc("lekari", "Môžete chodiť k všeobecnému lekárovi mimo svojho obvodu?", ["Áno, ak vás prijme", "Nie, nikdy"], 0, "Lekára si vyberáte slobodne. Obvod určuje len to, kto vás nesmie odmietnuť pre plný stav.", Z576, "/kto-je-moj-lekar/"),
        abc("kupele", "Kto platí ubytovanie a stravu pri kúpeľnej liečbe skupiny B?", ["Poisťovňa", "Pacient", "Zamestnávateľ"], 1, "Poisťovňa pri skupine B platí liečebné procedúry. Pri skupine A platí aj ubytovanie a stravu.", "VšZP, kúpeľná starostlivosť", "/kupele/"),
        abc("vynimka", "Kto žiada poisťovňu o liek na výnimku?", ["Pacient", "Lekár", "Lekáreň"], 1, "Žiadosť podáva ošetrujúci lekár na tlačive poisťovne.", Z363, "/liek-na-vynimku/"),
        odhad("vynimka", "Koľko percent žiadostí o liek na výnimku poisťovne v roku 2025 schválili?", 0, 100, 90, 7, "%", "Zo všetkých 15 511 žiadostí ich schválili asi deväť z desiatich.", "ÚDZS, správa za rok 2025", "/liek-na-vynimku/"),
        abc("vynimka", "Koľko pracovných dní má poisťovňa od roku 2027 na rozhodnutie o lieku na výnimku?", ["15", "45", "90"], 0, "Lehota plynie od doručenia úplnej žiadosti. Rozhodnutie dostane aj pacient.", "zákon č. 258/2026 Z. z.", "/liek-na-vynimku/"),
    ]
    nem = json.loads((DATA / "nemocnice.json").read_text(encoding="utf-8"))
    ck = nem.get("cakanie") or {}
    if ck.get("priemer") and ck.get("deti"):
        O.append(odhad("nemocnice", "Koľko dní sa v priemere čaká na plánovanú operáciu?", 0, 365, ck["priemer"], 25, "dní", f"Deti a mladí do 17 rokov čakajú v priemere {ck['deti']} dní.", f"ÚDZS k {ck['k']}", "/cakacie-lehoty/"))
        if (ck.get("sluzby") or [["", 0]])[0][0].startswith("extrakcia a implantácia šošovky"):
            O.append(abc("nemocnice", "Na ktorú plánovanú operáciu čaká najviac ľudí?", ["Výmena kolena", "Výmena očnej šošovky", "Operácia prietrže"], 1, f"Čaká na ňu {cislo(ck['sluzby'][0][1])} návrhov.", f"ÚDZS k {ck['k']}", "/cakacie-lehoty/"))
    O.append(abc("nemocnice", "Nemocnica nestíha lehotu na vašu operáciu. Na koho sa obrátite?", ["Na poisťovňu", "Na lekáreň", "Na obecný úrad"], 0, "Požiadajte ju o iného zmluvného poskytovateľa, ktorý vás operuje skôr.", "ÚDZS", "/cakacie-lehoty/"))
    vld = (nem.get("vos") or {}).get("vld") or {}
    chyba = round(sum(d.get("chyba") or 0 for d in (vld.get("okresy") or {}).values()))
    if chyba:
        O.append(odhad("lekari", "Koľko ambulancií všeobecných lekárov pre dospelých na Slovensku chýba?", 0, 1000, chyba, 100, "ambulancií", "Úrad pre dohľad porovnáva, koľko ich má okres mať a koľko v ňom naozaj ordinuje.", f"ÚDZS k {vld['k']}", "/dostupnost-lekarov/"))
    for i, q in enumerate(O):  # stály kľúč, aby hráč nedostal hneď tú istú otázku
        q["id"] = "".join(ch for ch in q["q"].lower() if ch.isalnum())[:28]
    assert len({q["id"] for q in O}) == len(O), "dve otázky kvízu majú rovnaký kľúč"
    return O


def build_kviz(c, products, groups, bal_rows, vyp, zmeny, den, og_jobs):
    esc, page, write, crumbs, ld, urls = c["esc"], c["page"], c["write"], c["crumbs"], c["breadcrumb_ld"], c["urls"]
    O = otazky(c, products, groups, bal_rows, vyp, zmeny, den)
    items = [("Domov", "/"), ("Kvíz Nočná lekáreň", None)]

    def odpoved(q):
        return q["o"][q["a"]] if "o" in q else f'{f"{q["s"][2]:,}".replace(",", " ")} {q["s"][4]}'.strip()
    vsetky = "".join(f'<li><b>{esc(q["q"])}</b> {esc(odpoved(q))}. {esc(q["v"])} <small>Zdroj: {esc(q["z"].rstrip("."))}. <a href="{q["h"]}">Viac o téme</a></small></li>' for q in O)
    data = json.dumps(O, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    body = f"""{crumbs(items)}
  <section class="intro kv-h">
    <h1 class="page-h1">Kvíz Nočná lekáreň</h1>
    <p class="page-sub">Osem otázok o doplatkoch, nárokoch a prehliadkach. Za každú správnu odpoveď sa v lekárni rozsvieti jeden regál.</p>
  </section>
  <section class="kv" id="kv" aria-label="Kvíz">
    <div class="kv-c" id="kv-c" aria-hidden="true"><div class="kv-2d">{"<i></i>" * N_HRA}</div></div>
    <div class="kv-k" id="kv-k"><p class="kv-st">Kvíz potrebuje zapnutý JavaScript. Všetky otázky aj s odpoveďami sú nižšie.</p></div>
  </section>
  <script type="application/json" id="kv-data">{data}</script>
  <details class="card kv-vs"><summary>Všetkých {len(O)} otázok s odpoveďami a zdrojmi</summary><ul>{vsetky}</ul></details>
  <p class="hint">Čísla o liekoch sa prepočítajú po každej aktualizácii zoznamu ministerstva. Počítame len to, koľko hier sa spustilo a dohralo, nič o vás ani o vašich odpovediach.</p>"""
    write("/kviz/", page("Kvíz Nočná lekáreň: doplatky, prehliadky, nároky",
                         f"Koľko viete o doplatkoch za lieky, prehliadkach zadarmo a právach pacienta? Osem otázok na hru, spolu {len(O)}, každá so zdrojom.",
                         "/kviz/", body, ld(items), og="/og/kviz.jpg",
                         script='<script src="/scena.js" data-three="/vendor/three-r128.min.js" defer></script><script src="/kviz.js" defer></script>'))
    og_jobs.append((c["SITE"] / "og" / "kviz.jpg", "Kvíz", "Nočná lekáreň", "Osem otázok o doplatkoch, prehliadkach a nárokoch. Rozsvietite celú lekáreň?", "8", "regálov na rozsvietenie"))
    urls.append(("/kviz/", "0.6"))
    return len(O)


CSS = """
.wrap:has(.kv){max-width:1240px}.kv-h{padding:4px 0 0!important}.kv-h .page-sub{margin-top:4px}.wrap:has(.kv) main{gap:14px}
.kv{--g:#3df5b0;position:relative;height:min(720px,84vh);min-height:620px;border-radius:26px;overflow:hidden;border:1px solid #222b36;background:#04060a;color:#f2f5f7;margin:0 0 14px}
.kv-c{position:absolute;inset:0}.kv-c canvas{position:absolute;inset:0;width:100%;height:100%}
.kv::before{content:"";position:absolute;inset:0;z-index:1;pointer-events:none;background:linear-gradient(90deg,#04060af2 0,#04060acc 34%,transparent 58%)}
.kv-2d{position:absolute;right:4%;top:12%;bottom:12%;width:50%;display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.d3>.kv-2d{display:none}
.kv-2d i{border-radius:8px;border:2px solid #1b2733;background:repeating-linear-gradient(0deg,#1b2733 0 4px,transparent 4px 33%),repeating-linear-gradient(90deg,#141d27 0 14px,#0f1720 14px 24px,#182330 24px 32px);transition:filter .6s,background-color .6s}
.kv-2d i.on{border-color:#ffcf70;background:repeating-linear-gradient(0deg,#5b431c 0 4px,transparent 4px 33%),repeating-linear-gradient(90deg,#f4f7fa 0 14px,#7fe3c0 14px 24px,#ff9f8f 24px 32px);box-shadow:0 0 34px #ffc98a88}
.kv-k{position:relative;z-index:2;width:min(500px,46%);height:100%;padding:28px 0 28px 40px;display:flex;flex-direction:column;justify-content:center;gap:14px}
.kv-k h2{font-size:clamp(23px,2.4vw,32px);line-height:1.18;color:inherit;margin:0;outline:0;text-wrap:balance}.kv-k p{margin:0}
.kv-st{color:#a9b4c0;font-size:16px}.kv-od{display:grid;gap:9px}
.kv-od button{min-height:52px;text-align:left;padding:11px 18px;border-radius:14px;border:1px solid #3a4756;background:#0d141ce6;color:inherit;font:500 17px/1.35 var(--font-body);cursor:pointer}
.kv-od button:hover:not(:disabled){border-color:var(--g)}.kv-od button:disabled{cursor:default;color:#a9b4c0}.kv-od .ok{background:var(--g)!important;color:#03140d!important;border-color:var(--g)}.kv-od .zle{background:#3a1218;border-color:#ff7a86;color:#ffd5d9!important}
.kv-vy{font-size:16px;line-height:1.5;color:#d3dbe3}.kv-vy b{display:block;font:600 22px/1.25 var(--font-display);color:var(--g);margin-bottom:4px}.kv-vy.n b{color:#ff9aa3}.kv-vy small{display:block;font-size:14px;color:#a9b4c0;margin-top:6px}.kv a{color:var(--g)!important}
.kv-row{display:flex;flex-wrap:wrap;gap:10px}
.kv-cta{align-self:start;min-height:52px;padding:0 26px;border:1px solid var(--g);border-radius:14px;background:var(--g);color:#03140d;font:600 17px/1.2 var(--font-body);cursor:pointer}.kv-cta.b{background:none;color:#f2f5f7;border-color:#3a4756}
.kv button:focus-visible,.kv input:focus-visible,.kv a:focus-visible{outline:3px solid #a99bff;outline-offset:3px}
.kv-po{font:600 48px/1 var(--font-display);color:var(--g)}.kv input[type=range]{width:100%;height:44px;accent-color:var(--g);margin:0}
.kv-vs summary{cursor:pointer;font-weight:600;font-size:19px}.kv-vs ul{padding-left:20px;margin:16px 0 0}.kv-vs li{margin:0 0 14px;line-height:1.5}.kv-vs small{display:block;color:var(--muted);font-size:15px}
@media(max-width:900px){.kv{height:auto;min-height:640px}.kv-c{bottom:auto;height:300px}.kv::before{background:linear-gradient(180deg,transparent 210px,#04060a 296px)}.kv-2d{left:16px;right:16px;width:auto;top:20px;bottom:60px;gap:6px}
.kv-k{width:auto;height:auto;min-height:640px;padding:272px 18px 24px;justify-content:flex-start;gap:12px}.kv-k h2{font-size:23px}.kv-od{gap:8px}.kv-od button{min-height:48px;padding:8px 15px}}
"""
