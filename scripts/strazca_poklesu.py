#!/usr/bin/env python3
"""Strážca poklesu údajov: spúšťa sa po zbere a pred uložením dát (rovnaký súbor majú Mesto, Doplatky aj Faktická).

Porovná práve stiahnuté JSON súbory s poslednou uloženou verziou (git HEAD):
- položiek je o polovicu menej (alebo sa súbor nedá prečítať): vráti sa posledná dobrá verzia,
- položiek je o 20 až 50 % menej: nové údaje ostanú, ale pokles sa nahlási.
Nález zapíše do <priečinok>/strazca/<úloha>.json. Odtiaľ ho číta kontrola webu a Riadiace centrum.
Dôvod: zdroj po zmene alebo výpadku vrátil prázdny zoznam a web ho ukazoval (výpadky liekov 13. až 24. 12. 2026,
hlasovania Bratislavy 23. až 30. 12. 2026).

Keď je pokles správny, pridaj riadok „cesta kľúč“ do scripts/strazca_povolene.txt (kľúč z hlásenia, v oboch
častiach platí *; samotná * v kľúči = celý súbor).

Použitie: python strazca_poklesu.py <úloha> [cesta …]      predvolené cesty: data public/data
Skončí vždy kódom 0, aby nezastavil uloženie ostatných dát.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from fnmatch import fnmatch
from pathlib import Path

NAJMENEJ = 20      # menšie zoznamy kolíšu prirodzene
NAHLASIT, VRATIT = 0.8, 0.5
POVOLENE = Path(__file__).resolve().parent / "strazca_povolene.txt"


def git(*a: str) -> bytes:
    return subprocess.run(["git", *a], capture_output=True, check=True).stdout


def pocty(d: object) -> dict[str, int]:
    """Dĺžky zoznamov a slovníkov do hĺbky troch úrovní; do veľkých zbierok sa nevnára."""
    von: dict[str, int] = {}

    def w(x: object, p: str, h: int) -> None:
        if not isinstance(x, (list, dict)):
            return
        von[p or "/"] = len(x)
        if h < 3 and isinstance(x, dict) and len(x) < NAJMENEJ:
            for k, v in x.items():
                w(v, f"{p}/{k}", h + 1)

    w(d, "", 0)
    return von


def poklesy(stare: object, nove: object) -> list[tuple[str, int, int]]:
    n = pocty(nove)
    return [(k, v, n.get(k, 0)) for k, v in pocty(stare).items() if v >= NAJMENEJ and n.get(k, 0) < v * NAHLASIT]


def povolene() -> set[tuple[str, str]]:
    if not POVOLENE.exists():
        return set()
    return {tuple(r.split()[:2]) for r in POVOLENE.read_text(encoding="utf-8").splitlines() if r.strip() and not r.startswith("#")}


def skontroluj(cesty: list[str]) -> list[dict]:
    ok, nalezy = povolene(), []
    smie = lambda f, k: any(fnmatch(f, a) and fnmatch(k, b) for a, b in ok)  # noqa: E731
    for f in git("diff", "--name-only", "-z", "--diff-filter=M", "HEAD", "--", *cesty).decode().split("\0"):
        if not f.endswith((".json", ".geojson")) or "/strazca/" in f or smie(f, "*"):
            continue
        try:
            stare = json.loads(git("show", f"HEAD:{f}"))
        except ValueError:
            continue  # aj uložená verzia je chybná, nie je k čomu sa vrátiť
        try:
            zle = [(k, a, b) for k, a, b in poklesy(stare, json.loads(Path(f).read_text(encoding="utf-8"))) if not smie(f, k)]
            text = ", ".join(f"{k} {a} → {b}" for k, a, b in zle)
            vratit = any(b < a * VRATIT for _, a, b in zle)
        except ValueError:
            zle, text, vratit = [("*", 0, 0)], "súbor sa nedá prečítať", True
        if not zle:
            continue
        if vratit:
            git("checkout", "HEAD", "--", f)
        nalezy.append({"subor": f, "co": text, "vratene": vratit})
    return nalezy


def main() -> int:
    uloha, cesty = sys.argv[1], [c for c in (sys.argv[2:] or ["data", "public/data"]) if Path(c).exists()]
    nalezy = skontroluj(cesty)
    for n in nalezy:
        print(f"::warning title=Strážca poklesu::{n['subor']}: {n['co']}, {'ostáva predošlá verzia' if n['vratene'] else 'uložené, treba preveriť'}")
    von = Path("data/strazca") / f"{uloha}.json"
    stare = json.loads(von.read_text(encoding="utf-8")) if von.exists() else {}
    if nalezy:
        von.parent.mkdir(parents=True, exist_ok=True)
        von.write_text(json.dumps({"kedy": datetime.now(timezone.utc).isoformat(timespec="seconds"), "nalezy": nalezy}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    elif stare.get("nalezy"):
        von.write_text(json.dumps({"kedy": datetime.now(timezone.utc).isoformat(timespec="seconds"), "nalezy": []}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if nalezy or stare.get("nalezy"):
        git("add", str(von))
    if not nalezy:
        print("Strážca poklesu: údaje sú v poriadku.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        print(f"::warning title=Strážca poklesu::kontrola neprebehla ({e})")
