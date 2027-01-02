"""Poistka zoznamu na budúci mesiac.

Prvý zverejnený zoznam sa prevezme hneď. Keď sa už prevzatý zoznam na ten istý mesiac zmení, nová podoba sa uloží
až vtedy, keď ju ministerstvo vráti aj v iný deň. Dovtedy ostáva predošlá. Dôvod: 30. 12. 2026 prišli jeden deň iné
ceny na január (podľa všetkého februárový návrh) a na druhý deň sa vrátili pôvodné.

Zoznam úplne zhodný s platným sa berie ako nezverejnený: 1. 1. 2027 bola na podstránke februára len kópia januárového
a web preto hlásil „0 zmien od 1. februára“ namiesto januárových zmien. Medzi mesiacmi sa vždy zmenia desiatky balení.
"""

import hashlib
import json


def _nacitaj(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def je_kopia(ceny, platne):
    """True, ak sú ceny budúceho zoznamu do jedného zhodné s platným zoznamom."""
    return bool(ceny) and {k: list(v) for k, v in ceny.items()} == {k: list(v) for k, v in platne.items()}


def prevezmi(data, novy, dnes):
    """(zapísať?, počet zmenených balení). data = priečinok, novy = obsah next.json, dnes = RRRR-MM-DD."""
    caka = data / "next_caka.json"
    stary = _nacitaj(data / "next.json")
    a, b = stary.get("prices") or {}, novy["prices"]
    zmien = sum(1 for k in {*a, *b} if (list(a[k]) if k in a else None) != (list(b[k]) if k in b else None))
    if not a or stary.get("platnostIso") != novy["platnostIso"] or not zmien:
        caka.unlink(missing_ok=True)
        return True, zmien
    odtlacok = hashlib.sha256(json.dumps(b, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    w = _nacitaj(caka)
    ista = w.get("odtlacok") == odtlacok and w.get("platnostIso") == novy["platnostIso"]
    if ista and w.get("od", dnes) < dnes:
        caka.unlink(missing_ok=True)
        return True, zmien
    if not ista:
        caka.write_text(json.dumps({"platnostIso": novy["platnostIso"], "odtlacok": odtlacok, "od": dnes,
                                    "zmien": zmien}), encoding="utf-8")
    return False, zmien
