/* 3D telo: režimy, panel a výber časti tela. 3D hologram (telo3d.js, three.js) sa načíta až keď je
   stránka pripravená a prehliadač vie WebGL; inak zostáva SVG postava. Údaje sú v #t3-data. */
(function () {
  'use strict';
  var root = document.getElementById('t3'), dataEl = document.getElementById('t3-data');
  if (!root || !dataEl) return;
  var D; try { D = JSON.parse(dataEl.textContent); } catch (e) { return; }
  root.classList.remove('nojs');
  var parts = D.parts, P = {};
  parts.forEach(function (p) { P[p.id] = p; });
  var panel = document.getElementById('t3-panel'), chipsEl = document.getElementById('t3-chips'), spotsEl = document.getElementById('t3-spots');
  var hud = document.getElementById('t3-hud'), legend = document.getElementById('t3-legend'), host = document.getElementById('t3-host');
  var goBtn = document.getElementById('t3-go');
  goBtn.addEventListener('click', function () { panel.scrollIntoView({ block: 'start', behavior: reduced() ? 'auto' : 'smooth' }); });
  var tabs = [].slice.call(root.querySelectorAll('[role="tab"]'));
  var state = { mode: 'vseob', sel: null, hover: null }, scene = null, my = null, myLoading = false;

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function eur(n) { return n == null ? '–' : n.toLocaleString('sk-SK', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' €'; }
  function slugify(t, n) { return String(t || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, n || 60).replace(/-+$/, ''); }
  function slugOf(name, kod) { return slugify(name) + '-' + slugify(kod); }
  function reduced() { return document.documentElement.getAttribute('data-motion') === 'off' || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches); }

  /* ATC → časť tela (najdlhší prefix vyhráva: A10 → hormóny, ostatné A → trávenie) */
  var PREF = [];
  parts.forEach(function (p) { (p.pref || []).forEach(function (x) { PREF.push([x, p.id]); }); });
  PREF.sort(function (a, b) { return b[0].length - a[0].length; });
  function partOf(atc) { for (var i = 0; i < PREF.length; i++) if (atc.indexOf(PREF[i][0]) === 0) return PREF[i][1]; return null; }

  /* farba teplotnej mapy podľa podielu balení s doplatkom */
  var HEAT = [[30, [139, 124, 255]], [60, [255, 181, 71]], [75, [255, 138, 61]], [90, [255, 77, 77]]];
  function heat(p) {
    if (p <= HEAT[0][0]) return rgb(HEAT[0][1]);
    for (var i = 1; i < HEAT.length; i++) if (p <= HEAT[i][0]) {
      var a = HEAT[i - 1], b = HEAT[i], t = (p - a[0]) / (b[0] - a[0]);
      return rgb([0, 1, 2].map(function (k) { return Math.round(a[1][k] + (b[1][k] - a[1][k]) * t); }));
    }
    return rgb(HEAT[HEAT.length - 1][1]);
  }
  function rgb(c) { return '#' + c.map(function (x) { return ('0' + x.toString(16)).slice(-2); }).join(''); }

  /* čipy a značky */
  var chips = {}, spots = {};
  parts.forEach(function (p) {
    var b = document.createElement('button'); b.type = 'button'; b.style.setProperty('--c', p.c); b.textContent = p.n;
    b.setAttribute('aria-pressed', 'false');
    b.addEventListener('click', function () { select(state.sel === p.id && state.mode === 'vseob' ? null : p.id, true); });
    chipsEl.append(b); chips[p.id] = b;
    var s = document.createElement('span'); s.className = 't3-spot'; s.style.setProperty('--c', p.c);
    s.innerHTML = '<i></i><b></b>';
    s.addEventListener('click', function () { select(p.id, true); });
    s.addEventListener('mouseenter', function () { setHover(p.id); });
    s.addEventListener('mouseleave', function () { setHover(null); });
    spotsEl.append(s); spots[p.id] = s;
  });

  /* záložný SVG obrázok: body vyberú časť tela */
  [].forEach.call(root.querySelectorAll('.t3-fallback [data-part]'), function (a) {
    a.addEventListener('click', function (e) { e.preventDefault(); select(a.getAttribute('data-part'), true); });
  });

  tabs.forEach(function (t, i) {
    t.addEventListener('click', function () { setMode(t.getAttribute('data-mode'), true); });
    t.addEventListener('keydown', function (e) {
      var k = e.key, j = k === 'ArrowRight' ? i + 1 : k === 'ArrowLeft' ? i - 1 : k === 'Home' ? 0 : k === 'End' ? tabs.length - 1 : -1;
      if (j < 0) return; e.preventDefault(); j = (j + tabs.length) % tabs.length; tabs[j].focus(); setMode(tabs[j].getAttribute('data-mode'), true);
    });
  });
  [].forEach.call(root.querySelectorAll('.t3-ctrl button'), function (b) {
    b.addEventListener('click', function () {
      if (!scene) return;
      var a = b.getAttribute('data-act');
      if (a === 'l') scene.rotate(1); else if (a === 'r') scene.rotate(-1);
      else if (a === 'p') scene.zoom(0.78); else if (a === 'm') scene.zoom(1.28);
      else { state.sel = null; render(); scene.reset(); }
    });
  });

  function setMode(m, user) {
    if (m === state.mode) return;
    state.mode = m;
    if (m === 'moje') loadMy();
    if (user) hash();
    render();
  }
  function select(id, user) {
    state.sel = id && P[id] ? id : null;
    if (state.sel) state.mode = 'vseob';
    if (user) hash();
    render();
  }
  function setHover(id) { if (state.hover === id) return; state.hover = id; paintSpots(); }
  function hash() {
    var h = state.mode === 'moje' ? '#moje' : state.mode === 'dopl' ? '#doplatky' : state.sel ? '#' + state.sel : '';
    try { history.replaceState(null, '', location.pathname + location.search + h); } catch (e) { /* nič */ }
  }

  /* úrovne svietenia orgánov podľa režimu */
  function levels() {
    var L = {}, skin = 0;
    parts.forEach(function (p) {
      var k, c = p.c;
      if (state.mode === 'dopl') { var s = p.st || { p: 0 }; c = heat(s.p); k = 0.18 + 0.82 * Math.max(0, (s.p - 25) / 70); }
      else if (state.mode === 'moje') { k = my && my.by[p.id] ? 1 : 0.06; }
      else k = state.sel ? (p.id === state.sel ? 1 : 0.16) : 0.55;
      L[p.id] = { c: c, k: k };
      if (p.skin && L[p.id].k > 0.9) skin = state.mode === 'vseob' ? 1 : 0.6;
    });
    return { L: L, skin: skin };
  }

  function paintSpots() {
    parts.forEach(function (p) {
      var s = spots[p.id], lab = '', on = false, dim = false;
      if (state.mode === 'dopl') { lab = p.st ? p.st.p + ' %' : ''; on = true; s.style.setProperty('--c', heat(p.st ? p.st.p : 0)); }
      else {
        s.style.setProperty('--c', p.c);
        if (state.mode === 'moje') { var n = my && my.by[p.id]; lab = n ? p.s + ' · ' + n : p.s; on = !!n; dim = !n && !!my; }
        else { lab = p.s; on = p.id === state.sel; dim = !!state.sel && !on; }
      }
      s.querySelector('b').textContent = lab;
      s.classList.toggle('lab', on || p.id === state.hover);
      s.classList.toggle('sel', state.mode === 'vseob' && p.id === state.sel);
      s.classList.toggle('dim', dim && p.id !== state.hover);
    });
  }

  function render() {
    tabs.forEach(function (t) {
      var on = t.getAttribute('data-mode') === state.mode;
      t.setAttribute('aria-selected', on ? 'true' : 'false'); t.tabIndex = on ? 0 : -1;
      if (on) panel.setAttribute('aria-labelledby', t.id);
    });
    parts.forEach(function (p) { chips[p.id].setAttribute('aria-pressed', state.mode === 'vseob' && p.id === state.sel ? 'true' : 'false'); });
    legend.hidden = state.mode !== 'dopl';
    goBtn.hidden = !(state.mode === 'vseob' && state.sel);
    if (state.sel) { goBtn.textContent = P[state.sel].n + ' – podrobnosti'; goBtn.style.setProperty('--c', P[state.sel].c); }
    hud.textContent = state.mode === 'dopl' ? 'Teplota = podiel balení s doplatkom' : state.mode === 'moje' ? 'Svieti = vaše lieky' : state.sel ? 'Vybrané: ' + P[state.sel].s : 'Hologram · potiahnite = otočiť';
    panel.style.setProperty('--c', state.sel ? P[state.sel].c : '');
    panel.innerHTML = state.mode === 'dopl' ? panelDopl() : state.mode === 'moje' ? panelMoje() : panelPart();
    paintSpots();
    if (scene) { var l = levels(); scene.setLevels(l.L, state.mode === 'vseob' ? state.sel : null, l.skin); }
  }

  function links(list, cls) {
    return '<div class="t3-links">' + list.map(function (x) { return '<a' + (cls ? ' class="' + cls + '"' : '') + ' href="' + esc(x[1]) + '">' + esc(x[0]) + '</a>'; }).join('') + '</div>';
  }
  function panelPart() {
    var p = P[state.sel];
    if (!p) {
      return '<h2>Vyberte časť tela</h2><p class="t3-mut">Ťuknite na svietiaci bod na tele alebo vyberte časť tela vyššie. Ukážeme ochorenia, lieky bez doplatku, lekárov na mape a lekárne.</p>' +
        '<ol class="t3-flow"><li><div><p class="t3-l">Moje lieky</p><p>Prepnite na <b>Moje lieky</b> a na tele sa rozsvieti, čo liečite, aj koľko môžete ušetriť lacnejšou náhradou.</p></div></li>' +
        '<li><div><p class="t3-l">Doplatky na Slovensku</p><p>Teplotná mapa ukáže, pri ktorých častiach tela má doplatok najviac balení liekov.</p></div></li></ol>';
    }
    var s = p.st, h = '<h2><span class="d"></span>' + esc(p.n) + '</h2>';
    if (s && s.n) h += '<div class="t3-st"><div><b class="am">' + s.p + ' %</b><span>balení má doplatok (medián ' + eur(s.m) + ')</span></div><div><b class="mi">' + s.f + ' z ' + s.g + '</b><span>skupín má liek bez doplatku</span></div></div>';
    h += '<ol class="t3-flow">';
    if (p.ch.length) h += '<li><div><p class="t3-l">Ťažkosti a ochorenia</p>' + links(p.ch.map(function (x) { return [x[1], x[0]]; })) + '</div></li>';
    h += '<li><div><p class="t3-l">Lieky a doplatky</p>' + links(p.atc.map(function (x) { return [x[1], x[0]]; }).concat([['Lieky bez doplatku', '/bez-doplatku/']])) + '</div></li>';
    h += '<li><div><p class="t3-l">Lekár na mape</p>' + links(p.lek.map(function (x) { return [x[0], x[1]]; })) + '</div></li>';
    h += '<li><div><p class="t3-l">Lekáreň a nemocnica</p>' + links([['Lekárne na mape', '/lekarne/'], ['Pohotovostné lekárne', '/lekarne/?sluzba=1'], ['Nemocnice', '/nemocnice/']]) + '</div></li>';
    return h + '</ol>';
  }
  function panelDopl() {
    var rows = parts.filter(function (p) { return p.st && p.st.n; }).sort(function (a, b) { return b.st.p - a.st.p || b.st.m - a.st.m; });
    var topM = rows.slice().sort(function (a, b) { return b.st.m - a.st.m; })[0];
    var h = '<h2>Kde Slováci doplácajú najviac</h2><p class="t3-mut">Podiel balení liekov s doplatkom podľa časti tela' + (D.platnost ? ' · zoznam MZ SR od ' + esc(D.platnost) : '') + '. Vpravo medián doplatku. Ťuknutím otvoríte časť tela.</p><ol class="t3-rank">';
    rows.forEach(function (p) {
      h += '<li><button type="button" data-sel="' + p.id + '" style="--h:' + heat(p.st.p) + '"><span>' + esc(p.n) + '</span><span class="bar"><i style="width:' + p.st.p + '%"></i></span><span class="n">' + p.st.p + ' %</span><span class="m">' + eur(p.st.m) + '</span></button></li>';
    });
    h += '</ol>';
    if (topM) h += '<p class="t3-mut">Najvyšší medián doplatku má časť <b>' + esc(topM.n) + '</b>: ' + eur(topM.st.m) + ' za balenie (doplatok má ' + topM.st.p + ' % balení).</p>';
    return h;
  }
  function panelMoje() {
    var h = '<h2>Moje lieky na tele</h2>';
    if (!window.Moje) return h + '<p class="t3-mut">Moje lieky sa nepodarilo načítať.</p>';
    if (!my) return h + '<p class="t3-mut">Načítavam vaše lieky…</p>';
    if (!my.rows.length) {
      return h + '<p class="t3-mut">Zatiaľ nemáte uložený žiadny liek. Vyhľadajte liek, ktorý užívate, a na jeho stránke kliknite na <b>Pridať do Mojich liekov</b>. Potom sa tu rozsvieti, čo liečite, a uvidíte, koľko môžete ušetriť.</p><a class="t3-cta" href="/">Vyhľadať liek</a>';
    }
    h += '<p class="t3-mut">Z vášho zoznamu v tomto prehliadači. Nikam sa neodosiela.</p>';
    if (my.known) h += '<div class="t3-sum"><div><span>Doplácate ročne</span><b style="color:var(--save)">' + eur(my.year) + '</b></div>' + (my.save > 0.005 ? '<div><span>Lacnejšou náhradou ušetríte ročne</span><b style="color:var(--accent)">' + eur(my.save) + '</b></div>' : '<div><span>Lacnejšiu náhradu</span><b style="color:var(--accent)">už máte</b></div>') + '</div>';
    h += '<ul class="t3-my">';
    my.rows.forEach(function (r) {
      var p = P[r.part];
      h += '<li style="--c:' + (p ? p.c : '#8e99a8') + '"><i></i><div><a href="' + esc(r.href) + '">' + esc(r.name) + '</a><small>' + esc(p ? p.n : 'Iné') + (r.pack ? ' · ' + esc(r.pack.split(' (')[0]) : '') + '</small>' +
        (r.missing ? '<small>Liek už nie je v zozname hradených liekov.</small>' : r.alt ? '<small class="sv">Lacnejšia náhrada: <a href="' + esc(r.alt.href) + '">' + esc(r.alt.name) + '</a> za ' + eur(r.alt.dop) + '</small>' : '') +
        '</div><div class="pr">' + (r.missing ? '–' : eur(r.dop)) + '</div></li>';
    });
    h += '</ul><p class="t3-note">Liek nemeňte sami. Náhradu s rovnakou látkou vám vydá lekárnik, ak to lekár nezakázal. <a href="/moje-lieky/">Upraviť Moje lieky</a></p>';
    return h;
  }

  /* Moje lieky: zoznam z moje.js + aktuálne doplatky z data.json */
  function dose(v) { var d = parseFloat(String(v == null ? '' : v).replace(',', '.')); return d > 0 && d <= 20 ? d : 1; }
  function loadMy() {
    if (my || myLoading || !window.Moje) return;
    var list = window.Moje.list();
    if (!list.length) { my = { rows: [], by: {} }; return; }
    myLoading = true;
    fetch('/data.json').then(function (r) { return r.json(); }).then(function (data) {
      var byKod = {};
      data.groups.forEach(function (g) { g.i.forEach(function (it) { byKod[it[0]] = { g: g, it: it }; }); });
      var rows = [], by = {}, year = 0, save = 0, known = 0;
      list.forEach(function (m) {
        var hit = byKod[m.kod], name = m.name || (hit ? hit.it[1] : m.kod);
        var href = m.slug ? '/liek/' + m.slug + '/' : '/liek/' + slugOf(name, m.kod) + '/';
        if (!hit) { rows.push({ name: name, href: href, part: null, missing: true }); return; }
        var it = hit.it, g = hit.g, part = partOf(g.a), row = { name: name, href: href, part: part, pack: it[2], dop: it[5] };
        var cheapest = g.i.filter(function (x) { return x[5] != null; }).sort(function (a, b) { return a[5] - b[5]; })[0];
        var diff = cheapest && it[5] != null ? it[5] - cheapest[5] : 0;
        if (diff > 0.005) row.alt = { name: cheapest[1], dop: cheapest[5], href: '/liek/' + slugOf(cheapest[1], cheapest[0]) + '/' };
        if (it[8] && it[5] != null) { var packs = 365 * dose(m.d) / it[8]; year += packs * it[5]; save += packs * Math.max(diff, 0); known++; }
        if (part) by[part] = (by[part] || 0) + 1;
        rows.push(row);
      });
      rows.sort(function (a, b) { return (a.part || 'zz').localeCompare(b.part || 'zz'); });
      my = { rows: rows, by: by, year: year, save: save, known: known };
    }).catch(function () { my = { rows: [], by: {}, err: true }; }).then(function () { myLoading = false; if (state.mode === 'moje') render(); });
  }
  document.addEventListener('moje:changed', function () { my = null; if (state.mode === 'moje') { loadMy(); render(); } });

  panel.addEventListener('click', function (e) {
    var b = e.target.closest('[data-sel]'); if (b) select(b.getAttribute('data-sel'), true);
  });

  /* 3D hologram */
  function webgl() {
    try { var c = document.createElement('canvas'); return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl'))); } catch (e) { return false; }
  }
  function start3d() {
    if (!webgl() || !D.src) return;
    var s = document.createElement('script'); s.src = D.src; s.async = true;
    s.onload = function () {
      if (!window.Telo3D) return;
      try {
        scene = window.Telo3D.init({
          host: host, parts: parts, spots: spots, reduced: reduced(),
          onSelect: function (id) { select(id, true); }, onHover: setHover
        });
        root.classList.add('on');
        render();
      } catch (e) { scene = null; root.classList.remove('on'); }
    };
    document.head.append(s);
  }
  function when() {
    if ('IntersectionObserver' in window) {
      var io = new IntersectionObserver(function (en) { if (en[0].isIntersecting) { io.disconnect(); start3d(); } }, { rootMargin: '200px' });
      io.observe(host);
    } else start3d();
  }
  if (document.readyState === 'complete') when(); else addEventListener('load', when);

  /* počiatočný stav z adresy */
  var h0 = location.hash.slice(1);
  if (h0 === 'moje') { state.mode = 'moje'; loadMy(); }
  else if (h0 === 'doplatky') state.mode = 'dopl';
  else if (P[h0]) state.sel = h0;
  render();
})();
