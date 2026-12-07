"""Dočasná sonda 3 (zmaže sa po použití)."""
import json, re, sys, pathlib, urllib.request, urllib.parse, gzip
sys.path.insert(0, "scripts")
OUT = pathlib.Path("out"); OUT.mkdir(exist_ok=True)
UA = {"User-Agent": "doplatkyliekov.sk (kontakt@doplatkyliekov.sk)", "Accept-Encoding": "gzip"}
def fetch(u, t=60):
    r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=t); b = r.read()
    if r.headers.get("Content-Encoding") == "gzip": b = gzip.decompress(b)
    return b
log = []
def save(name, u):
    try:
        b = fetch(u); (OUT / name).write_bytes(b); log.append(f"{name} {len(b)} {u}"); return b.decode("utf-8", "replace")
    except Exception as e: log.append(f"{name} ERR {e} {u}"); return ""
h = save("vszp_cl.html", "https://www.vszp.sk/poistenci/zdravotna-starostlivost/cakacie-listiny/aktualny-zoznam-cakacich-listin.html")
for i, l in enumerate(sorted(set(re.findall(r'(?:src|href)="([^"]*(?:cakac|listin|\.js)[^"]*)"', h)))[:40]):
    log.append("  vszp link " + l)
h = save("dovera_cl.html", "https://www.dovera.sk/cakacie-listiny")
for l in sorted(set(re.findall(r'(?:src|href|data-[a-z-]+)="([^"]*(?:cakac|listin|api|json)[^"]*)"', h)))[:40]: log.append("  dovera link " + l)
h = save("union_cl.html", "https://www.union.sk/cakacie-listiny/")
for l in sorted(set(re.findall(r'(?:src|href)="([^"]*(?:cakac|listin|api|json|pdf|xlsx)[^"]*)"', h)))[:40]: log.append("  union link " + l)
for u in ["https://www.dovera.sk/sitemap.xml", "https://www.dovera.sk/sitemap_index.xml"]:
    s = save("dovera_sitemap.xml", u)
    if s:
        for l in re.findall(r"<loc>([^<]*(?:spokojn|rebricek|hodnoten|prieskum|nemocnic)[^<]*)</loc>", s)[:40]: log.append("  dovera sm " + l)
        for l in re.findall(r"<loc>([^<]*sitemap[^<]*)</loc>", s)[:20]: log.append("  dovera sub " + l)
        break
# e-VÚC detail nemocnice
import build_ambulancie as b
L = json.load(open("data/lekari.json"))
for r in L["nemocnice"][:200]:
    if r[4] == "všeobecná nemocnica" and "Martin" in r[2]:
        u = f"https://www.e-vuc.sk/zsk/zdravotnictvo/ustavne-zdravotnicke-zariadenia.html?page_id={r[7]}"
        try:
            hh = b.get(u) or ""; (OUT / "evuc_nem.html").write_text(hh); log.append(f"evuc nem {len(hh)} {u}")
            t = b.txt(re.sub(r"<script.*?</script>|<style.*?</style>", " ", hh, flags=re.S)); (OUT / "evuc_nem.txt").write_text(t)
        except Exception as e: log.append(f"evuc ERR {e}")
        break
(OUT / "log.txt").write_text("\n".join(log)); print("\n".join(log))
