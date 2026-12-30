/* Kvíz Nočná lekáreň: osem otázok na hru, za správnu odpoveď sa rozsvieti regál. Bez WebGL svietia regály z CSS. */
(function () {
  'use strict';
  var K = document.getElementById('kv-k'), C = document.getElementById('kv-c'), dataEl = document.getElementById('kv-data'); if (!K || !dataEl) return;
  var V = JSON.parse(dataEl.textContent), HRA = 8, H = [], n = 0, body = 0, svieti = [], scena = null, start = false;
  var plos = C.querySelectorAll('.kv-2d i');
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return '&#' + c.charCodeAt(0) + ';'; }); }
  function cislo(x, j) { return (x.toLocaleString('sk-SK') + ' ' + j).trim(); }
  function pocitaj(u) { try { navigator.sendBeacon('/api/kviz', JSON.stringify({ u: u })); } catch (e) { /* nič */ } }
  /* nová hra: iné otázky ako naposledy, z jednej témy najviac dve, aspoň dva odhady */
  function vyber() {
    var stare = []; try { stare = JSON.parse(localStorage.getItem('kviz.v1') || '[]'); } catch (e) { /* bez úložiska */ }
    var m = V.map(function (q) { return [q, (stare.indexOf(q.id) >= 0 ? 1 : 0) + Math.random() * .9]; }).sort(function (a, b) { return a[1] - b[1]; }).map(function (x) { return x[0]; });
    var tem = {}, out = [];
    function ber(f) { m.forEach(function (q) { if (out.length < HRA && out.indexOf(q) < 0 && (tem[q.t] || 0) < 2 && f(q)) { out.push(q); tem[q.t] = (tem[q.t] || 0) + 1; } }); }
    var od = 0; ber(function (q) { return q.s && od < 2 && ++od; }); ber(function (q) { return !q.s || od < 3 && ++od; }); ber(function () { return true; });
    for (var i = out.length - 1; i > 0; i--) { var j = Math.random() * (i + 1) | 0, t = out[i]; out[i] = out[j]; out[j] = t; }
    try { localStorage.setItem('kviz.v1', JSON.stringify(out.map(function (q) { return q.id; }).concat(stare).slice(0, 24))); } catch (e) { /* bez úložiska */ }
    return out;
  }
  function svetla() { [].forEach.call(plos, function (p, i) { p.classList.toggle('on', !!svieti[i]); }); if (scena) scena.svetla(); }
  function nova() { H = vyber(); n = body = 0; start = false; svieti = []; svetla(); }
  function tlac(txt, cls, fn) { var b = document.createElement('button'); b.type = 'button'; b.className = 'kv-cta' + cls; b.textContent = txt; b.addEventListener('click', fn); return b; }
  function dalsia(fokus) {
    if (scena) scena.kamera(null);
    if (n >= HRA) return koniec();
    var q = H[n];
    K.innerHTML = '<p class="kv-st">Otázka ' + (n + 1) + ' z ' + HRA + '</p><h2 tabindex="-1">' + esc(q.q) + '</h2>' + (q.s
      ? '<output class="kv-po" for="kv-r"></output><input type="range" id="kv-r" min="' + q.s[0] + '" max="' + q.s[1] + '" value="' + Math.round(q.s[0] + (q.s[1] - q.s[0]) * (q.s[2] - q.s[0] < (q.s[1] - q.s[0]) / 2 ? .72 : .25)) + '" aria-label="Váš odhad">'
      : '<div class="kv-od">' + q.o.map(function (x) { return '<button type="button">' + esc(x) + '</button>'; }).join('') + '</div>');
    if (q.s) {
      var r = K.querySelector('input'), o = K.querySelector('output'), u = function () { o.textContent = cislo(+r.value, q.s[4]); r.setAttribute('aria-valuetext', o.textContent); };
      u(); r.addEventListener('input', u);
      K.append(tlac('Potvrdiť odhad', '', function () { r.disabled = true; this.remove(); hodnot(Math.abs(r.value - q.s[2]) <= q.s[3], +r.value === q.s[2]); }));
    } else {
      var B = [].slice.call(K.querySelectorAll('.kv-od button'));
      B.forEach(function (b, i) { b.addEventListener('click', function () { B.forEach(function (x, j) { x.disabled = true; if (j === q.a) x.className = 'ok'; else if (j === i) x.className = 'zle'; }); hodnot(i === q.a, true); }); });
    }
    if (fokus) K.querySelector('h2').focus({ preventScroll: true });
  }
  function hodnot(ok, presne) {
    var q = H[n]; if (!start) { start = true; pocitaj('start'); }
    if (ok) { svieti[n] = 1; body++; svetla(); if (scena) scena.kamera(n); }
    var d = document.createElement('div'); d.className = 'kv-vy' + (ok ? '' : ' n'); d.setAttribute('role', 'status');
    d.innerHTML = '<b>' + (ok ? 'Správne, regál svieti' : 'Tentoraz nie') + '</b>' + (q.s && !presne ? 'Správne je ' + esc(cislo(q.s[2], q.s[4])) + '. ' : '') + esc(q.v) + '<small>Zdroj: ' + esc(q.z.replace(/\.$/, '')) + '. <a href="' + esc(q.h) + '" target="_blank" rel="noopener">Viac o téme</a></small>';
    n++; var b = tlac(n < HRA ? 'Ďalšia otázka' : 'Výsledok', '', function () { dalsia(true); });
    K.append(d, b); b.focus({ preventScroll: true });
    var k = b.getBoundingClientRect(), dno = innerHeight - 90; if (k.bottom > dno) scrollBy({ top: k.bottom - dno, behavior: S3.klud() ? 'auto' : 'smooth' });
  }
  function koniec() {
    pocitaj('koniec');
    var t = body === HRA ? 'Celá lekáreň svieti' : 'Rozsvietených regálov: ' + body + ' z ' + HRA, text = 'Nočná lekáreň: ' + body + ' z ' + HRA + ' regálov svieti. Koľko ich rozsvietite vy?', url = 'https://doplatkyliekov.sk/kviz/';
    K.innerHTML = '<h2 tabindex="-1">' + t + '</h2><p class="kv-vy">' + (body === HRA ? 'Lepšie sa to nedá. Nová hra má iné otázky.' : body > 4 ? 'Nová hra má iné otázky, možno rozsvieti aj zvyšok.' : 'Pri každej otázke je odkaz na stránku, kde sa dá téma dočítať. Nová hra má iné otázky.') + '</p>';
    var r = document.createElement('div'); r.className = 'kv-row';
    r.append(tlac('Hrať znova', '', function () { nova(); dalsia(true); }), tlac('Poslať výsledok', ' b', function () {
      var b = this;
      if (navigator.share) { navigator.share({ text: text, url: url }).catch(function () {}); return; }
      (navigator.clipboard ? navigator.clipboard.writeText(text + ' ' + url) : Promise.reject()).then(function () { b.textContent = 'Skopírované'; }, function () { b.textContent = url; });
    }));
    var p = document.createElement('p'); p.className = 'kv-st'; p.innerHTML = 'Užívate liek na predpis? <a href="/">Pozrite si jeho doplatok</a>.';
    K.append(r, p); K.querySelector('h2').focus({ preventScroll: true });
  }
  nova(); dalsia(false);

  /* ---------- 3D lekáreň ---------- */
  S3.ked(C, true, function () {
    var T = THREE, cv = document.createElement('canvas'), rnd = S3.nahoda(7), R = [], o; C.appendChild(cv);
    var kam = new T.Vector3(), kuk = new T.Vector3(), ciel = new T.Vector3(0, 4, 17), poh = new T.Vector3(0, 3.4, 0);
    try {
      o = S3.scena(cv, 34, function (o, t, dt) {
        var kl = S3.klud();
        R.forEach(function (r) {
          r.j += (r.c - r.j) * Math.min(1, dt * 2.6);
          var j = r.j * (r.c && r.j < .8 && !kl ? .55 + .45 * Math.sin(t * 46) : 1);
          r.sv.intensity = j * 1.7; r.pas.color.setRGB(.05 + j, .08 + j * .93, .09 + j * .72); r.zi.material.opacity = j * .2; r.mat.forEach(function (m) { m.emissiveIntensity = j * .16; });
        });
        var p = R.reduce(function (a, r) { return a + r.j; }, 0) / 8;
        kriz.color.setRGB(.01 + p * .06, .10 + p * .82, .06 + p * .42); kz.material.opacity = .08 + p * .42; ks.intensity = .25 + p * 1.1;
        ciel.lerp(kam, Math.min(1, dt * 1.7)); k.position.set(ciel.x + (kl ? 0 : Math.sin(t * .22) * .35), ciel.y, ciel.z); k.lookAt(poh.lerp(kuk, Math.min(1, dt * 1.7)));
      });
    } catch (e) { cv.remove(); return; }
    var s = o.s, k = o.k;
    s.fog = new T.Fog(0x04060a, 13, 27); s.add(new T.HemisphereLight(0x5876a8, 0x05080c, .42)); var ml = new T.DirectionalLight(0x7fa4e6, .38); ml.position.set(-4, 7, 8); s.add(ml);
    var dr = new T.MeshStandardMaterial({ color: 0x16222f, roughness: .55, metalness: .25 }), zad = new T.MeshStandardMaterial({ color: 0x101a25, roughness: .9 });
    var obal = S3.tex(128, 128, function (g) { g.fillStyle = '#fff'; g.fillRect(0, 0, 128, 128); g.fillStyle = '#6d7a86'; g.fillRect(0, 0, 128, 30); g.fillStyle = '#b7c0c8'; g.fillRect(14, 52, 70, 10); g.fillRect(14, 70, 50, 7); g.fillRect(14, 84, 60, 7); g.beginPath(); g.arc(100, 98, 14, 0, 7); g.fill(); });
    function box(x, y, z, w, h, d, m) { var e = new T.Mesh(new T.BoxGeometry(w, h, d), m); e.position.set(x, y, z); s.add(e); return e; }
    var F = ['#f4f7fa', '#7fe3c0', '#8fb4ff', '#ff9f8f', '#ffcf70', '#c7b6ff', '#eaf6ff', '#5fc6d8'], W = 2.5, Hh = 2.35, mt = new T.Matrix4(), qq = new T.Quaternion(), vp = new T.Vector3(), vs = new T.Vector3(), eu = new T.Euler(), cc = new T.Color(), i;
    function regal(i) {
      var x = (i % 4 - 1.5) * W, y = (i < 4 ? 1 : 0) * Hh + .75; box(x, y + Hh / 2 - .05, -.42, W - .06, Hh, .06, zad);
      [-1, 1].forEach(function (p) { box(x + p * (W / 2 - .03), y + Hh / 2 - .05, 0, .07, Hh, .85, dr); });
      var mB = new T.MeshStandardMaterial({ map: obal, roughness: .62, emissive: 0x334444, emissiveMap: obal, emissiveIntensity: 0 }), mF = new T.MeshStandardMaterial({ roughness: .22, metalness: .05, emissive: 0x553311, emissiveIntensity: 0 }), mV = new T.MeshStandardMaterial({ color: 0xf3f7fa, roughness: .5, emissive: 0x99aabb, emissiveIntensity: 0 });
      var B = [], L = [];
      for (var p = 0; p < 3; p++) {
        var py = y + p * Hh / 3, q = x - W / 2 + .16, w, h; box(x, py - .02, 0, W - .08, .05, .82, dr);
        while (q < x + W / 2 - .3) {
          if (rnd() < .27) { w = .2 + rnd() * .07; h = .36 + rnd() * .12; L.push([q + w / 2, py + h / 2, .05 + rnd() * .12, w, h]); q += w + .05; }
          else { w = .18 + rnd() * .3; h = .24 + rnd() * .32; var ks_ = rnd() < .4 && h < .36 ? 2 : 1, c = F[rnd() * 8 | 0]; for (var j = 0; j < ks_; j++) B.push([q + w / 2, py + h / 2 + (j ? h : 0), .08 + rnd() * .1, w, h, .34, c, (rnd() - .5) * .14]); q += w + .04; }
        }
      }
      B = B.filter(function (b) { return b[1] + b[4] / 2 < y + Hh - .08; });
      var iB = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), mB, B.length);
      B.forEach(function (b, n) { iB.setMatrixAt(n, mt.compose(vp.set(b[0], b[1], b[2]), qq.setFromEuler(eu.set(0, b[7], 0)), vs.set(b[3], b[4], b[5]))); iB.setColorAt(n, cc.set(b[6]).convertSRGBToLinear()); }); s.add(iB);
      var iF = new T.InstancedMesh(new T.CylinderGeometry(.5, .5, 1, 20), mF, L.length), iV = new T.InstancedMesh(new T.CylinderGeometry(.34, .34, 1, 16), mV, L.length), iE = new T.InstancedMesh(new T.CylinderGeometry(.515, .515, 1, 20), mV, L.length); qq.identity();
      L.forEach(function (b, n) { iF.setMatrixAt(n, mt.compose(vp.set(b[0], b[1], b[2]), qq, vs.set(b[3], b[4], b[3]))); iF.setColorAt(n, cc.set(n % 2 ? '#b8621b' : '#1f8f78').convertSRGBToLinear()); iV.setMatrixAt(n, mt.compose(vp.set(b[0], b[1] + b[4] / 2 + .045, b[2]), qq, vs.set(b[3], .1, b[3]))); iE.setMatrixAt(n, mt.compose(vp.set(b[0], b[1] - .03, b[2]), qq, vs.set(b[3], b[4] * .42, b[3]))); });
      if (L.length) s.add(iF, iV, iE);
      [iB, iF, iV, iE].forEach(function (m) { m.frustumCulled = false; });
      var pas = new T.MeshBasicMaterial({ color: 0x0c1416 }); box(x, y + Hh - .13, .36, W - .2, .035, .04, pas);
      var sv = new T.PointLight(0xffc98a, 0, 3.6, 1.6); sv.position.set(x, y + Hh * .62, 1.05); s.add(sv);
      var zi = S3.ziara(0xffd9a0, x, y + Hh / 2, .5, 4.4, 0); s.add(zi);
      R.push({ c: svieti[i] ? 1 : 0, j: 0, sv: sv, pas: pas, zi: zi, mat: [mB, mF, mV], x: x, y: y + Hh / 2 });
    }
    for (i = 0; i < 8; i++) regal(i);
    box(0, .36, .05, W * 4 + .1, .72, 1.05, dr); box(0, Hh * 2 + .86, 0, W * 4 + .3, .2, 1.1, dr);
    var kluc = new T.MeshStandardMaterial({ color: 0xc9a35a, metalness: .7, roughness: .3 });
    for (i = 0; i < 16; i++) { box((i - 7.5) * W / 4, .38, .59, W / 4 - .07, .52, .03, zad); box((i - 7.5) * W / 4, .4, .62, .12, .03, .03, kluc); }
    var pod = new T.Mesh(new T.PlaneGeometry(50, 24), new T.MeshStandardMaterial({ color: 0x0a1017, roughness: .32, metalness: .55 })); pod.rotation.x = -Math.PI / 2; pod.position.z = 6; s.add(pod);
    var st = new T.Mesh(new T.PlaneGeometry(50, 16), new T.MeshStandardMaterial({ color: 0x0a121b, roughness: 1 })); st.position.set(0, 6, -.6); s.add(st);
    var kriz = new T.MeshBasicMaterial({ color: 0x082818, toneMapped: false }), kg = new T.Group();
    kg.add(new T.Mesh(new T.BoxGeometry(1.35, .44, .16), kriz), new T.Mesh(new T.BoxGeometry(.44, 1.35, .16), kriz)); kg.position.set(0, 6.75, .35); s.add(kg);
    var kz = S3.ziara(0x3df5b0, 0, 6.75, .5, 6, .1); s.add(kz); var ks = new T.PointLight(0x3df5b0, .3, 11, 1.4); ks.position.set(0, 6.2, 2); s.add(ks);
    scena = {
      svetla: function () { R.forEach(function (r, i) { r.c = svieti[i] ? 1 : 0; }); o.hybaj(5000); },
      kamera: function (n) {
        if (innerWidth > 900) { kam.set(-1.2, 3.7, 15.6); kuk.set(-4.3, 3.75, 0); if (n != null) { kam.set(R[n].x * .45 - 1, 3.6, 12.2); kuk.set(R[n].x * .5 - 3, R[n].y * .35 + 2.4, 0); } }
        else { var d = 11.2 / (2 * Math.tan(17 * Math.PI / 180) * k.aspect) + .6; kam.set(0, 4.1, d); kuk.set(0, 3.75, 0); s.fog.near = d; s.fog.far = d + 14; }
        o.hybaj(5000);
      }
    };
    o.zmena = function () { scena.kamera(null); ciel.copy(kam); poh.copy(kuk); };
    o.strata = function () { C.classList.remove('d3'); cv.remove(); scena = null; svetla(); };
    C.classList.add('d3'); scena.kamera(null); scena.svetla();
  });
})();
