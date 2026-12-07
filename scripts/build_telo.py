"""Stránka /telo/ – „3D telo“ (od 7. 12. 2026).

Zatiaľ rozcestník podľa časti tela nad údajmi, ktoré web už má (ochorenia, skupiny ATC, mapa lekárov, nemocnice).
Interaktívny 3D model sa bude dopĺňať postupne; obrázok je zatiaľ jednoduchá SVG postava s klikateľnými bodmi.
"""

# (id, názov, farba, bod na postave [x, y] vo viewBox 200×400, ochorenia [(slug, názov)], skupiny ATC [(kód, názov)], lekári)
CASTI = [
    ("hlava", "Hlava a nervy", "#b3a8ff", (100, 40),
     [("migrena", "Migréna"), ("epilepsia", "Epilepsia"), ("demencia", "Demencia"), ("parkinson", "Parkinsonova choroba"),
      ("depresia-uzkost", "Depresia a úzkosť"), ("spanok", "Spánok"), ("psychiatria", "Psychiatria")],
     [("n", "Nervový systém")], "neurológ, psychiater"),
    ("oci", "Oči", "#7cc4ff", (90, 34), [("glaukom", "Glaukóm")], [("s", "Zmyslové orgány")], "očný lekár"),
    ("srdce", "Srdce a cievy", "#ff6b8a", (112, 128),
     [("srdce", "Srdce"), ("vysoky-krvny-tlak", "Vysoký krvný tlak"), ("cholesterol", "Cholesterol"), ("riedenie-krvi", "Riedenie krvi")],
     [("c", "Srdce a cievy"), ("b", "Krv")], "kardiológ, internista"),
    ("pluca", "Pľúca a dýchanie", "#3df5b0", (86, 124), [("astma-chochp", "Astma a CHOCHP"), ("alergia", "Alergia")],
     [("r", "Dýchací systém")], "pneumológ, alergológ"),
    ("travenie", "Žalúdok a trávenie", "#ffb547", (100, 172), [("zaludok-reflux", "Žalúdok a reflux")], [("a", "Tráviaci trakt a metabolizmus")],
     "gastroenterológ"),
    ("metabolizmus", "Cukrovka a hormóny", "#ffd166", (100, 92), [("cukrovka", "Cukrovka"), ("stitna-zlaza", "Štítna žľaza"),
                                                                    ("pohlavne-hormony", "Pohlavné hormóny")],
     [("h", "Hormóny (okrem pohlavných)")], "diabetológ, endokrinológ"),
    ("mocove", "Obličky a močové cesty", "#5ec8c8", (100, 214), [("prostata-mocovy-mechur", "Prostata a močový mechúr")],
     [("g", "Močové a pohlavné orgány")], "urológ, nefrológ"),
    ("klby", "Kĺby, kosti a svaly", "#f59e6b", (76, 300), [("osteoporoza", "Osteoporóza"), ("dna", "Dna"), ("bolest-zapal", "Bolesť a zápal")],
     [("m", "Svaly, kĺby a kosti")], "ortopéd, reumatológ"),
    ("infekcie", "Infekcie a imunita", "#9be15d", (140, 200), [("antibiotika", "Antibiotiká")], [("j", "Lieky proti infekciám"), ("l", "Onkológia a imunita")],
     "infektológ, imunológ"),
]

CSS = """
.telo-wrap{display:grid;grid-template-columns:minmax(0,320px) minmax(0,1fr);gap:28px;align-items:start}
.telo-fig{position:sticky;top:96px;border-radius:22px;border:1px solid var(--line);background:radial-gradient(circle at 50% 40%,color-mix(in srgb,var(--violet,#8b7cff) 22%,transparent),transparent 70%);padding:16px;text-align:center}
.telo-fig svg{width:100%;max-width:220px;height:auto}
.telo-fig .bd{fill:none;stroke:var(--violet,#8b7cff);stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}
.telo-fig a circle{transition:r .15s}
.telo-fig a:hover circle,.telo-fig a:focus-visible circle{r:12}
.telo-fig a:focus-visible{outline:none}
.telo-fig a:focus-visible circle{stroke:var(--ink);stroke-width:3}
.telo-fig p{margin:8px 0 0;font-size:14px;color:var(--muted)}
.telo-parts{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px}
.telo-part{border:1px solid var(--line);border-radius:18px;padding:16px 18px;scroll-margin-top:100px;background:var(--surface)}
.telo-part:target{border-color:var(--c);box-shadow:0 0 0 2px var(--c)}
.telo-part h2{display:flex;align-items:center;gap:10px;margin:0 0 10px;font-size:20px}
.telo-part h2::before{content:"";width:12px;height:12px;border-radius:50%;background:var(--c);box-shadow:0 0 10px var(--c);flex:none}
.telo-part ul{list-style:none;margin:0 0 10px;padding:0;display:flex;flex-wrap:wrap;gap:6px}
.telo-part li a{display:inline-flex;min-height:36px;align-items:center;padding:4px 12px;border-radius:10px;border:1px solid var(--line);text-decoration:none;color:var(--ink);font-size:15px}
.telo-part li a:hover{border-color:var(--c);color:var(--ink)}
.telo-part .tp-l{font-size:12px;font-family:var(--font-mono);letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin:10px 0 6px}
.telo-part .tp-more{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:15px;margin-top:6px}
@media (max-width:760px){.telo-wrap{grid-template-columns:1fr}.telo-fig{position:static}.telo-fig svg{max-width:150px}}
"""


