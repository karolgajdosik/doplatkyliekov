"""Dočasná sonda: WMTS ortofoto ZBGIS (po použití sa zmaže)."""
import re, urllib.request
def get(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "doplatkyliekov.sk (kontakt@doplatkyliekov.sk)"}), timeout=40)
        return r.status, r.headers.get("Content-Type"), r.read()
    except Exception as e:
        return str(e)[:100], None, b""
for svc in ["zbgis_ortofoto_wmts", "zbgis_ortofoto_wmts_sjtsk", "zbgis_ortofoto_wmts_3857"]:
    st, ct, b = get(f"https://zbgisws.skgeodesy.sk/{svc}/service.svc/get?request=GetCapabilities&service=WMTS")
    t = b.decode("utf-8", "replace")
    print("SVC", svc, st, ct, len(t))
    print(" LAYERS", re.findall(r"<ows:Identifier>([^<]+)</ows:Identifier>", t)[:12])
    print(" TMS", re.findall(r"<TileMatrixSet>([^<]+)</TileMatrixSet>", t)[:6], re.findall(r"SupportedCRS>([^<]+)<", t)[:4])
    print(" FMT", set(re.findall(r"<Format>([^<]+)</Format>", t)))
    print(" RES", re.findall(r'<ResourceURL[^>]+>', t)[:3])
    m = re.search(r"<TileMatrix>\s*<ows:Identifier>([^<]+)</ows:Identifier>\s*<ows:ScaleDenominator>([^<]+)", t)
    print(" TM0", m.groups() if m else None)
# skúšobná dlaždica (Bratislava z=14 x=8938 y=5679)
for u in ["https://zbgisws.skgeodesy.sk/zbgis_ortofoto_wmts/service.svc/get?layer=orto&style=default&tilematrixset=default028mm&Service=WMTS&Request=GetTile&Version=1.0.0&Format=image%2Fjpgpng&TileMatrix=14&TileCol=8938&TileRow=5679",
          "https://ofmozaika.tiles.freemap.sk/14/8938/5679.jpg"]:
    st, ct, b = get(u); print("TILE", u[:60], st, ct, len(b))
