/* 3D telo – hologram (three.js). Zdroj pre site/telo3d.js; zostavenie: assets-src/telo3d/README.md.
   Postava je poskladaná priamo v kóde (žiadny cudzí model). Ovládanie a panel rieši site/telo.js,
   tento modul len kreslí scénu a hlási výber orgánu. */
import {
  WebGLRenderer, Scene, PerspectiveCamera, ShaderMaterial, AdditiveBlending, Mesh, Points, BufferGeometry,
  Float32BufferAttribute, SphereGeometry, CylinderGeometry, CapsuleGeometry, LatheGeometry, Vector2, Vector3,
  Quaternion, Color, Group, RingGeometry, CircleGeometry, MeshBasicMaterial, Raycaster, SpriteMaterial, Sprite,
  CanvasTexture, LineLoop, LineDashedMaterial, Spherical
} from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

const Y = new Vector3(0, 1, 0);

function limb(a, b, r) {
  const A = new Vector3(...a), B = new Vector3(...b), d = B.clone().sub(A), len = d.length();
  const g = new CapsuleGeometry(r, Math.max(len - r, 0.001), 6, 18);
  g.applyQuaternion(new Quaternion().setFromUnitVectors(Y, d.normalize()));
  const m = A.add(B).multiplyScalar(0.5);
  g.translate(m.x, m.y, m.z);
  return g;
}
function ball(p, r, s) {
  const g = new SphereGeometry(r, 28, 20);
  if (s) g.scale(s[0], s[1], s[2]);
  g.translate(p[0], p[1], p[2]);
  return g;
}

function bodyGeometry() {
  const parts = [];
  parts.push(ball([0, 1.63, 0.005], 0.105, [0.88, 1.12, 1]));                 // hlava
  const neck = new CylinderGeometry(0.048, 0.056, 0.13, 20, 1, true); neck.translate(0, 1.49, 0); parts.push(neck);
  const prof = [[0.001, 0.84], [0.11, 0.85], [0.155, 0.9], [0.168, 0.96], [0.16, 1.02], [0.138, 1.09], [0.132, 1.14],
    [0.148, 1.22], [0.168, 1.3], [0.178, 1.36], [0.17, 1.41], [0.125, 1.455], [0.06, 1.475], [0.001, 1.48]]
    .map((p) => new Vector2(p[0], p[1]));
  const torso = new LatheGeometry(prof, 48); torso.scale(1, 1, 0.6); parts.push(torso);
  for (const s of [-1, 1]) {
    parts.push(ball([0.19 * s, 1.395, 0], 0.062, [1, 0.9, 0.9]));                // rameno
    parts.push(limb([0.2 * s, 1.39, 0], [0.245 * s, 1.12, -0.01], 0.046));       // nadlaktie
    parts.push(limb([0.245 * s, 1.12, -0.01], [0.285 * s, 0.86, 0.03], 0.037));  // predlaktie
    parts.push(ball([0.296 * s, 0.79, 0.035], 0.045, [0.62, 1.3, 0.42]));        // ruka
    parts.push(limb([0.09 * s, 0.9, 0], [0.1 * s, 0.5, 0.01], 0.072));           // stehno
    parts.push(limb([0.1 * s, 0.5, 0.01], [0.105 * s, 0.09, -0.01], 0.05));      // lýtko
    parts.push(limb([0.105 * s, 0.045, -0.03], [0.115 * s, 0.035, 0.11], 0.036)); // chodidlo
  }
  return mergeGeometries(parts.map((g) => (g.index ? g : g)), false);
}

