/* Vyhľadávanie zdravotníckych pomôcok na /pomocky/ – dáta /pomocky.json sa načítajú až pri písaní. */
(function () {
  'use strict';
  var q = document.getElementById('zp-q'), out = document.getElementById('zp-out');
  if (!q || !out) return;
  var SRC = q.getAttribute('data-src') || '/pomocky.json', BASE = q.getAttribute('data-base') || '/pomocky/';
  var data = null, loading = null, timer = null;
  function norm(s) { return String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, ''); }
  function load() {
    if (data) return Promise.resolve(data);
    if (!loading) loading = fetch(SRC).then(function (r) { return r.json(); }).then(function (d) {
      d.i.forEach(function (x) { x.k = norm(x[0] + ' ' + d.g[x[1]][1] + ' ' + x[3]); });
      data = d; return d;
    });
    return loading;
  }
  function eur(n) { return n == null ? '–' : n.toFixed(2).replace('.', ',') + ' €'; }
  function li(href, text, sub) {
    var l = document.createElement('li'), a = document.createElement('a');
    a.href = href; a.textContent = text; l.appendChild(a);
    if (sub) { var s = document.createElement('small'); s.textContent = ' ' + sub; l.appendChild(s); }
    return l;
  }
  // náhrady slov z /hladanie.json (scripts/build_hladanie.py): „pásiky“ → prúžky, „plenky“ → plienky
  var syn = null;
  function synLoad() {
    if (!syn) syn = fetch('/hladanie.json').then(function (r) { return r.json(); }).then(function (d) { return d.s || {}; }).catch(function () { return {}; });
    return syn;
  }
  function prepis(t, s) {
    var p = ' ' + t + ' ', keys = Object.keys(s);
    keys.filter(function (k) { return k.indexOf(' ') >= 0; }).sort(function (a, b) { return b.length - a.length; })
      .forEach(function (k) { p = p.split(' ' + k + ' ').join(' ' + s[k] + ' '); });
    var one = keys.filter(function (k) { return k.indexOf(' ') < 0; });
    return p.trim().split(/\s+/).map(function (w) {
      var k = one.filter(function (k) { return w.indexOf(k) === 0; }).sort(function (a, b) { return b.length - a.length; })[0];
      return k ? s[k] : w;
    }).join(' ');
  }
  function match(d, t) {
    var words = t.split(/\s+/);
    var groups = d.g.map(function (g, i) { return [i, norm(g[1])]; }).filter(function (g) {
      return words.every(function (w) { return g[1].indexOf(w) >= 0; });
    }).slice(0, 6);
    var items = d.i.filter(function (x) { return words.every(function (w) { return x.k.indexOf(w) >= 0; }); })
      .sort(function (a, b) { return (a[2] == null ? 9e9 : a[2]) - (b[2] == null ? 9e9 : b[2]); }).slice(0, 25);
    return { groups: groups, items: items };
  }
  function run() {
    var t = norm(q.value.trim());
    out.replaceChildren();
    if (t.length < 2) return;
    Promise.all([load(), synLoad()]).then(function (r) {
      var d = r[0], m = match(d, t);
      if (!m.groups.length && !m.items.length) {
        var t2 = prepis(t, r[1]);
        if (t2 !== t) m = match(d, t2);
      }
      out.replaceChildren();
      m.groups.forEach(function (g) { out.appendChild(li(BASE + d.g[g[0]][0] + '/', d.g[g[0]][1], '– celá skupina')); });
      m.items.forEach(function (x) {
        out.appendChild(li(BASE + d.g[x[1]][0] + '/#' + encodeURIComponent(x[3]), x[0], '· doplatok ' + eur(x[2]) + ' · ' + d.g[x[1]][1]));
      });
      if (!m.groups.length && !m.items.length) {
        out.appendChild(li(BASE, 'Nič sme nenašli. Skúste iné slovo alebo prejdite skupiny nižšie.'));
        if (BASE === '/pomocky/') out.appendChild(li('/?q=' + encodeURIComponent(q.value.trim()), 'Hľadať medzi liekmi'));
        report(t);
      }
    }).catch(function () { out.appendChild(li(BASE, 'Vyhľadávanie sa nepodarilo načítať. Skúste obnoviť stránku.')); });
  }
  // anonymné počítadlo hľadaní bez výsledku: len výraz, raz, keď človek prestane písať
  var nfTimer = null, nfSent = {};
  function report(t) {
    clearTimeout(nfTimer);
    nfTimer = setTimeout(function () {
      if (norm(q.value.trim()) !== t || nfSent[t] || t.length < 3) return;
      nfSent[t] = 1;
      try { navigator.sendBeacon('/api/nenajdene', new Blob([JSON.stringify({ q: q.value.trim(), kde: BASE === '/pomocky/' ? 'pomocky' : 'dp' })], { type: 'application/json' })); } catch (e) {}
    }, 1800);
  }
  q.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(run, 180); });
  q.addEventListener('focus', load, { once: true });
  // ?q= z úvodného hľadania („Možno hľadáte: Zdravotnícke pomôcky“)
  var pq = new URLSearchParams(location.search).get('q');
  if (pq) { q.value = pq.slice(0, 60); run(); }
})();