def build_telo(c):
    esc, page, write, crumbs, breadcrumb_ld, urls = c["esc"], c["page"], c["write"], c["crumbs"], c["breadcrumb_ld"], c["urls"]
    exists = c.get("exists", lambda p: True)
    dots, cards = "", ""
    for cid, name, col, (x, y), chor, atc, lek in CASTI:
        dots += (f'<a href="#{cid}" aria-label="{esc(name)}"><circle cx="{x}" cy="{y}" r="9" fill="{col}" fill-opacity=".45" stroke="{col}" stroke-width="2"/></a>')
        ch = "".join(f'<li><a href="/choroby/{s}/">{esc(t)}</a></li>' for s, t in chor if exists(f"/choroby/{s}/"))
        sk = "".join(f'<li><a href="/skupina/{k}/">{esc(t)}</a></li>' for k, t in atc if exists(f"/skupina/{k}/"))
        cards += f"""<section class="telo-part" id="{cid}" style="--c:{col}">
      <h2>{esc(name)}</h2>
      {f'<p class="tp-l">Ochorenia a lieky</p><ul>{ch}</ul>' if ch else ''}
      {f'<p class="tp-l">Skupiny liekov</p><ul>{sk}</ul>' if sk else ''}
      <p class="tp-l">Lekár a nemocnica</p>
      <p class="tp-more"><a href="/lekarne/?typ=lekari">{esc(lek[0].upper() + lek[1:])} na mape</a> <a href="/nemocnice/">Nemocnice a oddelenia</a></p>
    </section>"""
    fig = f"""<svg viewBox="0 0 200 400" role="img" aria-labelledby="telo-fig-t"><title id="telo-fig-t">Postava človeka s bodmi pre časti tela</title>
      <ellipse class="bd" cx="100" cy="42" rx="26" ry="32"/>
      <path class="bd" d="M86 72 80 92 46 104 34 190 40 250M114 72 120 92 154 104 166 190 160 250M68 100 64 210 70 232 82 390M132 100 136 210 130 232 118 390M100 232 98 390M70 232h60M80 92h40"/>
      <path class="bd" style="stroke-opacity:.25" d="M64 130h72M62 160h76M64 190h72M100 92v140"/>
      {dots}</svg>"""
    crumb_items = [("Domov", "/"), ("3D telo", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">3D telo · pripravujeme</p>
    <h1 class="page-h1">Lieky, lekári a nemocnice podľa časti tela</h1>
    <p class="page-sub">Vyberte časť tela a uvidíte ochorenia, lieky s doplatkami, lekárov na mape a nemocnice. Interaktívny 3D model postupne dopĺňame – zatiaľ funguje tento zjednodušený obrázok.</p>
  </section>
  <div class="telo-wrap">
    <div class="telo-fig">{fig}<p>Kliknite na bod alebo vyberte časť tela vpravo.</p></div>
    <div class="telo-parts">{cards}</div>
  </div>
  <p class="hint">Rozdelenie je orientačné a slúži na rýchle nájdenie informácií. Nenahrádza vyšetrenie ani radu lekára.</p>"""
    write("/telo/", page("3D telo – lieky, lekári a nemocnice podľa časti tela",
                         "Vyberte časť tela: ochorenia a lieky s doplatkami, skupiny liekov, lekári na mape a nemocnice. Interaktívny 3D model pripravujeme.",
                         "/telo/", body, breadcrumb_ld(crumb_items)))
    urls.append(("/telo/", "0.5"))
