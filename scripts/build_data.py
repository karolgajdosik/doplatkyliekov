"""Stiahne Zoznam kategorizovaných liekov MZ SR s prílohami a dáta ŠÚKL o výpadkoch
a pripraví z nich dáta pre web doplatkyliekov.sk.

Výstupy:
  site/data.json            ľahké dáta pre vyhľadávač na hlavnej stránke
  data/full.json            všetky údaje o liekoch platných v aktuálnom mesiaci
  data/ref.json             číselníky: ATC skupiny, výrobcovia, štáty, odbornosti lekárov, indikačné obmedzenia
  data/next.json            ceny zo zoznamu na budúci mesiac (ak už je zverejnený)
  data/history/RRRR-MM.json ceny za jednotlivé mesiace (spätne doplní chýbajúce)
  data/vypadky.json         stav dodávok podľa hlásení ŠÚKL

Použitie:
  python scripts/build_data.py                     # stiahne všetko z internetu
  python scripts/build_data.py --raw cesta/k/raw   # použije lokálne stiahnuté súbory (priečinky RRRRMM)
"""
import datetime as dt
import http.client
import io
import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import openpyxl

sys.path.insert(0, str(Path(__file__).parent))
from build_pages import lean_groups  # noqa: E402
from poistka_zoznamu import je_kopia, prevezmi  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SITE_DATA = ROOT / "site" / "data.json"
DATA = ROOT / "data"
HISTORY = DATA / "history"
BASE = "https://www.health.gov.sk/Zdroje?/Sources/kategorizacia/zkl/"
# od 14. 12. 2026 nová databáza ŠÚKL (starý portal.sukl.sk už údaje neposkytuje)
SUKL_XLSX = "https://www.sukl.sk/informacie-o-dostupnosti-liekov-na-trhu?export=xlsx"
MIN_ITEMS = 1000      # ochrana pred poškodeným súborom
MIN_VYPADKY = 1000    # bežne okolo 2 900; menej znamená prázdny alebo neúplný export
HISTORY_MONTHS = 24   # koľko mesiacov histórie udržiavať

UA = {"User-Agent": "doplatkyliekov.sk data updater"}
RAW_DIR = None


# ---------- sťahovanie ----------

def fetch(url, attempts=12):
    """Stiahne súbor. Server MZ SR často preruší spojenie uprostred prenosu,
    preto pri prerušení pokračujeme od prijatého bajtu (HTTP Range) a skúšame znova."""
    data = b""
    total = None
    for attempt in range(1, attempts + 1):
        headers = dict(UA)
        if data:
            headers["Range"] = f"bytes={len(data)}-"
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                if data and r.status != 206:  # server ignoroval Range, začíname odznova
                    data = b""
                if total is None or r.status == 200:
                    cl = r.headers.get("Content-Length")
                    total = (len(data) + int(cl)) if cl else None
                try:
                    data += r.read()
                except http.client.IncompleteRead as e:
                    data += e.partial
                    print(f"  pokus {attempt}: prerušené pri {len(data)} B, pokračujem")
                    time.sleep(2)
                    continue
            if total is None or len(data) >= total:
                return data
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            print(f"  pokus {attempt}: HTTP {e.code}")
            time.sleep(3)
        except Exception as e:  # noqa: BLE001
            print(f"  pokus {attempt}: {e}")
            time.sleep(3)
    raise RuntimeError(f"nepodarilo sa stiahnuť celý súbor ({len(data)} B z {total})")


# Od 5. 11. 2026 má MZ SR nový web: každý mesiac má podstránku .../zoznam-kategorizovanych-liekov/liekyRRRRMM/
# a súbory sú na cloud.health.gov.sk; súbor nájdeme podľa textu odkazu. Pôvodné adresy /Zdroje?/Sources/… vracajú 404.
NEW_LIST = "https://www.health.gov.sk/odbornik/kategorizacia-a-cenotvorba/kategorizacia-liekov/zoznam-kategorizovanych-liekov/"
LINK_TEXT = [  # (začiatok pôvodného názvu súboru, regulárny výraz na text odkazu)
    ("cast_A_zoznam_liekov", r"^Zoznam liekov\b"),
    ("zoznam_IO_po_produktoch", r"^Zoznam indikačných obmedzení\s*[–-]\s*Produkty"),
    ("cast_E_", r"^Časť E\b"),
    ("cast_F_", r"^Časť F\b"),
    ("cast_G_", r"^Časť G\b"),
    ("cast_H_", r"^Časť H\b"),
]
_month_links = {}


