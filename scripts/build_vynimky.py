"""Stránka /liek-na-vynimku/: keď poisťovňa liek bežne nehradí – úhrada na výnimku (§ 88, od 1. 1. 2027 §§ 88a – 88e
zákona č. 363/2011 Z. z. v znení zákona č. 258/2026 Z. z.).

Údaje sú ručne overené (VYNIMKY nižšie, s dátumom a zdrojmi):
- ÚDZS, Správa o stave vykonávania verejného zdravotného poistenia za rok 2025 (vestník 12/2026, kap. 3.2): žiadosti podľa
  poisťovní a druhov výnimky,
- VšZP, štvrťročné štatistické údaje k výnimkám (zverejnené 15. 10. 2026, obdobie 07 – 09/2026): schválené, neschválené
  a dôvody zamietnutia,
- verejný ochranca práv (29. 10. 2026) k zákonu č. 258/2026 Z. z.: lehota 15 pracovných dní, rozhodnutie aj pacientovi,
  súdny prieskum, podnet na ÚDZS.
Pri novej štvrťročnej štatistike VšZP stačí aktualizovať VSZP_Q.
"""

VYNIMKY = {
    "overene": "13. 12. 2026",
    "udzs_rok": 2025,
    "udzs_spolu": (15511, 86.0),           # žiadostí, mil. € požadovaných
    "udzs_poistovne": [("VšZP", 10662, 91, 52.6), ("Dôvera", 3811, 88, 25.7), ("Union", 1038, 90, 7.7)],  # žiadostí, % schválených, mil. € požadovaných
    "udzs_druhy": [("Liek s indikačným alebo preskripčným obmedzením, ktoré pacient nespĺňa", 6902, 87),
                   ("Registrovaný liek v inej indikácii, než pre akú je schválený", 4369, 94),
                   ("Registrovaný liek, ktorý nie je v zozname kategorizovaných liekov", 3812, 90),
                   ("Liek, ktorý na Slovensku nie je registrovaný", 428, 90)],
    "udzs_zdroj": "https://www.udzs-sk.sk/wp-content/uploads/2026/08/Vestnik-12_Sprava-o-stave-vykonavania-verejneho-zdravotneho-poistenia-za-rok-2025.pdf",
    "vszp_q": {"obdobie": "júl – september 2026", "schvalene": 2635, "neschvalene": 240,
               "dovody": [(81, "Poisťovňa by prekročila sumu určenú na lieky (finančná udržateľnosť)"),
                          (75, "Neboli vyčerpané hradené lieky a postupy"),
                          (65, "Liek v štúdiách nepreukázal zlepšenie aspoň o 30 % oproti hradenej liečbe"),
                          (9, "Prekročené množstvo balení zo zmluvy s výrobcom"),
                          (4, "Liek nemožno podľa zákona zaradiť do kategorizácie"),
                          (3, "Liek nie je hradený aspoň v troch štátoch EÚ"),
                          (2, "Indikácia už bola v kategorizácii zamietnutá"),
                          (1, "Nepreukázaná účinnosť doterajšej liečby")],
               "balenia": 131369,
               "zdroj": "https://www.vszp.sk/files/poskytovatelia/zdravotna-starostlivost/zoznam-liekov/zoznam-liekov-ktore-hradi-vszp-nad-ramec-kategorizacie/statisticke-udaje-k-vynimkam-lieky-zdravotnicke-pomocky-dieteticke-potraviny-zverejnene-15-10-2026.pdf"},
    "kriteria": [("VšZP: kritériá posudzovania 2026", "https://www.vszp.sk/files/poskytovatelia/zdravotna-starostlivost/zoznam-liekov/zoznam-liekov-ktore-hradi-vszp-nad-ramec-kategorizacie/vszp-kriteria_posudzovania_2026.pdf"),
                 ("Dôvera: kritériá pre schvaľovanie výnimiek", "https://www.dovera.sk/lekar/tema-schvalovanie-a-navrhy-na-zdravotnu-starostlivost/kriteria-pre-schvalovanie-vynimiek-na-uhradu-lieku-zdravotnickej-pomocky-alebo-dietetickej-potraviny")],
    "vop": "https://vop.gov.sk/dnes-som-vzal-spat-svoj-navrh-ustavnemu-sudu-slovenskej-republiky-vo-veci-liekov-na-vynimku-novela-ucinna-od-1-januara-2027-zohladnuje-mnou-napadnute-vyhrady/",
    "zakon": "https://www.slov-lex.sk/ezbierky/pravne-predpisy/SK/ZZ/2026/258/",
}


