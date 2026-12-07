"""Dočasná sonda zdrojov pre nemocnice (zmaže sa po použití)."""
import json, re, sys, time, io, pathlib, urllib.request, urllib.parse
sys.path.insert(0, "scripts")
import build_ambulancie as b
OUT = pathlib.Path("out"); OUT.mkdir(exist_ok=True)
UA = {"User-Agent": "doplatkyliekov.sk (kontakt@doplatkyliekov.sk)"}
def fetch(u, data=None, t=90):
    r = urllib.request.Request(u, data=data, headers=UA)
    return urllib.request.urlopen(r, timeout=t).read()
def pdftext(raw):
    from pypdf import PdfReader
    return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages)
log = []
N = json.load(open("data/nemocnice.json"))
seen = set()
for m in N["siet"]["nemocnice"]:
    if m["kat"] in seen and m["n"] not in ("Univerzitná nemocnica Martin",): continue
    seen.add(m["kat"])
    try:
        t = pdftext(fetch(m["pdf"]))
        (OUT / f"pdf_{m['kat']}_{re.sub(r'\W+','_',m['n'])[:30]}.txt").write_text(t)
        log.append(f"pdf {m['n']} {len(t)}")
    except Exception as e: log.append(f"pdf {m['n']} ERR {e}")
for m in N["siet"]["nemocnice"]:
    if "Martin" in m["n"] or "Žilina" in m["n"]:
        try: (OUT / f"pdf_x_{re.sub(r'\W+','_',m['n'])[:30]}.txt").write_text(pdftext(fetch(m["pdf"])))
        except Exception as e: log.append(f"pdfx ERR {e}")
        break
# e-VÚC menu
try:
    kraj = "zsk"; amb_id = b.KRAJE[kraj][0]
    _, h = b.okresy_url(f"{b.H}/{kraj}/zdravotnictvo/ambulantne-zdravotnicke-zariadenia.html?page_id={amb_id}")
    mm = b.menu(h, kraj); (OUT / "evuc_menu.json").write_text(json.dumps(mm, ensure_ascii=False, indent=1))
    log.append(f"evuc menu {len(mm)}")
    raw = h if isinstance(h, str) else str(h)
    (OUT / "evuc_page.html").write_text(raw[:200000])
except Exception as e: log.append(f"evuc ERR {e}")
# Overpass
EP = "https://overpass-api.de/api/interpreter"
def op(q):
    t0 = time.time()
    try:
        j = json.loads(fetch(EP, urllib.parse.urlencode({"data": q}).encode(), 180)); return j, time.time() - t0
    except Exception as e: return {"err": str(e)}, time.time() - t0
q1 = '[out:json][timeout:120];area["ISO3166-2"="SK-KI"]->.a;(nwr["amenity"="hospital"](area.a););out center tags;'
j, t = op(q1); (OUT / "op_ke_hosp.json").write_text(json.dumps(j, ensure_ascii=False)[:300000]); log.append(f"op ke hosp {len(j.get('elements', []))} {t:.0f}s {j.get('err','')}")
q2 = '[out:json][timeout:120];area["ISO3166-1"="SK"][admin_level=2]->.a;(nwr["emergency"="ambulance_station"](area.a););out center tags;'
j, t = op(q2); (OUT / "op_zzs.json").write_text(json.dumps(j, ensure_ascii=False)[:400000]); log.append(f"op zzs {len(j.get('elements', []))} {t:.0f}s {j.get('err','')}")
q3 = '[out:json][timeout:120];(node(around:400,49.0705,18.9218)["highway"="bus_stop"];node(around:400,49.0705,18.9218)["railway"="tram_stop"];node(around:400,49.0705,18.9218)["public_transport"="platform"];nwr(around:400,49.0705,18.9218)["amenity"="parking"];);out center tags;'
j, t = op(q3); (OUT / "op_mhd.json").write_text(json.dumps(j, ensure_ascii=False)[:200000]); log.append(f"op mhd {len(j.get('elements', []))} {t:.0f}s {j.get('err','')}")
# slov-lex
try:
    t = pdftext(fetch("https://static.slov-lex.sk/pdf/SK/ZZ/2025/116/ZZ_2025_116_20250522.pdf")); (OUT / "zzs.txt").write_text(t); log.append(f"zzs pdf {len(t)}")
except Exception as e: log.append(f"zzs ERR {e}")
try:
    h = fetch("https://static.slov-lex.sk/static/SK/ZZ/2025/116/").decode("utf-8", "replace"); (OUT / "zzs_index.html").write_text(h[:100000]); log.append("zzs index ok")
except Exception as e: log.append(f"zzs index ERR {e}")
# VšZP
for u in ["https://www.vszp.sk/o-nas/informacie-media/tlacove-spravy/nemocnice-si-hodnoteni-polepsili-poistenci-najvacsej-zdravotnej-poistovne-boli-najviac-spokojni-poskytnutou-zdravotnou-sta.html"]:
    try:
        h = fetch(u).decode("utf-8", "replace")
        links = sorted(set(re.findall(r'href="([^"]*(?:spokojn|prieskum|hodnoten)[^"]*)"', h, re.I)))
        (OUT / "vszp_links.txt").write_text("\n".join(links)); log.append(f"vszp links {len(links)}")
        for l in links[:6]:
            ul = urllib.parse.urljoin(u, l)
            try:
                hh = fetch(ul).decode("utf-8", "replace"); (OUT / ("vszp_" + re.sub(r"\W+", "_", l)[-60:] + ".html")).write_text(hh[:300000])
            except Exception as e: log.append(f"vszp sub ERR {ul} {e}")
    except Exception as e: log.append(f"vszp ERR {e}")
(OUT / "log.txt").write_text("\n".join(log)); print("\n".join(log))
