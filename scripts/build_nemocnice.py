#!/usr/bin/env python3
"""Nemocnice, čakanie na operácie a dostupnosť lekárov v okresoch → data/nemocnice.json.

Zdroje (všetky verejné, sťahujú sa mesačne v mesacne.yml):
  * MZ SR – rozhodnutia o zaradení nemocníc do siete (zoznam nemocníc podľa kategórie, PDF rozhodnutia s programami),
    health.gov.sk/odbornik/klasifikacie-katalogy-a-registre/siet-nemocnic/siet-nemocnic-rozhodnutia-mzsr-o-zoradeni-do-1-siete-nemocnic/
  * ÚDZS – analýza zoznamu poistencov čakajúcich na plánovanú starostlivosť (PDF, zhruba mesačne až polročne):
    celkové počty, priemerná dĺžka čakania, najčastejšie zákroky, nemocnice s najviac prekročenými lehotami.
  * ÚDZS – vyhodnotenie stavu verejnej optimálnej siete ambulancií (xlsx raz ročne): všeobecní lekári pre dospelých (VLD),
    pre deti (VLDD), gynekológovia (GYN) a špecialisti (SAS) podľa okresov – potrebný a skutočný počet ambulancií.
Hodnotenie nemocníc INEKO sa nepreberá (automatické sťahovanie blokuje); na stránkach je len odkaz.

  python3 scripts/build_nemocnice.py               (sťahuje)
  python3 scripts/build_nemocnice.py --raw DIR      (lokálne súbory zo sondy)
"""
import datetime as dt
import html
import io
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
OUT = DATA / "nemocnice.json"
UA = {"User-Agent": "doplatkyliekov.sk data updater"}
MZ_URL = ("https://www.health.gov.sk/odbornik/klasifikacie-katalogy-a-registre/siet-nemocnic/"
          "siet-nemocnic-rozhodnutia-mzsr-o-zoradeni-do-1-siete-nemocnic/")
UDZS = "https://www.udzs-sk.sk"
VOS_PAGE = UDZS + "/urad/udaje-o-vyhodnoteni-sieti-poskytovatelov-ambulantnej-starostlivosti-podla-zakona-c-578-2004-z-z/"
SEARCH = [UDZS + "/urad/oznamy-uradu/informacie-o-udajoch-zo-suhrnneho-zoznamu-poistencov-cakajucich-na-poskytnutie-planovanej-zdravotnej-starostlivosti-za-vsetky-3-zdravotne-poistovne/",
          UDZS + "/?s=%C4%8Dakaj%C3%BAcich", UDZS + "/urad/oznamy-uradu/"]
KAT = {"Nemocnice I. úrovne": "I", "Nemocnice II. – V. úrovne": "II-V", "Partnerské nemocnice": "P",
       "Ostatné špecializované nemocnice": "S"}


def fetch(url, binary=False, tries=3):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                b = r.read()
                return b if binary else b.decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            print(f"  pokus {k + 1}: {url}: {e}")
            time.sleep(5)
    return None


def num(v):
    if v in (None, "", "-", "n/a", "/"):
        return None
    try:
        return round(float(str(v).replace(",", ".").replace("\xa0", "").replace(" ", "")), 3)
    except ValueError:
        return None


# ---------------- MZ SR: sieť nemocníc ----------------
def parse_mz(h):
    out, cur = [], None
    for m in re.finditer(r"<strong>([^<]+)</strong>|<a href=\"(https://cloud\.health\.gov\.sk/s/[A-Za-z0-9]+/download)[^\"]*\"[^>]*>([^<]+)</a>", h):
        if m.group(1):
            t = html.unescape(m.group(1)).strip().rstrip(":").strip()
            cur = KAT.get(t, cur if t.startswith("Dokumenty") is False and cur else None) if t in KAT else (None if not cur else cur)
            if t in KAT:
                cur = KAT[t]
            continue
        if cur:
            name = re.sub(r"\s+", " ", html.unescape(m.group(3))).strip()
            if name and not any(x["n"] == name for x in out):
                out.append({"n": name, "kat": cur, "pdf": m.group(2)})
    return out


