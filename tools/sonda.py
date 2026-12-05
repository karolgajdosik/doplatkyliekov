"""Dočasná sonda 2: formáty údajov o sieti nemocníc a ambulancií (zmaže sa po použití)."""
import re, urllib.request, urllib.parse, pathlib, json, time
UA = {"User-Agent": "doplatkyliekov.sk (kontakt@doplatkyliekov.sk)"}
OUT = pathlib.Path("raw"); OUT.mkdir(exist_ok=True)
SEED = [
 ("https://www.udzs-sk.sk/wp-content/uploads/2026/06/Vysledky_vyhodnotenia_stavu_VOS_VLD_2026.xlsx", 0),
 ("https://www.udzs-sk.sk/wp-content/uploads/2026/06/Vysledky_vyhodnotenia_stavu_VOS_VLDD_2026.xlsx", 0),
 ("https://www.udzs-sk.sk/wp-content/uploads/2026/06/Vysledky_vyhodnotenia_stavu_VOS_GYN_2026.xlsx", 0),
 ("https://www.udzs-sk.sk/wp-content/uploads/2026/06/Vysledky_vyhodnotenia_stavu_VOS_SAS_2026.xlsx", 0),
 ("https://www.udzs-sk.sk/urad/udaje-o-vyhodnoteni-sieti-poskytovatelov-ambulantnej-starostlivosti-podla-zakona-c-578-2004-z-z/", 1),
 ("https://www.udzs-sk.sk/blog/", 1),
 ("https://www.udzs-sk.sk/?s=%C4%8Dakaj%C3%BAcich", 1),
 ("https://www.kategorizacianemocnic.sk/sk/vyhladavac-osn", 1),
 ("https://www.kategorizacianemocnic.sk/sk/dokumenty", 2),
 ("https://www.kategorizacianemocnic.sk/sk/aktuality/zverejnenie-vyhodnotenia-siete-nemocnic-za-rok-2025", 1),
 ("https://www.health.gov.sk/odbornik/klasifikacie-katalogy-a-registre/siet-nemocnic/siet-nemocnic-rozhodnutia-mzsr-o-zoradeni-nemocnic/", 1),
 ("https://www.health.gov.sk/odbornik/klasifikacie-katalogy-a-registre/siet-nemocnic/", 1),
]
KEEP = re.compile(r"(?i)\.(xlsx|xls|csv|pdf|json)(\?|$)|vyhladavac|dokument|siet|siete|nemocnic|zoraden|vyhodnoten|cakaj|analyz|program|osn", re.I)
log, seen = [], set()
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60) as r:
            return r.status, r.headers.get("content-type", ""), r.read(), r.geturl()
    except Exception as e:
        return getattr(e, "code", 0), "", str(e).encode(), u
def save(u, depth):
    if u in seen or len(seen) > 160: return
    seen.add(u)
    st, ct, b, fin = get(u)
    name = re.sub(r"[^a-z0-9]+", "_", u.lower())[-110:]
    ext = ".html" if "html" in ct else ".pdf" if "pdf" in ct else ".json" if "json" in ct else ".xlsx" if ("sheet" in ct or u.lower().endswith(".xlsx")) else ".bin"
    if st == 200: (OUT / (name + ext)).write_bytes(b[:8_000_000])
    log.append({"u": u, "st": st, "ct": ct, "len": len(b), "err": b[:150].decode("utf-8", "replace") if st != 200 else ""})
    time.sleep(0.7)
    if st == 200 and "html" in ct and depth > 0:
        h = b.decode("utf-8", "replace")
        for href in set(re.findall(r'href="([^"#]+)"', h)):
            full = urllib.parse.urljoin(fin, href)
            if full.startswith("http") and KEEP.search(full) and not re.search(r"(?i)\.(woff2?|ico|png|jpg|svg|css)(\?|$)|mailto:|/en/|login|cookies|rss", full):
                if re.search(r"(?i)udzs|kategorizacianemocnic|health\.gov", full):
                    save(full, depth - 1)
for u, d in SEED: save(u, d)
(OUT / "log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1))
print(len(log))
