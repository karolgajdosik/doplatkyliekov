"""Dočasná sonda: dlaždice ortofoto (po použití sa zmaže)."""
import urllib.request, time
for u in ["https://ofmozaika.tiles.freemap.sk/16/35882/22740.jpg", "https://ofmozaika.tiles.freemap.sk/17/72358/44888.jpg",
          "https://ofmozaika.tiles.freemap.sk/12/2242/1421.jpg",
          "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/16/22740/35882"]:
    t = time.time()
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://doplatkyliekov.sk/"}), timeout=30)
        b = r.read(); print("TILE", u, r.status, r.headers.get("Content-Type"), len(b), r.headers.get("Access-Control-Allow-Origin"), r.headers.get("Cache-Control"), f"{time.time()-t:.2f}s")
    except Exception as e:
        print("TILE", u, str(e)[:100])