# ---------------- ÚDZS: analýza čakania ----------------
def pdf_text(blob):
    try:
        import pypdf  # noqa: PLC0415
    except ImportError:
        import subprocess  # noqa: PLC0415
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pypdf"], check=False)
        import pypdf  # noqa: PLC0415
    r = pypdf.PdfReader(io.BytesIO(blob))
    return "\n".join((p.extract_text() or "") for p in r.pages)


def n_(s):
    return int(re.sub(r"\D", "", s))


def parse_cakanie(text):
    t = re.sub(r"[ \t\xa0]+", " ", text)
    flat = re.sub(r"\s+", " ", t)
    res = {}
    m = re.search(r"k\s*(\d{1,2})\.\s*(\d{1,2})\.\s*(20\d\d)", flat)
    if m:
        res["k"] = f"{int(m.group(1))}. {int(m.group(2))}. {m.group(3)}"
    m = re.search(r"(?:bol|bolo)\s+celkom\s+([\d ]{4,9})\d?", flat)
    m = re.search(r"do troch dní bol celkom ([\d ]+?)\.", flat) or m
    if m:
        res["navrhy"] = n_(m.group(1))
    m = re.search(r"týka ([\d ]+?) unikátnych", flat)
    if m:
        res["pacienti"] = n_(m.group(1))
    m = re.search(r"celkom ([\d ]+?) návrhov \((\d+) ?%\), pri ktorých bola prekročená", flat)
    if m:
        res["nad_lehotu"], res["nad_lehotu_pct"] = n_(m.group(1)), int(m.group(2))
    m = re.search(r"priemerná dĺžka čakania k ?u dňu [\d. ]+? bola (\d+) dní", flat)
    if m:
        res["priemer"] = int(m.group(1))
    m = re.search(r"Do 17 rokov [\d ]+? \d+ [\d ]+? (\d{2,3})(?:\D|$)", flat)
    m = re.search(r"Do 17 rokov ((?:\d{1,3}(?: \d{3})?) ){3}(?:\d{1,3}(?: \d{3})?) (\d{2,3})\b", flat) or None
    if m:
        res["deti"] = int(m.group(2))
    m = re.search(r"Najviac využívané medicínske služby boli (.+?)\. ", flat)
    if m:
        res["sluzby"] = [[re.sub(r"^a ", "", x.group(1).strip()), n_(x.group(2))] for x in re.finditer(r"([^,()]+?) \(([\d ]+) návrhov\)", m.group(1))]
    # nemocnice s najvyšším podielom prekročenia lehoty (personál, vybavenie)
    lcd = []
    for kind, pat in (("personál", r"personálnych kapacít.{0,200}?vykazuje (.+?)\. (?:V oblasti|Analýza)"),
                      ("vybavenie", r"materiálno ?-technického vybavenia.{0,40}?dominuje (.+?)\)\.")):
        m = re.search(pat, flat)
        if not m:
            continue
        seg = m.group(1) + ")"
        for x in re.finditer(r"((?:Univerzitná|Fakultná|Ústredná|Nemocnica|Detská|Národný|Všeobecná|Východoslovenský)[^()]{3,110}?)"
                             r"(?:,? kde tento dôvod predstavuje približne|\s*\()\s*(\d+(?:, ?\d+)?) ?%", seg):
            lcd.append([kind, re.sub(r"\s+", " ", x.group(1)).strip(" ,"), float(x.group(2).replace(" ", "").replace(",", "."))])
    res["lcd"] = lcd
    return res


