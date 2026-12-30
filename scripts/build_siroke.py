"""Rozloženie pre široké monitory: karty pod sebou sa od 1 360 px delia do dvoch stĺpcov, zoznamy a grafy využijú celú šírku.

rozdel() iba obalí susedné prvky (poradie v HTML sa nemení); do šírky, od ktorej platia pravidlá nižšie, majú obaly
`display: contents`, takže mobil a menší monitor vyzerajú ako predtým. Dlhý text drží najviac asi 78 znakov v riadku.
"""
import re

_TOK = re.compile(r"<!--.*?-->|<(script|style|svg)\b[^>]*>.*?</\1>|<(/?)([a-zA-Z][a-zA-Z0-9]*)\b((?:[^>\"']|\"[^\"]*\"|'[^']*')*)>", re.S)
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_CLS = re.compile(r'class="([^"]*)"')
CELA_SIRKA = ('class="na-c"', 'class="pz-o', 'oc-tw')  # nová ambulancia s mapou, letáky, očkovacie látky
SIROKY_ZOZNAM = 12  # od toľkoto riadkov ide karta cez celú šírku a zoznam v nej do stĺpcov


def _prvky(html):
    """Prvky najvyššej úrovne: [značka, triedy, začiatok, koniec]; None, ak značky nesedia (vtedy sa nič nemení)."""
    out, depth, cur = [], 0, None
    for m in _TOK.finditer(html):
        if m.group(1):
            if not depth:
                out.append([m.group(1), "", m.start(), m.end()])
            continue
        if not m.group(3):
            continue
        tag = m.group(3).lower()
        if tag in _VOID or m.group(4).endswith("/"):
            if not depth:
                out.append([tag, "", m.start(), m.end()])
        elif m.group(2):
            depth -= 1
            if depth < 0:
                return None
            if not depth:
                cur[3] = m.end()
                out.append(cur)
        else:
            if not depth:
                c = _CLS.search(m.group(4))
                cur = [tag, c.group(1) if c else "", m.start(), 0]
            depth += 1
    return None if depth else out


def _vyska(h):
    """Hrubý odhad výšky karty pri polovičnej šírke, len na vyváženie stĺpcov."""
    h = re.sub(r"<(details)\b(?![^>]*\bopen\b).*?</\1>", "<li>", h, flags=re.S)
    grafy = len(re.findall(r'class="chart|<canvas', h))
    text = len(re.sub(r"<[^>]+>", "", re.sub(r"<(svg|script|style)\b.*?</\1>", "", h, flags=re.S)))
    return 90 + text * .3 + 22 * len(re.findall(r"<(?:li|tr|input|select|button|h3|p)\b", h)) + 300 * grafy + (700 if 'pv-li' in h else 0)


def _karta(p, html):
    if p[0] not in ("section", "div"):
        return False
    c = p[1].split()
    if not ({"card", "faq-wrap", "alert"} & set(c)) or any(x in html[p[2]:p[3]] for x in CELA_SIRKA):
        return False
    return html.count("<li", p[2], p[3]) - html.count('class="chip', p[2], p[3]) <= SIROKY_ZOZNAM or "nm-nb" in html[p[2]:p[3]]


def _stlpce(html, el):
    """Dva stĺpce: karty 1..k vľavo, zvyšok vpravo; k podľa najvyrovnanejšej výšky."""
    v = [_vyska(html[p[2]:p[3]]) for p in el]
    k = min(range(1, len(el)), key=lambda i: abs(sum(v[:i]) - sum(v[i:])))
    a, b, c = el[0][2], el[k][2], el[-1][3]
    return f'<div class="st2"><div>{html[a:b]}</div><div>{html[b:c]}</div></div>'


def _clanok(html):
    """Článok: každý nadpis h2 so svojím textom je jeden blok, aby sa v stĺpcoch netrhal."""
    i = html.index(">") + 1
    j = html.rindex("</section>")
    casti = re.split(r"(?=<h2\b)", html[i:j])
    if len(casti) < 3:
        return html
    casti = [x for x in casti if x.strip()]
    return html[:i] + "".join(f'<div class="cl">{x}</div>' for x in casti) + html[j:]


