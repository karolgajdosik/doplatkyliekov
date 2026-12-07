"""Dočasná sonda 2 (zmaže sa po použití)."""
import json, time, pathlib, urllib.request, urllib.parse
OUT = pathlib.Path("out"); OUT.mkdir(exist_ok=True)
UA = {"User-Agent": "doplatkyliekov.sk (kontakt@doplatkyliekov.sk)"}
def fetch(u, data=None, t=120):
    return urllib.request.urlopen(urllib.request.Request(u, data=data, headers=UA), timeout=t).read()
log = []
for y in (2025, 2024):
    for n in (f"/files/js/hodnotenie_sppac_{y}_uf8.js", f"/files/js/hodnotenie_sppac_{y}.js"):
        try:
            b = fetch("https://www.vszp.sk" + n); (OUT / n.split("/")[-1]).write_bytes(b); log.append(f"vszp {n} {len(b)}")
        except Exception as e: log.append(f"vszp {n} ERR {e}")
for ep in ["https://overpass.kumi.systems/api/interpreter", "https://overpass.private.coffee/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass-api.de/api/interpreter"]:
    q = '[out:json][timeout:100];area["ISO3166-2"="SK-KI"]->.a;(nwr["amenity"="hospital"](area.a););out center tags;'
    t0 = time.time()
    try:
        j = json.loads(fetch(ep, urllib.parse.urlencode({"data": q}).encode()))
        log.append(f"op {ep} {len(j['elements'])} {time.time()-t0:.0f}s"); (OUT / "op_ke.json").write_text(json.dumps(j, ensure_ascii=False)); break
    except Exception as e: log.append(f"op {ep} ERR {e}")
(OUT / "log.txt").write_text("\n".join(log)); print("\n".join(log))