def month_links(y, m):
    """{text odkazu: url} z podstránky mesiaca na novom webe MZ SR."""
    key = f"{y}{m:02d}"
    if key not in _month_links:
        links = {}
        for attempt in range(1, 6):
            try:
                req = urllib.request.Request(f"{NEW_LIST}lieky{key}/", headers=UA)
                with urllib.request.urlopen(req, timeout=90) as r:
                    t = r.read().decode("utf-8", "replace")
                for href, txt in re.findall(r'<a [^>]*href="(https://cloud\.health\.gov\.sk/s/[A-Za-z0-9]+/download)[^"]*"[^>]*>(.*?)</a>', t, re.S):
                    txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", txt))).strip()
                    links.setdefault(txt, href)
                break
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    break
                print(f"  podstránka {key}, pokus {attempt}: HTTP {e.code}")
                time.sleep(3)
            except Exception as e:  # noqa: BLE001
                print(f"  podstránka {key}, pokus {attempt}: {e}")
                time.sleep(3)
        _month_links[key] = links
    return _month_links[key]


def get_file(y, m, name):
    """Vráti obsah prílohy zoznamu za daný mesiac alebo None, ak neexistuje."""
    folder = f"{y}{m:02d}"
    if RAW_DIR:
        p = RAW_DIR / folder / name
        return p.read_bytes() if p.exists() else None
    urls = []
    pat = next((rx for pref, rx in LINK_TEXT if name.startswith(pref)), None)
    if pat:
        urls += [u for txt, u in month_links(y, m).items() if re.search(pat, txt, re.I)][:1]
    urls.append(BASE + f"{folder}/{name}")  # pôvodná adresa (pre istotu, ak by ju ministerstvo obnovilo)
    for url in urls:
        try:
            data = fetch(url)
        except Exception as e:  # noqa: BLE001
            print(f"  nedostupné: {folder}/{name} ({e})")
            continue
        if data[:2] != b"PK":  # xlsx aj docx sú zip
            print(f"  nie je xlsx/docx: {folder}/{name}")
            continue
        return data
    return None


def part_a(y, m):
    return get_file(y, m, f"cast_A_zoznam_liekov_N_k_01_{m:02d}_{y}.xlsx")


def shift(y, m, delta):
    mm = m + delta
    return y + (mm - 1) // 12, (mm - 1) % 12 + 1


def label(y, m):
    return f"1. {m}. {y}"


# ---------- spracovanie ----------

def num(x):
    if isinstance(x, (int, float)):
        return round(float(x), 2)
    if isinstance(x, str):
        try:
            return round(float(x.replace(",", ".").replace(" ", "").replace("%", "")), 2)
        except ValueError:
            return None
    return None


def txt(x):
    if x is None:
        return ""
    return re.sub(r"\s+", " ", str(x).replace("\xa0", " ")).strip()


def rows_of(xlsx_bytes, sheet=0):
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), read_only=True)
    ws = wb.worksheets[sheet] if isinstance(sheet, int) else wb[sheet]
    return ws.iter_rows(values_only=True)


class BadFile(Exception):
    pass


def parse_part_a(xlsx_bytes, full=True):
    rows = rows_of(xlsx_bytes)
    h1, h2 = next(rows), next(rows)
    head = [(a or b or "") for a, b in zip(h1, h2)]
    need = {"Názov": 5, "Doplnok": 6, "Konečná c.": 10, "ÚZP": 11, "DOP": 13, "Typ lieku": 4,
            "PDOP Limit": 16, "PO": 17, "Kód IO": 22}
    for name, idx in need.items():
        if idx >= len(head) or head[idx] != name:
            sys.exit(f"Zmenila sa štruktúra súboru: na pozícii {idx} čakám stĺpec {name}, je tam {head[idx:idx+1]}.")

    groups, cur = [], None
    for r in rows:
        if not r or len(r) < 27:
            continue
        # riadok skupiny: ATC kód, bez ceny a typu lieku (stĺpec OL/PL môže byť vyplnený, napr. "§" pri morfíne)
        if r[0] and r[5] and r[10] is None and r[4] is None and re.fullmatch(r"[A-Z]\d\d[A-Z0-9]*", txt(r[0])):
            cur = {"a": txt(r[0]), "s": txt(r[5]), "f": txt(r[6]), "i": []}
            groups.append(cur)
        elif cur is not None and r[5]:
            item = {"kod": txt(r[0]), "name": txt(r[5]), "pack": txt(r[6]),
                    "konc": num(r[10]), "uzp": num(r[11]), "dop": num(r[13]), "typ": txt(r[4])}
            if full:
                item.update({
                    "gp": txt(r[1]) == "X",           # predpisuje sa názvom liečiva
                    "zwy": txt(r[2]),                 # Z = zmluva MEA, W, Y = NOAK
                    "olpl": txt(r[3]),                # omamná/psychotropná látka (modrý pruh)
                    "drz": txt(r[7]),                 # skratka držiteľa registrácie
                    "stat": txt(r[8]),
                    "sdl": num(r[9]),                 # počet štandardných dávok v balení
                    "su": txt(r[12]),                 # spôsob úhrady
                    "pdop": num(r[16]),               # doplatok za najlacnejší náhradný liek (ochranný limit)
                    "po": [p.strip() for p in txt(r[17]).split(",") if p.strip()],
                    "io": txt(r[18]),                 # "ind.obm." / "ind.obm.,ZP"
                    "podm": txt(r[19]), "docas": txt(r[20]),
                })
            cur["i"].append(item)
    groups = [g for g in groups if g["i"]]
    n = sum(len(g["i"]) for g in groups)
    if n < MIN_ITEMS:
        raise BadFile(f"Príliš málo liekov ({n}), súbor je asi poškodený.")
    return groups, n