def rozdel(html):
    el = _prvky(html)
    if not el:
        return html
    out, pos, i = [], 0, 0

    def daj(a, b, text):
        nonlocal pos
        out.append(html[pos:a])
        out.append(text)
        pos = b

    while i < len(el):
        p = el[i]
        c = p[1].split()
        if p[0] == "section" and ({"article", "prose"} & set(c)) and "card" not in c:
            daj(p[2], p[3], _clanok(html[p[2]:p[3]]))
            i += 1
            continue
        if p[0] == "details" and ({"zero-group", "kp-g"} & set(c)):
            j = i
            while j + 1 < len(el) and el[j + 1][0] == "details" and ({"zero-group", "kp-g"} & set(el[j + 1][1].split())):
                j += 1
            if j > i:
                daj(p[2], el[j][3], f'<div class="std">{html[p[2]:el[j][3]]}</div>')
            i = j + 1
            continue
        if _karta(p, html):
            j = i
            while j + 1 < len(el) and (_karta(el[j + 1], html) or (el[j + 1][0] == "p" and j + 2 < len(el) and _karta(el[j + 2], html))):
                j += 1
            if j > i:
                daj(p[2], el[j][3], _stlpce(html, el[i:j + 1]))
            i = j + 1
            continue
        i += 1
    out.append(html[pos:])
    return "".join(out)