def latest_cakanie():
    links = set()
    for u in SEARCH:
        h = fetch(u) or ""
        for href in re.findall(r'href="([^"]+)"', h):
            full = urllib.parse.urljoin(u, html.unescape(href))
            if re.search(r"(?i)analyza[_-]poistenci[_-]cakajuci.*\.pdf", full):
                links.add(full)
            elif re.search(r"(?i)/blog/20\d\d/\d\d/\d\d/.*(cakaj|cakac|operac|zoznam-poistencov)", full):
                for href2 in re.findall(r'href="([^"]+\.pdf)"', fetch(full) or ""):
                    full2 = urllib.parse.urljoin(full, html.unescape(href2))
                    if re.search(r"(?i)analyza[_-]poistenci[_-]cakajuci", full2):
                        links.add(full2)
    if not links:
        return None, None
    best = max(links, key=lambda x: (re.search(r"/(20\d\d)/(\d\d)/", x).groups() if re.search(r"/(20\d\d)/(\d\d)/", x) else ("0", "0"), x))
    return best, fetch(best, binary=True)


# ---------------- ÚDZS: optimálna sieť ambulancií ----------------
def vos_rows(blob):
    import openpyxl  # noqa: PLC0415
    ws = openpyxl.load_workbook(io.BytesIO(blob), read_only=True, data_only=True).worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    title = next((str(c) for r in rows[:8] for c in r if c and "Výsledky" in str(c)), "")
    k = re.search(r"k (\d{1,2}\. ?\d{1,2}\. ?20\d\d)", title)
    kraje = {"BA", "TT", "TN", "NR", "ZA", "BB", "PO", "KE"}
    data = [[c for c in r[1:]] for r in rows if r and len(r) > 3 and isinstance(r[1], str) and r[1].strip() in kraje and r[2] not in (None, "")]
    return (k.group(1) if k else ""), data


def parse_vos(kind, blob):
    k, data = vos_rows(blob)
    out = {}
    for r in data:
        kraj, okres = r[0].strip(), str(r[1]).strip()
        if kind in ("VLD", "VLDD"):
            # Kraj, Okres, optimálna kapacita, ambulancie, chýbajúce, miera, (obce, poistenci), podiel 63+, migrácia
            out[okres] = {"kraj": kraj, "opt": num(r[2]), "amb": num(r[3]), "chyba": num(r[4]), "miera": num(r[5]), "nad63": num(r[8])}
        elif kind == "GYN":
            # opt, amb×3 (VšZP, Dôvera, Union), chýbajúce×3, miera×3, obce×3, poistenci×3, 63+, migrácia
            rates = [num(x) for x in r[9:12]]
            ok = [x for x in rates if x is not None]
            amb = [num(x) for x in r[3:6] if num(x) is not None]
            out[okres] = {"kraj": kraj, "opt": num(r[2]), "amb": min(amb) if amb else None, "chyba": max([num(x) or 0 for x in r[6:9]]),
                          "miera": min(ok) if ok else None, "nad63": num(r[18]) if len(r) > 18 else None}
        elif kind == "SAS":
            # Kraj, Okres ('-' = celý kraj), druh ambulancie, opt vypočítaná, opt upravená, amb×3, chýbajúce (amb/'/'/OH)×3, miera×3, 63+
            # 3 opt. vypočítaná, 4 upravená krajom, 5–7 ambulancie (VšZP, Dôvera, Union), 8–16 chýbajúce (amb / OH) ×3, 17–19 miera ×3, 20 podiel 63+
            rates = [num(x) for x in r[17:20]]
            ok = [x for x in rates if x is not None]
            key = okres if okres not in ("-", "") else f"kraj:{kraj}"
            out.setdefault(key, []).append({"kraj": kraj, "druh": str(r[2]).strip(), "opt": num(r[4]) or num(r[3]), "amb": min([num(x) for x in r[5:8] if num(x) is not None] or [None]),
                                            "chyba": max([num(r[i]) or 0 for i in (8, 11, 14)]), "miera": min(ok) if ok else None,
                                            "nad63": num(r[20]) if len(r) > 20 else None})
    return k, out


