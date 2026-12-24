"""Kontrola prechodu na nové zoznamy MZ SR a nové sumy ochranného limitu (beží denne v update-data.yml po build_pages.py).

Kontroluje:
- zoznam liekov: od 2. dňa mesiaca musí web používať zoznam platný od 1. dňa; od 25. dňa by mal byť známy zoznam na budúci mesiac;
- výpadky liekov ŠÚKL: zoznam nesmie byť prázdny ani dlhšie ako týždeň bez zmeny;
- zdravotnícke pomôcky a dietetické potraviny (štvrťročne): od 2. dňa štvrťroka musí platiť nový zoznam, od 25. dňa
  posledného mesiaca štvrťroka by mal byť známy zoznam na ďalší štvrťrok;
- prelom roka: v decembri musia byť známe sumy ochranného limitu na nový rok (PMMZ v build_pages.py), tabuľka PMMZ
  v functions/api/asistent.js sa musí zhodovať, a vygenerovaná stránka /ochranny-limit/ musí mať sumy na aktuálny rok;
  od zverejnenia januárového zoznamu musí existovať stránka „Čo sa mení od 1. januára“.

Pri probléme zapíše kontrola_zoznamov.md (workflow z neho založí GitHub issue alebo doplní komentár do otvoreného)
a vypíše ::warning. Skript nikdy nekončí chybou, aby nezastavil aktualizáciu dát.

Použitie: python scripts/kontrola_zoznamov.py [--today RRRR-MM-DD]
"""
import ast
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA, SITE = ROOT / "data", ROOT / "site"
OUT = ROOT / "kontrola_zoznamov.md"
VYPADKY_MAX_DNI = 7