const HOLO_V = `varying vec3 vN; varying vec3 vV; varying float vY;
void main(){ vec4 wp = modelMatrix * vec4(position, 1.0); vY = wp.y; vec4 mv = viewMatrix * wp;
vV = normalize(-mv.xyz); vN = normalize(normalMatrix * normal); gl_Position = projectionMatrix * mv; }`;
const HOLO_F = `uniform float uT; uniform float uScan; uniform float uSkin; uniform vec3 uA; uniform vec3 uB; uniform vec3 uS;
varying vec3 vN; varying vec3 vV; varying float vY;
void main(){ float f = 1.0 - abs(dot(normalize(vN), normalize(vV))); float fr = pow(f, 2.2);
float lines = smoothstep(0.82, 1.0, sin(vY * 240.0) * 0.5 + 0.5) * 0.10;
float sy = mod(uT * 0.32, 2.4) - 0.3; float band = exp(-pow((vY - sy) * 16.0, 2.0)) * uScan;
vec3 col = mix(uB, uA, smoothstep(0.0, 1.75, vY)); col = mix(col, uS, uSkin * 0.75);
float a = 0.045 + fr * 0.9 + lines + band * 0.35 + uSkin * 0.14;
gl_FragColor = vec4(col * (1.0 + band * 1.6), a); }`;
const PTS_V = `attribute float aR; uniform float uT; uniform float uPR; varying float vA;
void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_PointSize = (1.2 + aR * 2.2) * uPR * (3.2 / -mv.z);
vA = 0.25 + 0.75 * (sin(uT * 1.7 + aR * 40.0) * 0.5 + 0.5); gl_Position = projectionMatrix * mv; }`;
const PTS_F = `uniform vec3 uC; varying float vA; void main(){ float d = length(gl_PointCoord - 0.5); if (d > 0.5) discard;
gl_FragColor = vec4(uC, vA * (1.0 - d * 2.0) * 0.75); }`;
const ORG_V = HOLO_V;
const ORG_F = `uniform vec3 uC; uniform float uK; uniform float uT; varying vec3 vN; varying vec3 vV; varying float vY;
void main(){ float f = abs(dot(normalize(vN), normalize(vV)));
float a = uK * (0.18 + 0.82 * pow(f, 1.4)) * (0.88 + 0.12 * sin(uT * 3.2));
gl_FragColor = vec4(uC * (0.6 + 0.6 * f), a); }`;
const DISC_F = `uniform vec3 uC; varying vec2 vUv; void main(){ float d = length(vUv - 0.5) * 2.0; gl_FragColor = vec4(uC, (1.0 - smoothstep(0.0, 1.0, d)) * 0.28); }`;
const DISC_V = `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;

function haloTexture() {
  const c = document.createElement('canvas'); c.width = c.height = 128;
  const x = c.getContext('2d'), g = x.createRadialGradient(64, 64, 0, 64, 64, 64);
  g.addColorStop(0, 'rgba(255,255,255,1)'); g.addColorStop(0.25, 'rgba(255,255,255,.45)'); g.addColorStop(1, 'rgba(255,255,255,0)');
  x.fillStyle = g; x.fillRect(0, 0, 128, 128);
  return new CanvasTexture(c);
}

export function init(opt) {
  const host = opt.host, parts = opt.parts, reduced = !!opt.reduced;
  const renderer = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0x000000, 0);
  const cv = renderer.domElement; cv.className = 't3-canvas';
  cv.setAttribute('aria-hidden', 'true');
  host.prepend(cv);

  const scene = new Scene();
  const camera = new PerspectiveCamera(30, 1, 0.1, 50);
  camera.position.set(0, 1.05, 4.6);
  const controls = new OrbitControls(camera, cv);
  controls.target.set(0, 0.95, 0);
  controls.enablePan = false; controls.enableDamping = true; controls.dampingFactor = 0.08;
  controls.minDistance = 1.6; controls.maxDistance = 6.2;
  controls.minPolarAngle = Math.PI * 0.22; controls.maxPolarAngle = Math.PI * 0.64;
  controls.rotateSpeed = 0.7; controls.zoomSpeed = 0.8;
  controls.autoRotate = !reduced; controls.autoRotateSpeed = 0.55;
  let idleTimer = 0, userMoving = false;
  controls.addEventListener('start', () => { userMoving = true; controls.autoRotate = false; clearTimeout(idleTimer); anim = null; });
  controls.addEventListener('end', () => { userMoving = false; clearTimeout(idleTimer); if (!reduced) idleTimer = setTimeout(() => { if (!selId) controls.autoRotate = true; }, 7000); });

  // telo
  const U = { uT: { value: 0 }, uScan: { value: reduced ? 0 : 1 }, uSkin: { value: 0 },
    uA: { value: new Color('#8b7cff') }, uB: { value: new Color('#3df5b0') }, uS: { value: new Color('#ffb547') } };
  const geo = bodyGeometry();
  const holo = new ShaderMaterial({ uniforms: U, vertexShader: HOLO_V, fragmentShader: HOLO_F, transparent: true, depthWrite: false, blending: AdditiveBlending });
  const body = new Mesh(geo, holo); scene.add(body);

  // iskry na povrchu
  // rovnomerne podľa plochy trojuholníkov (inak by sa iskry zhlukovali na malých guliach kĺbov)
  const pos = geo.attributes.position, nor = geo.attributes.normal, idx = geo.index, P = [], R = [];
  const va = new Vector3(), vb = new Vector3(), vc = new Vector3(), na = new Vector3(), cum = [];
  let tot = 0;
  const tri = idx ? idx.count / 3 : pos.count / 3, vi = (i) => (idx ? idx.getX(i) : i);
  for (let t = 0; t < tri; t++) {
    va.fromBufferAttribute(pos, vi(t * 3)); vb.fromBufferAttribute(pos, vi(t * 3 + 1)); vc.fromBufferAttribute(pos, vi(t * 3 + 2));
    tot += vb.sub(va).cross(vc.sub(va)).length() / 2; cum.push(tot);
  }
  for (let n = 0; n < 2600; n++) {
    const r = Math.random() * tot; let lo = 0, hi = cum.length - 1;
    while (lo < hi) { const m = (lo + hi) >> 1; if (cum[m] < r) lo = m + 1; else hi = m; }
    let u = Math.random(), v = Math.random(); if (u + v > 1) { u = 1 - u; v = 1 - v; }
    const i0 = vi(lo * 3), i1 = vi(lo * 3 + 1), i2 = vi(lo * 3 + 2);
    va.fromBufferAttribute(pos, i0); vb.fromBufferAttribute(pos, i1); vc.fromBufferAttribute(pos, i2);
    va.multiplyScalar(1 - u - v).addScaledVector(vb, u).addScaledVector(vc, v);
    na.fromBufferAttribute(nor, i0); const k = 0.003 + Math.random() * 0.008;
    P.push(va.x + na.x * k, va.y + na.y * k, va.z + na.z * k); R.push(Math.random());
  }
  const pg = new BufferGeometry(); pg.setAttribute('position', new Float32BufferAttribute(P, 3)); pg.setAttribute('aR', new Float32BufferAttribute(R, 1));
  const PU = { uT: U.uT, uPR: { value: renderer.getPixelRatio() * 2 }, uC: { value: new Color('#cfc8ff') } };
  scene.add(new Points(pg, new ShaderMaterial({ uniforms: PU, vertexShader: PTS_V, fragmentShader: PTS_F, transparent: true, depthWrite: false, blending: AdditiveBlending })));

  // podstavec
  const floor = new Group(); scene.add(floor);
  const disc = new Mesh(new CircleGeometry(0.75, 48), new ShaderMaterial({ uniforms: { uC: { value: new Color('#3df5b0') } }, vertexShader: DISC_V, fragmentShader: DISC_F, transparent: true, depthWrite: false, blending: AdditiveBlending }));
  disc.rotation.x = -Math.PI / 2; floor.add(disc);
  const ringM = new MeshBasicMaterial({ color: '#3df5b0', transparent: true, opacity: 0.45, depthWrite: false, blending: AdditiveBlending });
  const r1 = new Mesh(new RingGeometry(0.52, 0.535, 96), ringM); r1.rotation.x = -Math.PI / 2; floor.add(r1);
  const r2 = new Mesh(new RingGeometry(0.3, 0.306, 96), ringM); r2.rotation.x = -Math.PI / 2; floor.add(r2);
  const circ = []; for (let i = 0; i < 128; i++) { const a = i / 128 * Math.PI * 2; circ.push(Math.cos(a) * 0.68, 0.002, Math.sin(a) * 0.68); }
  const cg = new BufferGeometry(); cg.setAttribute('position', new Float32BufferAttribute(circ, 3));
  const dash = new LineLoop(cg, new LineDashedMaterial({ color: '#8b7cff', dashSize: 0.05, gapSize: 0.06, transparent: true, opacity: 0.7 }));
  dash.computeLineDistances(); floor.add(dash);

  // orgány
  const halo = haloTexture(), org = {}, hits = [];
  const sphere = new SphereGeometry(1, 28, 20);
  parts.forEach((p) => {
    const g = new Group(), col = new Color(p.c), OU = { uC: { value: col.clone() }, uK: { value: 0.35 }, uT: U.uT };
    const mat = new ShaderMaterial({ uniforms: OU, vertexShader: ORG_V, fragmentShader: ORG_F, transparent: true, depthWrite: false, blending: AdditiveBlending });
    const sprites = [];
    (p.o || []).forEach((o) => {
      const m = new Mesh(sphere, mat); m.position.set(o[0], o[1], o[2]); m.scale.set(o[3], o[4] || o[3], o[5] || o[3]); g.add(m);
      const sm = new SpriteMaterial({ map: halo, color: col.clone(), transparent: true, depthWrite: false, blending: AdditiveBlending, opacity: 0.3 });
      const sp = new Sprite(sm); sp.position.copy(m.position); const s = Math.max(o[3], o[4] || 0, o[5] || 0) * 4.2; sp.scale.set(s, s, 1); g.add(sp); sprites.push(sp);
      const h = new Mesh(sphere, new MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false, colorWrite: false }));
      h.position.copy(m.position); const hs = Math.max(o[3], o[4] || 0, o[5] || 0, 0.045) * 1.25; h.scale.set(hs, hs, hs); h.userData.id = p.id; g.add(h); hits.push(h);
    });
    scene.add(g);
    org[p.id] = { U: OU, sprites, k: 0.35, goal: 0.35, col: OU.uC.value, goalCol: col.clone(), anchor: new Vector3(...p.a) };
  });

  // stav z panela
  let selId = null, hoverId = null, anim = null, skinGoal = 0;
  function setLevels(levels, sel, skin) {
    Object.keys(org).forEach((id) => {
      const L = levels[id] || { c: '#8b7cff', k: 0.1 };
      org[id].goal = L.k; org[id].goalCol.set(L.c);
    });
    skinGoal = skin || 0;
    if (sel !== selId) { selId = sel; if (sel) focus(sel); else unfocus(); }
  }
  const sph = new Spherical();
  function focus(id) {
    const o = org[id]; if (!o) return;
    controls.autoRotate = false; clearTimeout(idleTimer);
    const off = camera.position.clone().sub(controls.target); sph.setFromVector3(off);
    let th = Math.abs(o.anchor.x) > 0.17 ? (o.anchor.x > 0 ? 0.6 : -0.6) : 0;
    if (o.anchor.z < -0.02) th = Math.PI;
    let d = th - sph.theta; d = Math.atan2(Math.sin(d), Math.cos(d));
    anim = { t0: performance.now(), th0: sph.theta, dth: d, r0: sph.radius, r1: Math.min(sph.radius, 3.4),
      y0: controls.target.y, y1: Math.min(Math.max(o.anchor.y, 0.55), 1.5) };
  }
  function unfocus() {
    const off = camera.position.clone().sub(controls.target); sph.setFromVector3(off);
    anim = { t0: performance.now(), th0: sph.theta, dth: 0, r0: sph.radius, r1: 4.6, y0: controls.target.y, y1: 0.95 };
    if (!reduced) idleTimer = setTimeout(() => { controls.autoRotate = true; }, 4000);
  }
  function rotate(dir) {
    controls.autoRotate = false;
    const off = camera.position.clone().sub(controls.target); sph.setFromVector3(off);
    anim = { t0: performance.now(), th0: sph.theta, dth: dir * Math.PI / 4, r0: sph.radius, r1: sph.radius, y0: controls.target.y, y1: controls.target.y };
  }
  function reset() { selId = null; unfocus(); }

  // klik a hover
  const ray = new Raycaster(), ndc = new Vector2();
  function pick(e) {
    const r = cv.getBoundingClientRect();
    ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const hit = ray.intersectObjects(hits, false)[0];
    return hit ? hit.object.userData.id : null;
  }
  let down = null;
  cv.addEventListener('pointerdown', (e) => { down = { x: e.clientX, y: e.clientY, t: performance.now() }; });
  cv.addEventListener('pointerup', (e) => {
    if (!down) return; const dx = e.clientX - down.x, dy = e.clientY - down.y, dt = performance.now() - down.t; down = null;
    if (dx * dx + dy * dy > 64 || dt > 600) return;
    const id = pick(e); if (id && opt.onSelect) opt.onSelect(id);
  });
  cv.addEventListener('pointermove', (e) => {
    if (e.pointerType !== 'mouse' || userMoving) return;
    const id = pick(e); if (id !== hoverId) { hoverId = id; cv.style.cursor = id ? 'pointer' : 'grab'; if (opt.onHover) opt.onHover(id); }
  });
  cv.addEventListener('pointerleave', () => { if (hoverId) { hoverId = null; if (opt.onHover) opt.onHover(null); } });
  cv.style.cursor = 'grab';

  // veľkosť
  let W = 1, H = 1;
  function size() {
    W = Math.max(1, host.clientWidth); H = Math.max(1, host.clientHeight);
    renderer.setSize(W, H, false); cv.style.width = W + 'px'; cv.style.height = H + 'px';
    camera.aspect = W / H;
    camera.fov = W / H < 0.75 ? 36 : 30;
    camera.updateProjectionMatrix();
  }
  const ro = new ResizeObserver(size); ro.observe(host); size();

  // značky orgánov v HTML
  const spots = opt.spots || {}, tmp = new Vector3(), axis = new Vector3();
  function placeSpots() {
    Object.keys(spots).forEach((id) => {
      const el = spots[id], o = org[id]; if (!el || !o) return;
      tmp.copy(o.anchor).project(camera);
      const x = (tmp.x * 0.5 + 0.5) * W, y = (-tmp.y * 0.5 + 0.5) * H;
      el.style.transform = 'translate(' + x.toFixed(1) + 'px,' + y.toFixed(1) + 'px)';
      axis.set(0, o.anchor.y, 0);
      const back = o.anchor.distanceTo(camera.position) > axis.distanceTo(camera.position) + 0.025;
      el.classList.toggle('back', back);
    });
  }

  // slučka
  let running = true, visible = true, last = performance.now(), t = 0;
  const io = new IntersectionObserver((en) => { visible = en[0].isIntersecting; if (visible && running) loop(); });
  io.observe(host);
  document.addEventListener('visibilitychange', () => { if (!document.hidden && visible) loop(); });
  let raf = 0;
  function ease(x) { return x < 0.5 ? 2 * x * x : 1 - Math.pow(-2 * x + 2, 2) / 2; }
  function frame(now) {
    raf = 0;
    if (!running || !visible || document.hidden) return;
    const dt = Math.min((now - last) / 1000, 0.05); last = now;
    if (!reduced) t += dt;
    U.uT.value = t;
    if (anim) {
      const p = Math.min((now - anim.t0) / 900, 1), e = ease(p);
      const off = camera.position.clone().sub(controls.target); sph.setFromVector3(off);
      sph.theta = anim.th0 + anim.dth * e; sph.radius = anim.r0 + (anim.r1 - anim.r0) * e;
      controls.target.y = anim.y0 + (anim.y1 - anim.y0) * e;
      camera.position.setFromSpherical(sph).add(controls.target);
      if (p >= 1) anim = null;
    }
    controls.update();
    floor.rotation.y = reduced ? 0 : t * 0.15;
    dash.rotation.y = reduced ? 0 : -t * 0.4;
    const kk = 1 - Math.pow(0.001, dt);
    U.uSkin.value += (skinGoal - U.uSkin.value) * kk;
    Object.keys(org).forEach((id) => {
      const o = org[id], goal = o.goal + (id === hoverId ? 0.25 : 0);
      o.k += (goal - o.k) * kk; o.col.lerp(o.goalCol, kk);
      o.U.uK.value = o.k;
      o.sprites.forEach((s) => { s.material.opacity = Math.min(1, o.k * 0.85); s.material.color.copy(o.col); });
    });
    renderer.render(scene, camera);
    placeSpots();
    loop();
  }
  function loop() { if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame); } }
  loop();

  return {
    setLevels, rotate, reset, zoom(f) { const off = camera.position.clone().sub(controls.target); sph.setFromVector3(off);
      anim = { t0: performance.now(), th0: sph.theta, dth: 0, r0: sph.radius, r1: Math.min(Math.max(sph.radius * f, controls.minDistance), controls.maxDistance), y0: controls.target.y, y1: controls.target.y }; },
    dispose() { running = false; ro.disconnect(); io.disconnect(); controls.dispose(); renderer.dispose(); cv.remove(); }
  };
}

window.Telo3D = { init };