def prices_map(groups):
    return {it["kod"]: [it["konc"], it["uzp"], it["dop"]] for g in groups for it in g["i"]}


def parse_atc(xlsx_bytes):
    out = {}
    for r in rows_of(xlsx_bytes):
        code, name = txt(r[0]) if r else "", txt(r[1]) if r and len(r) > 1 else ""
        if re.fullmatch(r"[A-Z](\d\d)?([A-Z]{1,2})?(\d\d)?", code) and name:
            out[code] = name
    return out


def parse_pairs(xlsx_bytes):
    out = {}
    for r in rows_of(xlsx_bytes):
        if not r or len(r) < 2:
            continue
        k, v = txt(r[0]), txt(r[1])
        if k and v and k.lower() not in ("skratka",) and not k.startswith("Časť"):
            out[k] = v
    return out


def parse_docx_table(docx_bytes):
    """Vytiahne riadky tabuliek z .docx bez ďalších knižníc."""
    xml = zipfile.ZipFile(io.BytesIO(docx_bytes)).read("word/document.xml").decode("utf-8")
    rows = []
    for tr in re.findall(r"<w:tr[ >].*?</w:tr>", xml, re.S):
        cells = []
        for tc in re.findall(r"<w:tc[ >].*?</w:tc>", tr, re.S):
            paras = re.findall(r"<w:p[ >].*?</w:p>", tc, re.S) or [tc]
            text = " ".join("".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", p)) for p in paras)
            cells.append(txt(text))
        rows.append(cells)
    return rows


def parse_odbornosti(docx_bytes):
    out = {}
    for cells in parse_docx_table(docx_bytes):
        if len(cells) >= 2 and re.fullmatch(r"[A-Z]{2,4}", cells[0] or ""):
            name = cells[1]
            name = re.sub(r"^lekár,? ktorý poskytuje zdravotnú starostlivosť\s*(v|vo)\s*", "", name)
            name = re.sub(r"^(sub)?špecializačnom odbore\s*", "", name)
            name = name.replace(" alebo v subšpecializačnom odbore ", " / ").replace(" alebo v špecializačnom odbore ", " / ")
            out[cells[0]] = name
    return out


def parse_io(xlsx_bytes):
    """Indikačné obmedzenia po produktoch: {kód IO: text} a {kód ŠÚKL: [kódy IO]}."""
    texts, by_kod = {}, {}
    rows = rows_of(xlsx_bytes, "Sumár_IO")
    head = [txt(c) for c in next(rows)]
    ci = {h: i for i, h in enumerate(head)}
    for r in rows:
        if not r:
            continue
        code, kod, text = txt(r[ci["Kód IO"]]), txt(r[ci["ŠÚKL"]]), str(r[ci["Znenie IO"]] or "").strip()
        if not code or not kod:
            continue
        texts.setdefault(code, re.sub(r"[ \t\xa0]+", " ", text))
        by_kod.setdefault(kod, [])
        if code not in by_kod[kod]:
            by_kod[kod].append(code)
    return texts, by_kod


TYPY_VYPADKOV = {"prerušenie": "R", "zrušenie": "Z", "obnovenie": "O", "prvé uvedenie": "U"}


def iso_datum(v):
    """Dátum z bunky (datetime, D.M.RRRR alebo RRRR-MM-DD) ako RRRR-MM-DD, inak prázdny text."""
    if isinstance(v, (dt.date, dt.datetime)):
        return v.strftime("%Y-%m-%d")
    t = str(v or "").strip()
    m = re.match(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})", t)
    if m:
        return f"{m[3]}-{int(m[2]):02d}-{int(m[1]):02d}"
    return t[:10] if re.match(r"\d{4}-\d{2}-\d{2}", t) else ""