def load(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def pmmz_py():
    src = (ROOT / "scripts" / "build_pages.py").read_text(encoding="utf-8")
    m = re.search(r"^PMMZ = (\{.*?\n\})", src, re.S | re.M)
    return {int(k): float(v) for k, v in ast.literal_eval(m.group(1)).items()} if m else {}


def pmmz_js():
    src = (ROOT / "functions" / "api" / "asistent.js").read_text(encoding="utf-8")
    m = re.search(r"const PMMZ = \{([^}]*)\}", src)
    return {int(k): float(v) for k, v in re.findall(r"(\d{4})\s*:\s*([\d.]+)", m.group(1))} if m else {}


def hranice(m):
    f = lambda x: f"{x:,.2f}".replace(",", " ").replace(".", ",")
    return f(round(m * 0.6, 2)), f(round(m * 1.8, 2))


def add_month(y, m, k=1):
    m += k
    return y + (m - 1) // 12, (m - 1) % 12 + 1


def check(today):
    problems, ok = [], []
    y, m, d = today.year, today.month, today.day
    cur = f"{y}-{m:02d}-01"
    ny, nm = add_month(y, m)
    nxt = f"{ny}-{nm:02d}-01"

    # --- zoznam liekov (mesačne) ---
    site = load(SITE / "data.json") or {}
    if d >= 2 and site.get("platnostIso") != cur:
        problems.append(f"Web používa zoznam liekov platný od {site.get('platnostIso', '?')}, ale od {cur} má platiť nový. "
                        "Skontrolujte krok „Stiahnuť a spracovať zoznam“ (build_data.py) a stránku ministerstva.")
    else:
        ok.append(f"Zoznam liekov: platí od {site.get('platnostIso', '?')}")
    nx = load(DATA / "next.json") or {}
    if nx.get("platnostIso") == nxt:
        ok.append(f"Zoznam liekov na budúci mesiac ({nxt}) je známy")
    elif d >= 25:
        problems.append(f"Ministerstvo zatiaľ nezverejnilo (alebo sme nenačítali) zoznam liekov platný od {nxt}. "
                        "Zvyčajne vychádza v druhej polovici mesiaca; ak už je na webe MZ SR, skontrolujte LINK_TEXT v build_data.py.")

    # --- výpadky ŠÚKL (menia sa takmer každý deň) ---
    vyp = load(DATA / "vypadky.json") or {}
    limit = (today - dt.timedelta(days=VYPADKY_MAX_DNI)).isoformat()
    if not vyp.get("lieky") or vyp.get("datum", "") < limit:
        problems.append(f"Výpadky liekov ŠÚKL sa nezmenili od {vyp.get('datum', '?')} (liekov: {len(vyp.get('lieky') or {})}). "
                        "Skontrolujte export ŠÚKL (SUKL_XLSX v build_data.py).")
    else:
        ok.append(f"Výpadky ŠÚKL: {len(vyp['lieky'])} liekov, zmena {vyp['datum']}")

    # --- pomôcky a dietetické potraviny (štvrťročne) ---
    q_start = f"{y}-{(m - 1) // 3 * 3 + 1:02d}-01"
    q_last_month = m % 3 == 0
    for name, cur_f, next_f in (("Zdravotnícke pomôcky", "zp.json", "zp_next.json"),
                                ("Dietetické potraviny", "dp.json", "dp_next.json")):
        c = load(DATA / cur_f) or {}
        if c.get("od", "") < q_start and not (m % 3 == 1 and d == 1):
            problems.append(f"{name}: web používa zoznam od {c.get('od', '?')}, ale od {q_start} má platiť nový štvrťročný zoznam "
                            f"(krok {cur_f.replace('.json', '')} v update-data.yml).")
        else:
            ok.append(f"{name}: platí zoznam od {c.get('od', '?')}")
        if q_last_month:
            n = load(DATA / next_f) or {}
            if n.get("od") == nxt:
                ok.append(f"{name}: zoznam na ďalší štvrťrok ({nxt}) je známy")
            elif d >= 25:
                problems.append(f"{name}: zoznam na štvrťrok od {nxt} ešte nie je zverejnený alebo načítaný.")

    # --- ochranný limit ---
    py, js = pmmz_py(), pmmz_js()
    if py != js:
        problems.append(f"Tabuľka PMMZ sa líši: build_pages.py {py}, functions/api/asistent.js {js}. Zjednoťte ich.")
    rok_noveho = y + 1 if m == 12 else y
    if (m == 12 or m <= 3) and rok_noveho not in py:
        problems.append(f"Chýbajú sumy ochranného limitu na rok {rok_noveho}: doplňte do PMMZ (build_pages.py aj asistent.js) "
                        f"priemernú mesačnú mzdu za rok {rok_noveho - 2} podľa ŠÚ SR (hranice sú 60 % a 180 %).")
    elif rok_noveho in py:
        ok.append(f"Ochranný limit {rok_noveho}: hranice {' € a '.join(hranice(py[rok_noveho]))} €")
    lim = SITE / "ochranny-limit" / "index.html"
    if lim.exists() and y in py:
        html = lim.read_text(encoding="utf-8")
        mes, stv = hranice(py[y])
        if mes not in html or stv not in html or f"Limity na štvrťrok ({y})" not in html:
            problems.append(f"Stránka /ochranny-limit/ nemá sumy na rok {y} ({mes} € a {stv} €). Zostavte web znova.")
        else:
            ok.append(f"Stránka /ochranny-limit/ má sumy na rok {y}")

    # --- prelom roka: stránka „Čo sa mení od 1. januára“ ---
    rok_ny = y + 1 if m == 12 else y if m == 1 else None
    if rok_ny:
        nr = load(DATA / "novy_rok.json") or {}
        page = SITE / f"co-sa-meni-od-1-januara-{rok_ny}" / "index.html"
        if nr.get("rok") == rok_ny and page.exists():
            ok.append(f"Stránka „Čo sa mení od 1. januára {rok_ny}“ a banner na úvode sú vygenerované")
        elif (m == 12 and d >= 25) or m == 1:
            problems.append(f"Chýba stránka „Čo sa mení od 1. januára {rok_ny}“ (data/novy_rok.json alebo vygenerovaná stránka).")
    return problems, ok


def main():
    args = sys.argv[1:]
    today = dt.date.fromisoformat(args[args.index("--today") + 1]) if "--today" in args else dt.date.today()
    problems, ok = check(today)
    for line in ok:
        print("OK  ", line)
    for line in problems:
        print("::warning title=Kontrola zoznamov::" + line)
    if problems:
        OUT.write_text(f"Automatická kontrola zoznamov {today.strftime('%-d. %-m. %Y')} našla problémy:\n\n"
                       + "".join(f"- {p}\n" for p in problems)
                       + "\nV poriadku:\n\n" + "".join(f"- {o}\n" for o in ok)
                       + "\n_Kontrolu robí scripts/kontrola_zoznamov.py v workflow Aktualizácia zoznamu liekov._\n", encoding="utf-8")
    elif OUT.exists():
        OUT.unlink()


if __name__ == "__main__":
    main()
