"""Dočasná sonda: stiahne zdroje o nemocniciach a čakacích lehotách, uloží raw/ (zmaže sa po použití)."""
import re, urllib.request, urllib.parse, pathlib, json, time
UA = {"User-Agent": "doplatkyliekov.sk (kontakt@doplatkyliekov.sk)"}
OUT = pathlib.Path("raw"); OUT.mkdir(exist_ok=True)
SEED = ["https://www.kdesaliecit.sk/", "https://kdesaliecit.sk/hodnotenie-nemocnic/", "https://www.ineko.sk/",
        "https://www.vszp.sk/poistenci/zdravotna-starostlivost/cakacie-listiny/", "https://www.vszp.sk/poistenci/",
        "https://www.dovera.sk/poistenec/", "https://www.dovera.sk/vyhladavanie?q=%C4%8Dakacie", "https://www.union.sk/",
        "https://ecakacielistiny.npz.sk/", "https://www.npz.sk/", "https://www.udzs-sk.sk/", "https://www.udzs-sk.sk/?s=%C4%8Dakacie",
        "https://www.health.gov.sk/odbornik/", "https://data.nczisk.sk/", "https://www.nczisk.sk/"]
log = []
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40) as r:
            b = r.read(); return r.status, r.headers.get("content-type", ""), b, r.geturl()
    except Exception as e:
        return getattr(e, "code", 0), "", str(e).encode(), u
seen = set()
def save(u, depth):
    if u in seen or len(seen) > 120: return
    seen.add(u)
    st, ct, b, fin = get(u)
    name = re.sub(r"[^a-z0-9]+", "_", u.lower())[:120]
    ext = ".html" if "html" in ct else ".pdf" if "pdf" in ct else ".xlsx" if "sheet" in ct or u.endswith(".xlsx") else ".bin"
    if st == 200: (OUT / (name + ext)).write_bytes(b[:6_000_000])
    log.append({"u": u, "st": st, "ct": ct, "len": len(b), "fin": fin, "err": b[:150].decode("utf-8", "replace") if st != 200 else ""})
    time.sleep(1)
    if st == 200 and "html" in ct and depth < 2:
        h = b.decode("utf-8", "replace")
        for href in set(re.findall(r'href="([^"#]+)"', h)):
            full = urllib.parse.urljoin(fin, href)
            if re.search(r"(?i)cakac|čakac|%C4%8Dakac|listin|nemocnic|hodnoten|rebri|planovan|xlsx|csv", full) and "javascript" not in full:
                save(full, depth + 1)
for u in SEED: save(u, 0)
(OUT / "log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1))
print(len(log), "adries")