CSS = """
.st2,.st2>div,.std,.cl{display:contents}
.std>*,.st2>div>*,.cl>*{min-width:0}
@media(min-width:1360px){
.wrap.wrap{max-width:min(2240px,calc(100% - 64px))!important}
.sec-hero.sec-hero:not(.sub){grid-template-columns:minmax(0,1fr) 420px;padding:34px 44px}
.sec-hero.sec-hero.sub{grid-template-columns:minmax(0,1fr) 340px;padding:28px 44px}
.sec-hero.sec-hero.has-custom{grid-template-columns:minmax(0,1fr) minmax(0,.7fr)}
.sec-hero:not(.sub) .sh-art:not(.custom){height:270px}
.sec-hero:not(.sub) .sh-art:not(.custom) img:nth-of-type(1){width:290px}.sec-hero:not(.sub) .sh-art:not(.custom) img:nth-of-type(2){width:200px;right:200px;top:104px}
.sec-hero.sub .sh-art:not(.custom){height:180px}
.sec-hero.sub .sh-art:not(.custom) img:nth-of-type(1){width:220px}.sec-hero.sub .sh-art:not(.custom) img:nth-of-type(2){width:145px;right:150px;top:80px}
.sec-hero .page-h1.page-h1{max-width:30ch}.sec-hero .page-sub.page-sub{max-width:78ch}
.sec-nav{flex-wrap:wrap}
main>p,main>.kp-p,.mapa-src{max-width:100ch}
.card li{max-width:110ch}.glist li,.nm-cards li,.vb-list li,.na-l li,.cols li{max-width:none}
main>.card>.plain{grid-template-columns:repeat(auto-fill,minmax(480px,1fr));column-gap:48px}
.kv-vs ul{columns:2;column-gap:64px}.kv-vs li{break-inside:avoid}
.telo-parts{grid-template-columns:repeat(auto-fill,minmax(360px,1fr))}
.atc-grid{display:block;columns:380px;column-gap:18px}.atc-grid>*{break-inside:avoid;margin-bottom:18px}
.vb-list{display:grid;grid-template-columns:repeat(auto-fill,minmax(560px,1fr));column-gap:48px}
.cheat{margin-inline:auto}
main>div:has(>.card+.card):not([class]){display:grid;grid-template-columns:repeat(auto-fit,minmax(520px,1fr));gap:24px;align-items:start}
.card>p,.card>.hint,.card li>p{max-width:82ch}
.glist{grid-template-columns:repeat(auto-fill,minmax(min(100%,440px),1fr))}
.zero-group .glist{column-gap:36px}
.cols{columns:auto 270px}
.std{display:grid;grid-template-columns:repeat(auto-fill,minmax(520px,1fr));grid-auto-flow:dense;gap:16px;align-items:start}
.std>details[open]{grid-column:1/-1}.std>details{margin:0!important}
.article.article,.prose.prose:not(.card){max-width:none}
.article:has(>.cl),.prose:not(.card):has(>.cl){display:block;columns:2;column-gap:64px}
.article>.cl,.prose>.cl{display:grid;gap:14px;break-inside:avoid;padding-bottom:30px}.article>.cl>h2,.prose>.cl>h2{margin-top:0}
.article:not(:has(>.cl))>*,.prose:not(.card):not(:has(>.cl))>*{max-width:72ch}
.article-list{grid-template-columns:repeat(auto-fill,minmax(480px,1fr))}
.notes{gap:24px 64px}
.chart{max-width:none}.chart text{font-size:9px}
}
@media(min-width:1360px){
.st2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:clamp(18px,1.4vw,28px);align-items:start}
.st2>div{display:grid;gap:clamp(18px,1.4vw,28px);min-width:0}.st2>div>*{margin:0!important;min-width:0}
.faq{grid-template-columns:repeat(2,minmax(0,1fr));align-items:start}.st2 .faq{grid-template-columns:minmax(0,1fr)}
}
@media(min-width:1360px){
.lk{grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:18px 48px}.mn-b{max-width:120px}
.lk-panel>.slip{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:repeat(5,auto) 1fr;column-gap:0;align-items:start}
.lk-panel>.slip>*{grid-column:2}.lk-panel>.slip>.prices{grid-column:1}.lk-panel>.slip>.verdict{grid-column:1;grid-row:2/span 5}
.lk-panel>.slip:not(:has(>.verdict)),.lk-panel>.slip:not(:has(>.prices)){display:block}
.lat-g.lat-g{display:block;columns:440px;column-gap:16px}.lat-g>li{break-inside:avoid;margin-bottom:16px}
.zm3{grid-template-columns:minmax(0,1.7fr) minmax(0,1fr)}.zm3:not(.bez) .zm3-sc,.zm3-l{height:clamp(620px,calc(100vh - 330px),900px)}
.kv{height:clamp(620px,calc(100vh - 320px),940px)}.kv-k{width:min(640px,40%);padding-left:64px}
.t3-stage{height:clamp(560px,calc(100svh - 170px),940px)}.t3-main{gap:32px}
.mapa.mapa.mapa{width:auto;margin-left:0}
}
@media screen and (min-width:1560px){
.card:has(>.na-c){display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);column-gap:44px;align-items:start}
.card:has(>.na-c)>*{grid-column:1}.card:has(>.na-c)>.na-l{grid-column:2;grid-row:1/span 9;max-height:min(900px,82vh);overflow-y:auto;padding-right:12px}
.oc-t,.oc-t tbody{display:block}.oc-t thead{position:absolute;clip-path:inset(50%)}.oc-t tbody{columns:2;column-gap:56px}
.oc-t tr{display:grid;grid-template-columns:minmax(0,1fr) 110px 110px;break-inside:avoid;border-bottom:1px solid var(--line)}.oc-t tr>*{border:0!important}
.oc-t td::before{display:block;font:500 12px/1.4 var(--font-body);color:var(--muted);content:"cena"}.oc-t td:last-child::before{content:"doplatok"}
.st2>div:has(>.card>.nm-boxes){position:sticky;top:96px}
main:has(>.poster){grid-template-columns:minmax(0,820px) minmax(0,1fr);align-items:start}main:has(>.poster)>*{grid-column:1/-1}main>.poster{grid-column:1}main:has(>.poster)>.flyers{grid-column:2;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,480px),1fr));gap:24px}
.cheat.cheat{max-width:none;width:100%}.ch-table{display:block;columns:2;column-gap:40px}.ch-table thead{display:none}.ch-table tbody{display:block;break-inside:avoid}
.ch-table tr{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.7fr)}.cheat .ch-table td:first-child{width:auto}.ch-cond th{grid-column:1/-1}
}
@media(min-width:2000px){
.zm3-li ul{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:28px;align-items:start}
.article:has(>.cl),.prose:not(.card):has(>.cl){columns:3}
}
"""
