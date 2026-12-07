"""Dočasná sonda: tvar odkazu na detail zariadenia v e-VÚC (po použití sa zmaže)."""
import sys, re, urllib.request
sys.path.insert(0, "scripts")
import build_ambulancie as b
ok, h = b.okresy_url(f"{b.H}/bsk/zdravotnictvo/ambulantne-zdravotnicke-zariadenia.html?page_id=60142")
print("okresy", list(ok)[:2] if isinstance(ok, dict) else ok[:2])
first = (list(ok.values())[0] if isinstance(ok, dict) else ok[0])
r = b.rows(first if isinstance(first, str) else first[0])
for x in r[:4]: print("ROW", x["u"], x["n"])
u = r[0]["u"]; pid = b.pid(u)
def st(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "doplatkyliekov.sk data updater"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, resp.geturl(), ("maps.google" in body), len(body)
    except Exception as e:
        return str(e)[:80]
for c in [u, f"https://www.e-vuc.sk/index.php?page_id={pid}", f"https://www.e-vuc.sk/bsk/index.php?page_id={pid}",
          f"https://www.e-vuc.sk/bsk/?page_id={pid}", f"https://www.e-vuc.sk/bsk/zdravotnictvo/ambulantne-zdravotnicke-zariadenia.html?page_id={pid}",
          f"https://www.e-vuc.sk/bsk/zdravotnictvo/detail.html?page_id={pid}", f"https://www.e-vuc.sk/?page_id={pid}", f"https://www.e-vuc.sk/bsk/x.html?page_id={pid}",
          f"https://www.e-vuc.sk/bsk/zdravotnictvo/x.html?page_id={pid}", f"https://www.e-vuc.sk/index.html?page_id={pid}", f"https://www.e-vuc.sk/x.html?page_id={pid}"]:
    print("TRY", c, st(c))
nh = b.get(f"{b.H}/bsk/zdravotnictvo/ustavne-zdravotnicke-zariadenia.html")
print("NEM", re.findall(r'href="([^"]*page_id=\d+)"', nh)[:8])