def _f(v):
    return f"{v:,}".replace(",", " ")


def build_vynimky(c):
    esc, page, write, crumbs, breadcrumb_ld, urls = c["esc"], c["page"], c["write"], c["crumbs"], c["breadcrumb_ld"], c["urls"]
    V = VYNIMKY
    Q = V["vszp_q"]
    n, mil = V["udzs_spolu"]
    mx = max(x[1] for x in V["udzs_druhy"])
    druhy = "".join(f'<tr><th scope="row">{esc(a)}<span class="kp-bar" style="--p:{round(100 * b / mx)}%"><i></i></span></th>'
                    f'<td class="mono">{_f(b)}</td><td class="mono">{p} %</td></tr>' for a, b, p in V["udzs_druhy"])
    poist = "".join(f'<tr><th scope="row">{esc(a)}</th><td class="mono">{_f(b)}</td><td class="mono">{p} %</td>'
                    f'<td class="mono">{str(m).replace(".", ",")} mil. €</td></tr>' for a, b, p, m in V["udzs_poistovne"])
    mxd = max(x[0] for x in Q["dovody"])
    dov = "".join(f'<tr><th scope="row">{esc(t)}<span class="kp-bar m" style="--p:{round(100 * k / mxd)}%"><i></i></span></th><td class="mono">{k}</td></tr>'
                  for k, t in Q["dovody"])
    pct_ok = round(100 * Q["schvalene"] / (Q["schvalene"] + Q["neschvalene"]))
    krit = "".join(f'<li><a href="{esc(u)}" rel="nofollow">{esc(t)}</a></li>' for t, u in V["kriteria"])
    crumb_items = [("Domov", "/"), ("Liek na výnimku", None)]
    body = f"""{crumbs(crumb_items)}
  <section class="intro">
    <p class="eyebrow">Keď poisťovňa liek bežne nehradí</p>
    <h1 class="page-h1">Liek na výnimku: ako ho získať</h1>
    <p class="page-sub">Ak potrebujete liek, ktorý nie je v zozname hradených liekov alebo nespĺňate jeho podmienky, lekár môže požiadať poisťovňu o úhradu na výnimku. Od 1. januára 2027 platia nové pravidlá.</p>
    <!--art--><div class="kp-hero"><div class="kp-big"><b>{_f(n)}</b><span>žiadostí za rok {V["udzs_rok"]}</span></div><div class="kp-big s"><b>~90 %</b><span>schválených</span></div><div class="kp-big s"><b>15</b><span>pracovných dní na rozhodnutie od 2027</span></div></div><!--/art-->
  </section>
  <section class="card kp-key">
    <h2>To najdôležitejšie</h2>
    <p><strong>O výnimku nežiadate vy, ale váš lekár</strong> (ošetrujúci špecialista) na tlačive vašej poisťovne. Poisťovňa ju schváli, len ak hradené lieky nepomohli alebo pre vás nie sú vhodné. Výnimka platí na určené obdobie, potom ju lekár musí obnoviť.</p>
  </section>
  <section class="card">
    <h2>Kedy sa o výnimku žiada</h2>
    <table class="kp-t"><caption>Žiadosti v roku {V["udzs_rok"]} podľa druhu (všetky poisťovne)</caption>
      <thead><tr><th scope="col">Situácia</th><th scope="col">Žiadostí</th><th scope="col">Schválených</th></tr></thead><tbody>{druhy}</tbody></table>
    <p class="hint">Najčastejšie ide o liek, ktorý je v zozname hradených liekov, ale s obmedzením (napríklad len pre určitú diagnózu, štádium choroby alebo len od určitého špecialistu), a pacient obmedzenie nespĺňa. Indikačné obmedzenie konkrétneho lieku nájdete na jeho stránke vo <a href="/">vyhľadávači</a>.</p>
  </section>
  <section class="card">
    <h2>Čo sa mení od 1. januára 2027</h2>
    <ul class="kp-how">
      <li><strong>Právny nárok:</strong> ak sú splnené kritériá stanovené zákonom, poisťovňa musí liek uhradiť. Kritériá sú rovnaké pre všetky poisťovne a poisťovňa nesmie žiadať doklady nad rámec zákona.</li>
      <li><strong>Lehota 15 pracovných dní</strong> od doručenia úplnej žiadosti.</li>
      <li><strong>Rozhodnutie dostanete aj vy</strong>, nielen lekár. Musí obsahovať odôvodnenie a poučenie, ako sa brániť.</li>
      <li><strong>Ak poisťovňa nevyhovie</strong>, rozhodnutie môže preskúmať správny súd. Môžete podať aj podnet na Úrad pre dohľad nad zdravotnou starostlivosťou (ÚDZS). Úrad rozhodnutie poisťovne sám nezmení.</li>
      <li><strong>Pokračovanie liečby:</strong> ak vám liečba pomáha, poisťovňa ju nesmie ukončiť len pre nedostatok peňazí. Schválenia vydané do konca roka 2026 platia na schválené obdobie.</li>
    </ul>
    <p class="hint">Zdroj: <a href="{esc(V["zakon"])}" rel="nofollow">zákon č. 258/2026 Z. z.</a>, ktorým sa mení zákon č. 363/2011 Z. z. (nové §§ 88a až 88e); zhrnutie <a href="{esc(V["vop"])}" rel="nofollow">verejného ochrancu práv z 29. 10. 2026</a>.</p>
  </section>
  <section class="card">
    <h2>Ako postupovať</h2>
    <ol class="kp-how">
      <li><strong>Opýtajte sa lekára</strong>, či existuje hradená alternatíva a či ste ju už vyskúšali. Bez toho poisťovne výnimku väčšinou zamietnu.</li>
      <li><strong>Lekár podá žiadosť</strong> na tlačive poisťovne (elektronicky alebo poštou) s vašou diagnózou, doterajšou liečbou a zdôvodnením.</li>
      <li><strong>Poisťovňa rozhodne</strong> a pošle rozhodnutie lekárovi aj vám. Pri schválení vám lekár predpíše liek a v lekárni ho dostanete ako hradený.</li>
      <li><strong>Pri zamietnutí</strong> si prečítajte dôvod. Často stačí doplniť chýbajúce vyšetrenie alebo doklad o predchádzajúcej liečbe a podať novú žiadosť.</li>
    </ol>
  </section>
  <section class="card">
    <h2>Ako rozhodujú poisťovne</h2>
    <table class="kp-t"><caption>Rok {V["udzs_rok"]}</caption>
      <thead><tr><th scope="col">Poisťovňa</th><th scope="col">Žiadostí</th><th scope="col">Schválených</th><th scope="col">Požadovaná suma</th></tr></thead><tbody>{poist}</tbody></table>
    <p>VšZP v období {esc(Q["obdobie"])} schválila <strong>{_f(Q["schvalene"])}</strong> žiadostí o lieky a zamietla <strong>{_f(Q["neschvalene"])}</strong> ({pct_ok} % schválených). Najčastejšie dôvody zamietnutia:</p>
    <table class="kp-t"><thead><tr><th scope="col">Dôvod</th><th scope="col">Žiadostí</th></tr></thead><tbody>{dov}</tbody></table>
    <p class="hint">Zdroje: <a href="{esc(V["udzs_zdroj"])}" rel="nofollow">ÚDZS, Správa o stave vykonávania verejného zdravotného poistenia za rok {V["udzs_rok"]}</a> (kap. 3.2); <a href="{esc(Q["zdroj"])}" rel="nofollow">VšZP, štatistické údaje k výnimkám ({esc(Q["obdobie"])})</a>. Jedna žiadosť môže byť zamietnutá z viacerých dôvodov.</p>
  </section>
  <section class="card">
    <h2>Kritériá a tlačivá poisťovní</h2>
    <ul class="plain kp-links">{krit}
      <li><a href="/vyhody-poistovni/">Výhody poisťovní</a> <small>príspevky na doplatky</small></li>
      <li><a href="/ochranny-limit/">Ochranný limit</a> <small>vrátenie doplatkov za lieky</small></li>
    </ul>
    <p class="hint">Údaje overené {V["overene"]}. Informácie na tejto stránke nenahrádzajú radu lekára ani poisťovne.</p>
  </section>
  <style>
  .kp-how{{padding-left:1.1em;display:grid;gap:8px}}
  .kp-key{{border-left:4px solid var(--accent)}}
  .kp-t{{width:100%;border-collapse:collapse;margin:14px 0}}
  .kp-t caption{{text-align:left;font-weight:600;padding-bottom:8px}}
  .kp-t th,.kp-t td{{text-align:left;padding:10px 6px;border-top:1px solid var(--line)}}
  .kp-t td{{text-align:right;white-space:nowrap}}
  .kp-t thead th{{font-size:16px;color:var(--muted);font-weight:500}}
  .kp-t thead th:not(:first-child){{text-align:right}}
  .kp-t th[scope=row]{{font-weight:500}}
  .kp-bar{{display:block;height:6px;border-radius:99px;background:color-mix(in srgb,var(--ink) 8%,transparent);margin-top:6px;overflow:hidden}}
  .kp-bar i{{display:block;height:100%;width:var(--p);border-radius:inherit;background:linear-gradient(90deg,#38bdf8,#818cf8)}}
  .kp-bar.m i{{background:linear-gradient(90deg,var(--save),#f87171)}}
  .kp-links li{{padding:6px 0}} .kp-links small{{color:var(--muted);margin-left:6px}}
  </style>"""
    faq = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": "Kto žiada o liek na výnimku?",
         "acceptedAnswer": {"@type": "Answer", "text": "Žiadosť podáva ošetrujúci lekár na tlačive zdravotnej poisťovne pacienta. Pacient sám žiadosť nepodáva."}},
        {"@type": "Question", "name": "Dokedy musí poisťovňa rozhodnúť o lieku na výnimku?",
         "acceptedAnswer": {"@type": "Answer", "text": "Od 1. januára 2027 do 15 pracovných dní od doručenia úplnej žiadosti (zákon č. 258/2026 Z. z.). Rozhodnutie dostane lekár aj pacient."}},
        {"@type": "Question", "name": "Čo robiť, keď poisťovňa výnimku zamietne?",
         "acceptedAnswer": {"@type": "Answer", "text": "Prečítajte si dôvod zamietnutia a poraďte sa s lekárom; často stačí doplniť vyšetrenie a podať novú žiadosť. Rozhodnutie môže preskúmať správny súd a podnet možno podať aj na Úrad pre dohľad nad zdravotnou starostlivosťou."}},
    ]}
    write("/liek-na-vynimku/", page("Liek na výnimku – ako ho získať a čo sa mení od 2027",
                                    f"Keď poisťovňa liek bežne nehradí, lekár môže žiadať o výnimku. Za rok {V['udzs_rok']} poisťovne posúdili {_f(n)} žiadostí, asi 90 % schválili. Od 2027 lehota 15 pracovných dní a právny nárok.",
                                    "/liek-na-vynimku/", body, [breadcrumb_ld(crumb_items), faq]))
    urls.append(("/liek-na-vynimku/", "0.6"))
    return 1