def vos_links():
    h = fetch(VOS_PAGE) or ""
    found = {}
    for href in re.findall(r'href="([^"]+\.xlsx)"', h):
        full = urllib.parse.urljoin(VOS_PAGE, html.unescape(href))
        m = re.search(r"Vysledky_vyhodnotenia_stavu_VOS_(VLDD|VLD|GYN|SAS)_(20\d\d)\.xlsx", full)
        if m and (m.group(1) not in found or m.group(2) > found[m.group(1)][0]):
            found[m.group(1)] = (m.group(2), full)
    if not found:  # záloha: odhad adresy podľa roka
        y = dt.date.today().year
        for yy in (y, y - 1):
            for kind in ("VLD", "VLDD", "GYN", "SAS"):
                if kind in found:
                    continue
                for mm in ("06", "05", "07", "01", "02", "03", "04"):
                    u = f"{UDZS}/wp-content/uploads/{yy}/{mm}/Vysledky_vyhodnotenia_stavu_VOS_{kind}_{yy}.xlsx"
                    b = fetch(u, binary=True, tries=1)
                    if b and b[:2] == b"PK":
                        found[kind] = (str(yy), u)
                        break
    return {k: v[1] for k, v in found.items()}


def main():
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    res = dict(old)
    raw = Path(sys.argv[sys.argv.index("--raw") + 1]) if "--raw" in sys.argv else None
    # MZ SR
    h = (next(raw.glob("*zoradeni_do_1*")).read_text(encoding="utf-8") if raw else fetch(MZ_URL)) or ""
    mz = parse_mz(h)
    if len(mz) >= 40:
        res["siet"] = {"zdroj": MZ_URL, "nemocnice": mz, "kontrola": dt.date.today().isoformat()}
        print(f"sieť nemocníc: {len(mz)} nemocníc")
    else:
        print(f"sieť nemocníc: podozrivo málo ({len(mz)}), ponechávam uložené")
    # ÚDZS čakanie
    if raw:
        f = next(raw.glob("*analyz*cakajuci*.pdf"), None) or next(raw.glob("*Analyza_Poistenci*"), None)
        url, blob = ("(lokálny súbor)", f.read_bytes()) if f else (None, None)
    else:
        url, blob = latest_cakanie()
    if blob and blob[:4] == b"%PDF":
        if url != (old.get("cakanie") or {}).get("zdroj") or raw:
            c = parse_cakanie(pdf_text(blob))
            if c.get("navrhy") and c.get("k"):
                c["zdroj"] = url
                res["cakanie"] = c
                print(f"čakanie: k {c['k']}, {c['navrhy']} návrhov, priemer {c.get('priemer')} dní, {len(c.get('lcd', []))} nemocníc s prekročením")
            else:
                print("čakanie: PDF sa nepodarilo prečítať, ponechávam uložené")
        else:
            print("čakanie: bez zmeny")
    else:
        print("čakanie: analýza ÚDZS nenájdená, ponechávam uložené")
    # ÚDZS sieť ambulancií
    vos = dict(old.get("vos") or {})
    if raw:
        files = {k: next(raw.glob(f"*vos_{k.lower()}_*.xlsx"), None) for k in ("VLD", "VLDD", "GYN", "SAS")}
        blobs = {k: (f.read_bytes() if f else None) for k, f in files.items()}
        links = {k: "(lokálny súbor)" for k in files}
    else:
        links = vos_links()
        blobs = {k: fetch(u, binary=True) for k, u in links.items()}
    for kind, b in blobs.items():
        if not b or b[:2] != b"PK":
            print(f"sieť ambulancií {kind}: nestiahnuté")
            continue
        try:
            k, d = parse_vos(kind, b)
        except Exception as e:  # noqa: BLE001
            print(f"sieť ambulancií {kind}: chyba {e}")
            continue
        if len(d) >= 40 or (kind == "SAS" and len(d) >= 20):
            vos[kind.lower()] = {"k": k, "zdroj": links[kind], "okresy": d}
            print(f"sieť ambulancií {kind}: k {k}, {len(d)} okresov")
    res["vos"] = vos
    res["datum"] = dt.date.today().isoformat()
    OUT.write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
