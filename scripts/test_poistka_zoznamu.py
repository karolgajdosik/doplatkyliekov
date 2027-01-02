"""Poistka zoznamu: jednodňový výkyv neprejde, potvrdená zmena a nový mesiac áno."""

import json
import tempfile
from pathlib import Path

from poistka_zoznamu import je_kopia, prevezmi

d = Path(tempfile.mkdtemp())


def beh(mesiac, ceny, den):
    novy = {"platnostIso": mesiac, "prices": ceny}
    ano, _ = prevezmi(d, novy, den)
    if ano:
        (d / "next.json").write_text(json.dumps(novy))
    return ano


A, B, C = {"X": (3, 1, 2)}, {"X": (2, 1, 1)}, {"X": (3, 1, 2), "Y": (1, 1, 0)}
JAN, FEB = "2027-01-01", "2027-02-01"
assert beh(JAN, A, "2026-12-22"), "prvý zoznam sa prevezme hneď"
assert beh(JAN, A, "2026-12-23"), "rovnaký zoznam prejde"
assert not beh(JAN, B, "2026-12-30") and not beh(JAN, B, "2026-12-30"), "zmena v prvý deň čaká, aj pri opakovaní"
assert beh(JAN, A, "2026-12-31") and not (d / "next_caka.json").exists(), "návrat k pôvodnému čakanie zruší"
assert not beh(JAN, B, "2027-01-02"), "po zrušení sa čaká odznova"
assert not beh(JAN, C, "2027-01-03"), "iná zmena čaká odznova"
assert beh(JAN, C, "2027-01-04"), "zmena potvrdená v iný deň prejde"
assert beh(FEB, B, "2027-01-20"), "nový mesiac sa prevezme hneď"
assert je_kopia({"X": [3, 1, 2]}, A) and not je_kopia(B, A) and not je_kopia(C, A) and not je_kopia({}, {}), "kópia platného zoznamu"
print("poistka zoznamu: v poriadku")