def parse_vypadky(xlsx_bytes, today):
    """Posledný platný stav dodávok pre každý kód ŠÚKL podľa hlásení držiteľov."""
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes), data_only=True)
    rows = wb.worksheets[0].iter_rows(values_only=True)
    head = [str(c or "").strip().lower() for c in next(rows)]
    stlpce = ("kód šúkl", "typ oznámenia", "platnosť od", "dátum hlásenia")
    chyba = [c for c in stlpce if c not in head]
    if chyba:
        raise ValueError(f"v exporte ŠÚKL chýbajú stĺpce {chyba}, hlavička: {head}")
    ik, it, ie, ih = (head.index(c) for c in stlpce)
    notices = {}
    for row in rows:
        kod = str(row[ik] if row[ik] is not None else "").strip()
        if kod.isdigit():
            kod = kod.zfill(5)   # číselné bunky strácajú úvodné nuly
        cas = re.search(r"\d{2}:\d{2}", str(row[ih] or ""))   # poradie hlásení v ten istý deň
        eff, sub = iso_datum(row[ie]), iso_datum(row[ih]) + (" " + cas[0] if cas else "")
        typ = TYPY_VYPADKOV.get(str(row[it] or "").strip().lower())
        if kod and eff and typ:
            notices.setdefault(kod, []).append((eff, sub, typ))
    out = {}
    iso = today.isoformat()
    for kod, ns in notices.items():
        ns.sort()
        past = [n for n in ns if n[0] <= iso]
        future = [n for n in ns if n[0] > iso]
        cur = past[-1] if past else None
        state = {}
        if cur and cur[2] in ("R", "Z"):
            state = {"stav": cur[2], "od": cur[0]}
        nxt = next((n for n in future if n[2] in ("R", "Z")), None)
        if nxt and not state:
            state = {"stav": "P" + nxt[2], "od": nxt[0]}   # ohlásené do budúcna
        if state:
            out[kod] = state
    return out


# ---------- hlavný beh ----------

