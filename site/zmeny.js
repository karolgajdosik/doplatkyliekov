/* Zmeny doplatkov: hľadanie a filter v zozname, ku každému riadku 3D kapsula (jantárová stúpne, zelená klesne, sivá vypadne). */
(function () {
  'use strict';
  var root = document.getElementById('zm3'); if (!root) return;
  var $ = function (i) { return document.getElementById('zm3-' + i); };
  function hol(s) { return s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''); }
  var D = [].slice.call(root.querySelectorAll('.zm3-li li[data-a]')).map(function (li, i) {
    var t = li.closest('.zm3-b'), a = li.querySelector('a'), od = +li.getAttribute('data-od'), dd = +li.getAttribute('data-do');
    t = t.classList.contains('u') ? 'u' : t.classList.contains('d') ? 'd' : 'g';
    return { i: i, li: li, t: t, a: li.getAttribute('data-a'), n: a.textContent, h: a.getAttribute('href'), r: t === 'g' ? 0 : dd - od, s: hol(li.textContent), p: li.getAttribute('data-p') || li.querySelector('small').textContent.split(' · ').pop(), b: li.querySelector('b').textContent, vid: true };
  });
  var vyb = null, rozloz = null, hybaj = function () {}, ti = root.querySelectorAll('.zm3-ti b'), cel = [].map.call(ti, function (x) { return x.textContent; });
  function filtruj() {
    var q = hol($('q').value.trim()), s = $('s').value, n = { u: 0, d: 0, g: 0 };
    D.forEach(function (d) { d.vid = (!s || d.a === s) && (!q || d.s.indexOf(q) >= 0); d.li.hidden = !d.vid; if (d.vid) n[d.t]++; });
    [].forEach.call(root.querySelectorAll('.zm3-b'), function (b) { b.hidden = !!(q || s) && !b.querySelector('li:not([hidden])'); var p = b.querySelector('h2 span'); if (!p.c) p.c = p.textContent; p.textContent = q || s ? '(' + b.querySelectorAll('li[data-a]:not([hidden])').length + ')' : p.c; });
    ['u', 'd', 'g'].forEach(function (k, i) { ti[i].textContent = q || s ? n[k] : cel[i]; });
    $('nic').hidden = n.u + n.d + n.g > 0;
    if (vyb && !vyb.vid) zvol(null);
    if (rozloz) rozloz();
  }
  function zvol(d, posun) {
    if (vyb) vyb.li.classList.remove('on');
    vyb = d; $('bub').hidden = !d;
    if (d) {
      d.li.classList.add('on');
      if (posun) $('li').scrollTop += d.li.getBoundingClientRect().top - $('li').getBoundingClientRect().top - 60;
      var b = document.createElement('b'), a = document.createElement('a'); b.textContent = d.n; a.href = d.h; a.textContent = 'Otvoriť liek'; a.tabIndex = -1;
      $('bub').replaceChildren(b, d.t === 'g' && !d.li.hasAttribute('data-p') ? d.b + ' zo zoznamu' : d.p, document.createElement('br'), a);
    }
    hybaj();
  }
  $('f').hidden = false; $('q').addEventListener('input', filtruj); $('s').addEventListener('change', filtruj);
  if ($('q').value || $('s').value) filtruj();
  function bez() { root.classList.add('bez'); root.classList.remove('d3'); }
  if (!S3.vhodne()) return bez();

  S3.ked(root, true, function () {
    var T = THREE, cv = document.createElement('canvas'), sc = $('sc'); sc.insertBefore(cv, sc.firstChild);
    D.forEach(function (d) { d.v = d.t === 'g' ? 0 : Math.sign(d.r) * (.35 + Math.log10(1 + Math.abs(d.r) * 4) * .95); d.y = d.x = d.z = d.tx = d.tz = 0; d.j = 1; d.c = new T.Color(d.t === 'u' ? 0xffa726 : d.t === 'd' ? 0x12d18a : 0x6c7885).convertSRGBToLinear(); });
    var ot = -.42, cx = null, sir = 11, csir = 11, o;
    try {
      o = S3.scena(cv, 32, function (o, t, dt) {
        var kl = S3.klud(), e = Math.min(1, dt * 3.2);
        if (cx === null && !kl && !vyb) ot += dt * .05;
        gr.rotation.y = ot;
        D.forEach(function (d, i) {
          d.x += (d.tx - d.x) * e; d.z += (d.tz - d.z) * e; d.y += ((d.vid ? d.v : 0) - d.y) * e; d.j += ((d.vid ? 1 : 0) - d.j) * e; if (!d.vid && d.j < .06) d.j = 0;
          var s1 = d.j * (d === vyb ? 1.5 : 1), g = d.t === 'g', y = d.y + (kl || g ? 0 : Math.sin(t * 1.3 + i) * .04);
          vp.set(d.x, y + (g ? .12 : 0), d.z); eu.set(g ? 1.45 : .12, i, g ? 0 : .16); mt.compose(vp, qq.setFromEuler(eu), vs.set(s1, s1, s1)); A.setMatrixAt(i, mt); B.setMatrixAt(i, mt);
          var h = Math.max(.001, Math.abs(y)); mt.compose(vp.set(d.x, y / 2, d.z), qi, vs.set(d.j, h * d.j, d.j)); C.setMatrixAt(i, mt);
          mt.compose(vp.set(d.x, .012, d.z), qi, vs.set(d.j, 1, d.j)); E.setMatrixAt(i, mt);
        });
        [A, B, C, E].forEach(function (m) { m.instanceMatrix.needsUpdate = true; });
        sir += (csir - sir) * e; var z = sir * 1.5 / Math.min(1.25, k.aspect) * 1.32; k.position.set(0, z * .36, z); k.lookAt(0, k.aspect < 1 ? 1.5 : .8, 0); k.updateMatrixWorld(); gr.updateMatrixWorld(); bub();
      });
    } catch (x) { cv.remove(); return bez(); }
    var s = o.s, k = o.k, gr = new T.Group(), vp = new T.Vector3(), vs = new T.Vector3(), qq = new T.Quaternion(), qi = new T.Quaternion(), eu = new T.Euler(), mt = new T.Matrix4();
    o.r.toneMapping = T.NoToneMapping; s.add(gr); s.add(new T.HemisphereLight(0xcfe0ff, 0x4a6072, .62));
    var dl = new T.DirectionalLight(0xffffff, .75); dl.position.set(4, 7, 8); s.add(dl);
    var p1 = new T.PointLight(0xffa726, .5, 20); p1.position.set(0, 6, 0); s.add(p1); var p2 = new T.PointLight(0x2fe6a0, .9, 16); p2.position.set(0, -4, 3); s.add(p2);
    function pol(dole) { var p = [], r = .17, l = .2, i, a; p.push(new T.Vector2(r, 0), new T.Vector2(r, l)); for (i = 1; i <= 9; i++) { a = i / 9 * Math.PI / 2; p.push(new T.Vector2(Math.cos(a) * r + .0001, l + Math.sin(a) * r)); } var g = new T.LatheGeometry(p, 22); if (dole) g.rotateX(Math.PI); return g; }
    function mat(c) { return new T.MeshStandardMaterial(Object.assign({ roughness: .24, metalness: .05, side: T.DoubleSide }, c)); }
    var A = new T.InstancedMesh(pol(0), mat({}), D.length), B = new T.InstancedMesh(pol(1), mat({ color: 0xf4f8fb }), D.length),
      C = new T.InstancedMesh(new T.CylinderGeometry(.022, .022, 1, 6), new T.MeshBasicMaterial({ transparent: true, opacity: .55 }), D.length),
      E = new T.InstancedMesh(new T.CylinderGeometry(.2, .2, .02, 24), new T.MeshBasicMaterial({ transparent: true, opacity: .35 }), D.length);
    D.forEach(function (d, i) { A.setColorAt(i, d.c); C.setColorAt(i, d.c); E.setColorAt(i, d.c); });
    [A, B, C, E].forEach(function (m) { m.frustumCulled = false; gr.add(m); });
    var doska = new T.Mesh(new T.CylinderGeometry(1, 1, .03, 90), new T.MeshStandardMaterial({ color: 0x1d4468, transparent: true, opacity: .24, roughness: .6, metalness: 0, depthWrite: false })); gr.add(doska);
    var obr = new T.Mesh(new T.TorusGeometry(1, .004, 8, 120), new T.MeshBasicMaterial({ color: 0x7fb4e6 })); obr.rotation.x = Math.PI / 2; gr.add(obr);
    hybaj = function () { o.hybaj(3000); };
    rozloz = function () { // slnečnicové rozloženie, najväčšie zmeny v strede
      var V = D.filter(function (d) { return d.vid; });
      V.sort(function (a, b) { return (a.t === 'g') - (b.t === 'g') || Math.abs(b.v) - Math.abs(a.v); }).forEach(function (d, i) { var r = .5 * Math.sqrt(i + .3), f = i * 2.39996; d.tx = Math.cos(f) * r; d.tz = Math.sin(f) * r; });
      var R = .5 * Math.sqrt(V.length) + .5; csir = Math.max(5.2, R * 1.85, Math.max.apply(0, V.map(function (d) { return Math.abs(d.v); }).concat(0)) * 2.2); doska.scale.set(R, 1, R); obr.scale.set(R, R, 1); hybaj();
    };
    function bod(d, y) { return vp.set(d.x, d.y + y, d.z).applyMatrix4(gr.matrixWorld).project(k); }
    function bub() { if (!vyb) return; bod(vyb, .4); var b = $('bub'), q = Math.min(124, o.w * .32); b.style.left = Math.max(q, Math.min(o.w - q, (vp.x + 1) / 2 * o.w)) + 'px'; b.style.top = Math.max(172, Math.min(o.h - 20, (1 - vp.y) / 2 * o.h - 12)) + 'px'; }
    var sx = 0;
    cv.addEventListener('pointerdown', function (e) { cx = e.clientX; sx = 0; try { cv.setPointerCapture(e.pointerId); } catch (x) { /* nič */ } });
    cv.addEventListener('pointermove', function (e) { if (cx === null) return; var d = e.clientX - cx; sx += Math.abs(d); ot += d * .008; cx = e.clientX; o.hybaj(); });
    cv.addEventListener('pointercancel', function () { cx = null; });
    cv.addEventListener('pointerup', function (e) {
      cx = null; if (sx > 6) return;
      var b = cv.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top, n = 34, q = null;
      D.forEach(function (d) { if (!d.vid) return; bod(d, 0); var r = Math.hypot((vp.x + 1) / 2 * o.w - x, (1 - vp.y) / 2 * o.h - y); if (r < n) { n = r; q = d; } });
      zvol(q, true);
    });
    $('li').addEventListener('click', function (e) { var li = e.target.closest('li[data-a]'); if (li && !e.target.closest('a')) D.forEach(function (d) { if (d.li === li) zvol(d); }); });
    o.strata = function () { cv.remove(); rozloz = null; hybaj = function () {}; zvol(null); bez(); };
    root.classList.add('d3'); rozloz();
  });
})();
