"""Strážca poklesu: prázdny a neúplný zber vráti, menší pokles nahlási, rast a povolené poklesy nechá."""

import json
import os
import subprocess
import tempfile
from pathlib import Path

import strazca_poklesu as z

os.chdir(tempfile.mkdtemp())
g = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)  # noqa: E731
Path("data").mkdir()
pis = lambda f, x: Path("data", f).write_text(x if isinstance(x, str) else json.dumps(x))  # noqa: E731
cit = lambda f: json.loads(Path("data", f).read_text())  # noqa: E731
r = lambda n: list(range(n))  # noqa: E731
for f in ("prazdny", "mensi", "rast", "povoleny", "chybny"):
    pis(f + ".json", {"obdobia": {"10": {"poslanci": r(45)}}, "x": 1})
g("init", "-q"); g("add", "."); g("commit", "-qm", "a")
pis("prazdny.json", {"obdobia": {}})
pis("mensi.json", {"obdobia": {"10": {"poslanci": r(30)}}})
pis("rast.json", {"obdobia": {"10": {"poslanci": r(60)}}})
pis("povoleny.json", {"obdobia": {"10": {"poslanci": []}}})
pis("chybny.json", "{")
z.povolene = lambda: {("data/povol*.json", "/obdobia/*/poslanci")}
n = {Path(x["subor"]).stem: x["vratene"] for x in z.skontroluj(["data"])}
assert n == {"prazdny": True, "chybny": True, "mensi": False}, n
assert len(cit("prazdny.json")["obdobia"]["10"]["poslanci"]) == 45 and cit("chybny.json")["x"] == 1, "vráti sa predošlá verzia"
assert len(cit("mensi.json")["obdobia"]["10"]["poslanci"]) == 30, "menší pokles sa uloží"
assert cit("povoleny.json")["obdobia"]["10"]["poslanci"] == [], "povolený pokles sa uloží"
print("Strážca poklesu: OK")