def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def main():
    global RAW_DIR
    args = sys.argv[1:]
    today = dt.date.today()
    if "--raw" in args:
        RAW_DIR = Path(args[args.index("--raw") + 1])
    if "--today" in args:
        today = dt.date.fromisoformat(args[args.index("--today") + 1])

    # aktuálny zoznam (platný v tomto mesiaci, inak posledný dostupný)
    cur = None
    for delta in (0, -1, -2):
        y, m = shift(today.year, today.month, delta)
        print(f"Zoznam {m}/{y}")
        data = part_a(y, m)
        if data:
            cur = (y, m, data)
            break
    if not cur:
        sys.exit("Nepodarilo sa stiahnuť žiadny zoznam.")
    y, m, data = cur
    groups, n = parse_part_a(data)
    iso = f"{y}-{m:02d}-01"
    print(f"Aktuálny zoznam od {label(y, m)}: {len(groups)} skupín, {n} balení")

    # číselníky
    ref = {"atc": {}, "drz": {}, "staty": {}, "odbornosti": {}, "io": {}, "io_kod": {}}
    for name, key, fn in [("cast_E_kody_ATC.xlsx", "atc", parse_atc),
                          ("cast_G_skr_vyrob.xlsx", "drz", parse_pairs),
                          ("cast_F_staty_vyrob.xlsx", "staty", parse_pairs),
                          ("cast_H_skr_lek.docx", "odbornosti", parse_odbornosti)]:
        b = get_file(y, m, name)
        if b:
            try:
                ref[key] = fn(b)
            except Exception as e:  # noqa: BLE001
                print(f"  chyba pri spracovaní {name}: {e}")
        print(f"  {name}: {len(ref[key])} položiek")
    b = get_file(y, m, f"zoznam_IO_po_produktoch_k_01_{m:02d}_{y}.xlsx")
    if b:
        ref["io"], ref["io_kod"] = parse_io(b)
    print(f"  indikačné obmedzenia: {len(ref['io'])} textov, {len(ref['io_kod'])} liekov")

    # výstupy pre aktuálny mesiac
    lean = lean_groups(groups)
    write_json(SITE_DATA, {"platnost": label(y, m), "platnostIso": iso, "groups": lean})
    write_json(DATA / "full.json", {"platnost": label(y, m), "platnostIso": iso, "groups": groups})
    write_json(DATA / "ref.json", ref)
    write_json(HISTORY / f"{y}-{m:02d}.json", prices_map(groups))

    # budúci mesiac
    ny, nm = shift(y, m, 1)
    nb = part_a(ny, nm)
    try:
        ng = parse_part_a(nb, full=False)[0] if nb else None
    except BadFile as e:
        print(f"Budúci zoznam {nm}/{ny} sa nedá spracovať ({e}), ponechávam predošlý")
        nb = ng = None
        if (DATA / "next.json").exists():
            nb = True
    if ng and je_kopia(prices_map(ng), prices_map(groups)):
        print(f"Zoznam od {label(ny, nm)} je len kópia platného zoznamu, beriem ho ako nezverejnený")
        nb = ng = None
    if ng:
        novy = {"platnost": label(ny, nm), "platnostIso": f"{ny}-{nm:02d}-01", "prices": prices_map(ng)}
        prevziat, zmien = prevezmi(DATA, novy, today.isoformat())
        if prevziat:
            write_json(DATA / "next.json", novy)
            print(f"Budúci zoznam od {label(ny, nm)} spracovaný")
        else:
            print(f"::warning title=next::Zoznam od {label(ny, nm)} sa zmenil pri {zmien} baleniach, "
                  "čaká na potvrdenie ďalším dňom, ostáva predošlý")
    elif not nb:
        (DATA / "next.json").unlink(missing_ok=True)
        print("Budúci zoznam ešte nie je zverejnený")

    # história: doplní chýbajúce mesiace, staršie odstráni
    # mesiace, ktorých súbor na webe MZ SR je poškodený, sa zapíšu do history_skip.json a viac sa nesťahujú
    skip_path = DATA / "history_skip.json"
    skip = set(json.loads(skip_path.read_text(encoding="utf-8"))) if skip_path.exists() else set()
    keep = set()
    for d in range(0, HISTORY_MONTHS):
        hy, hm = shift(y, m, -d)
        key = f"{hy}-{hm:02d}"
        keep.add(f"{key}.json")
        p = HISTORY / f"{key}.json"
        if p.exists() or key in skip:
            continue
        try:
            hb = part_a(hy, hm)
            if hb:
                hg, _ = parse_part_a(hb, full=False)
                write_json(p, prices_map(hg))
                print(f"  história {hm}/{hy} doplnená")
        except Exception as e:  # noqa: BLE001 – história nie je kritická
            print(f"  história {hm}/{hy} preskočená: {e}")
            skip.add(key)
    oldest = "{}-{:02d}".format(*shift(y, m, -(HISTORY_MONTHS - 1)))
    skip = sorted(k for k in skip if k >= oldest)
    if skip:
        write_json(skip_path, skip)
    else:
        skip_path.unlink(missing_ok=True)
    for p in HISTORY.glob("*.json"):
        if p.name not in keep:
            p.unlink()

    # výpadky ŠÚKL
    try:
        if RAW_DIR and (RAW_DIR / "sukl" / "prerusenia.xlsx").exists():
            vb = (RAW_DIR / "sukl" / "prerusenia.xlsx").read_bytes()
        else:
            vb = fetch(SUKL_XLSX, attempts=6)
        vyp = parse_vypadky(vb, today)
        if len(vyp) < MIN_VYPADKY:
            raise ValueError(f"export obsahuje len {len(vyp)} liekov")
        prev = json.loads((DATA / "vypadky.json").read_text(encoding="utf-8")) if (DATA / "vypadky.json").exists() else {}
        if prev.get("lieky") != vyp:  # dátum meníme len pri zmene, aby nevznikali zbytočné commity
            write_json(DATA / "vypadky.json", {"datum": today.isoformat(), "lieky": vyp})
        print(f"Výpadky ŠÚKL: {len(vyp)} liekov s hláseným prerušením alebo ukončením")
    except Exception as e:  # noqa: BLE001
        print(f"::warning title=Výpadky ŠÚKL::Výpadky ŠÚKL sa nepodarilo načítať ({e}), ponechávam predchádzajúce")


if __name__ == "__main__":
    main()
