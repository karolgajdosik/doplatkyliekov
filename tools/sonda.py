"""Dočasná sonda: lekárne v registri e-VÚC (po použití sa zmaže)."""
import sys, re
sys.path.insert(0, "scripts")
import build_ambulancie as b
kraj, (amb_id, _) = "zsk", b.KRAJE["zsk"]
ok, h = b.okresy_url(f"{b.H}/{kraj}/zdravotnictvo/ambulantne-zdravotnicke-zariadenia.html?page_id={amb_id}")
mn = b.menu(h, kraj)
print("MENU", list(mn))
u = next((v for k, v in mn.items() if k.startswith("lekarne-a-vydajne")), None)
print("URL", u)
if u:
    ok2, h2 = b.okresy_url(u)
    print("OKRESY", ok2[:3])
    if ok2:
        r = b.rows(ok2[0][0])
        print("ROWS", len(r))
        for x in r[:5]: print("ROW", x)
        d = b.get(r[0]["u"])
        body = re.sub(r"\s+", " ", re.sub(r"<script.*?</script>|<style.*?</style>", "", d, flags=re.S))
        t = b.txt(body)
        for kw in ["Prevádzkovateľ", "Odborný", "Telefón", "Email", "Ordinačné", "Otváracie", "Pondelok", "Druh", "Kód", "IČO", "Web"]:
            j = t.find(kw)
            print("DET", kw, t[j:j + 300] if j >= 0 else "-")
