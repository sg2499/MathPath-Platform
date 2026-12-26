// New Year (2026-12-25, Shailesh: "from 30th we shift to the new year feel").
// A river at night, a city and its great bridge behind, and a giant abacus
// standing in the water that reads the old year. On a real abacus one bead
// makes the difference: it rises, clicks into place, and the new year lights
// the river, the city window by window, and the sky.
//
// The world has three stages, and the pictures of the days before are drawn
// from it: "dusk" (two days before), "eve" (the night before, where the cut
// scene also begins) and "day" (the new year is here).
//
// Everything is drawn in code: no pictures, nothing fetched. The whole scene
// is a function of the time t, so any moment can be drawn on its own.
import * as THREE from "three";

export const T = { click: 5.5, wave: 5.56, title: 8.1, line: 8.8, actions: 9.6 };
export const LOOK = { a: "#fffdf3", b: "#ffd772", c: "#ff9a4a", glow: "#ffb65c", shade: "39%" };

// the year that is beginning, in India: from October on it is the next one
const NEW_YEAR = (() => {
  const asked = Number(new URLSearchParams(globalThis.location?.search || "").get("year"));
  if (asked > 2000 && asked < 9999) return asked;
  const [y, m] = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit" }).format(new Date()).split("-").map(Number);
  return m >= 10 ? y + 1 : y;
})();
const digits = (y) => String(y).padStart(4, "0").split("").map(Number);
const FROM = digits(NEW_YEAR - 1), TO = digits(NEW_YEAR);

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const mix = (a, b, k) => a + (b - a) * k;
const smooth = (a, b, x) => { const k = clamp((x - a) / (b - a)); return k * k * (3 - 2 * k); };
const hash = (i, k = 0) => { const v = Math.sin(i * 12.9898 + k * 78.233) * 43758.5453; return v - Math.floor(v); };
const TAU = Math.PI * 2;

const NOISE = `
float h21(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float vn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f); return mix(mix(h21(i), h21(i+vec2(1,0)), f.x), mix(h21(i+vec2(0,1)), h21(i+vec2(1,1)), f.x), f.y); }
float fbm(vec2 p){ float a = 0.5, s = 0.0; for(int i=0;i<4;i++){ s += a*vn(p); p = p*2.03 + 17.1; a *= 0.5; } return s; }`;
// the air between here and the far bank, which takes the colour of the sky
const HAZE = `vec3 haze(){ return mix(vec3(0.020,0.020,0.074), vec3(0.150,0.052,0.088), uDusk) + uSkyFlash*0.022 + vec3(0.010,0.004,0.008)*uParty; }
  vec3 fogged(vec3 c, float d){ float f = 1.0 - exp(-pow(max(d - 40.0, 0.0) / 175.0, 1.25)); return mix(c, haze(), f); }`;

function canvasTexture(w, h, paint, srgb = true) {
  const cv = document.createElement("canvas"); cv.width = w; cv.height = h;
  paint(cv.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(cv);
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}
const softDot = () => canvasTexture(128, 128, (g) => {
  const r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  r.addColorStop(0, "rgba(255,255,255,1)"); r.addColorStop(0.18, "rgba(255,255,255,.55)"); r.addColorStop(0.5, "rgba(255,255,255,.12)"); r.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = r; g.fillRect(0, 0, 128, 128);
});
const rayTexture = () => canvasTexture(1024, 1024, (g) => {
  g.translate(512, 512); g.globalCompositeOperation = "lighter";
  for (let i = 0; i < 40; i++) {
    const a = (i / 40) * TAU + (hash(i, 5) - 0.5) * 0.12, L = 500 * (0.5 + 0.5 * hash(i, 3)), w = 7 + 20 * hash(i, 7);
    g.save(); g.rotate(a);
    const gr = g.createLinearGradient(0, 0, L, 0); gr.addColorStop(0, "rgba(255,255,255,.34)"); gr.addColorStop(0.4, "rgba(255,255,255,.13)"); gr.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = gr; g.beginPath(); g.moveTo(0, -1); g.lineTo(L, -w); g.lineTo(L, w); g.lineTo(0, 1); g.fill(); g.restore();
  }
});
// a paper sky lantern, lit from inside
const lanternTexture = () => canvasTexture(64, 64, (g) => {
  const halo = g.createRadialGradient(32, 34, 2, 32, 34, 32); halo.addColorStop(0, "rgba(255,170,80,.55)"); halo.addColorStop(1, "rgba(255,140,50,0)"); g.fillStyle = halo; g.fillRect(0, 0, 64, 64);
  const body = g.createLinearGradient(0, 16, 0, 46); body.addColorStop(0, "#c8561d"); body.addColorStop(0.55, "#ff9a3c"); body.addColorStop(1, "#fff0b8");
  g.fillStyle = body; g.beginPath(); g.moveTo(24, 46); g.bezierCurveTo(18, 34, 18, 20, 26, 17); g.quadraticCurveTo(32, 14, 38, 17); g.bezierCurveTo(46, 20, 46, 34, 40, 46); g.closePath(); g.fill();
});

// the abacus, in metres: four rods, one bead above the beam and four below
const BASE = 1.75, STEP = 0.86, RODS = [-2.85, -0.95, 0.95, 2.85];
const IN0 = BASE + 0.55, BEAM = IN0 + STEP * 5 + 0.17, IN1 = BEAM + 0.17 + STEP * 2 + 0.05, TOPY = IN1 + 0.55;
const beadY = (kind, i, on) => (kind === "up" ? BEAM + 0.17 + STEP * (on ? 0.5 : 1.5) : BEAM - 0.17 - STEP * (i + (on ? 0.5 : 1.5)));
const beadOn = (d, kind, i) => (kind === "up" ? d >= 5 : d % 5 > i);

export function build({ renderer, light, small, frameAbove }) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 700);
  const U = { uT: { value: 0 }, uDusk: { value: 0 }, uCity: { value: 0.5 }, uWave: { value: -1 }, uParty: { value: 0 }, uPx: { value: 1 }, uSkyFlash: { value: new THREE.Color(0, 0, 0) }, uLan: { value: 0 } };
  // sq(x), not pow(x, 2.0): pow of a negative number is undefined, and some phones draw it black
  const DECL = "uniform float uT, uDusk, uCity, uWave, uParty; uniform vec3 uSkyFlash; float sq(float x){ return x*x; }";

  // reflections for the lacquer and the gold: a violet night with warm lights all round
  const pm = new THREE.PMREMGenerator(renderer), envScene = new THREE.Scene(); envScene.background = new THREE.Color("#1a1440");
  for (let i = 0; i < 60; i++) {
    const a = hash(i, 1) * TAU, big = i < 6, m = new THREE.Mesh(new THREE.SphereGeometry(big ? 1.5 : 0.2 + 0.3 * hash(i, 4), 10, 8), new THREE.MeshBasicMaterial({ color: new THREE.Color(big ? (i % 2 ? "#ffb27a" : "#8fb0ff") : i % 4 === 0 ? "#ff7a5a" : "#ffd28a").multiplyScalar(big ? 3.4 : 10) }));
    m.position.set(Math.cos(a) * 9, big ? 3 + hash(i, 2) * 4 : hash(i, 2) * 6 - 2.5, Math.sin(a) * 9); envScene.add(m);
  }
  const env = pm.fromScene(envScene, 0.02).texture; scene.environment = env; pm.dispose();

  // ---------- the sky ----------
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(420, 48, 32), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, uniforms: U,
    vertexShader: "varying vec3 vD; void main(){ vD = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }",
    fragmentShader: `varying vec3 vD; ${DECL} ${NOISE}
      void main(){ vec3 d = normalize(vD); float y = clamp(d.y, 0.0, 1.0); float az = atan(d.x, -d.z);
        vec3 night = mix(vec3(0.050,0.034,0.112), vec3(0.0085,0.0125,0.058), smoothstep(0.0,0.30,y)); night = mix(night, vec3(0.0020,0.0040,0.022), smoothstep(0.22,0.85,y));
        vec3 dusk = mix(vec3(1.15,0.44,0.12), vec3(0.98,0.27,0.13), smoothstep(0.02,0.15,y)); dusk = mix(dusk, vec3(0.50,0.115,0.19), smoothstep(0.11,0.235,y)); dusk = mix(dusk, vec3(0.135,0.052,0.215), smoothstep(0.19,0.34,y)); dusk = mix(dusk, vec3(0.026,0.024,0.118), smoothstep(0.29,0.52,y)); dusk = mix(dusk, vec3(0.008,0.011,0.055), smoothstep(0.45,0.9,y));
        dusk *= 0.58 + 0.50*exp(-sq((az-0.12)/0.62));
        vec3 c = mix(night, dusk, uDusk);
        c += vec3(0.36,0.155,0.070) * exp(-y*15.0) * (0.20 + 0.28*uCity + 0.10*uParty) * (1.0 - 0.6*uDusk);
        // long thin clouds, lit from below by the city
        vec2 cp = vec2(az*3.2 + uT*0.004, y*17.0); float cl = smoothstep(0.50, 0.86, fbm(cp + vec2(0.0, 3.0)) * (0.82 + 0.4*vn(vec2(az*1.7, y*5.0)))); cl *= smoothstep(0.02,0.07,y) * smoothstep(0.55,0.24,y);
        c = mix(c, mix(vec3(0.050,0.034,0.092), mix(vec3(1.25,0.46,0.20), vec3(0.42,0.10,0.20), smoothstep(0.12,0.34,y)), uDusk) + uSkyFlash*0.16 + vec3(0.040,0.018,0.012)*uParty, cl*0.62);
        c += uSkyFlash * (0.022 + 0.085*exp(-y*4.0));
        vec2 g = vec2(az*150.0/6.2831*2.6, asin(clamp(d.y,-1.0,1.0))*62.0); vec2 id = floor(g); float s = h21(id); vec2 q = fract(g) - 0.5 - (vec2(h21(id+3.1), h21(id+7.7)) - 0.5)*0.6;
        float st = smoothstep(0.90,1.0,s) * exp(-dot(q,q)*150.0) * (0.55 + 0.45*sin(uT*(1.0+4.0*h21(id+1.7)) + s*40.0)); c += vec3(0.90,0.92,1.0) * st * mix(1.1, 0.35*smoothstep(0.2,0.5,y), uDusk) * smoothstep(0.05,0.3,y) * (1.0-cl);
        gl_FragColor = vec4(c,1.0); }`,
  })));

  // ---------- the city ----------
  const towers = [];
  const ROWS = [[-84, 8, 20, 5.5, 9.5], [-98, 14, 31, 6, 11], [-116, 22, 46, 7, 12], [-140, 30, 62, 8, 14]];
  ROWS.forEach(([z, h0, h1, w0, w1], r) => {
    let x = -165 - r * 14; const end = 165 + r * 14; let i = 0;
    while (x < end) {
      const k = r * 400 + i++, w = mix(w0, w1, hash(k, 1)), env2 = 0.62 + 0.38 * Math.sin(x * 0.031 + r * 1.7) * Math.cos(x * 0.013 - r), h = mix(h0, h1, Math.pow(hash(k, 2), 1.5)) * (0.72 + 0.45 * env2), d = mix(6, 10, hash(k, 3)), cx = x + w / 2;
      towers.push([cx, 0, z - hash(k, 4) * 6, w, h, d, hash(k, 5)]);
      if (hash(k, 6) > 0.52) towers.push([cx, h, z - 1.5, w * 0.62, h * 0.24, d * 0.6, hash(k, 5)]);
      if (hash(k, 6) > 0.80) towers.push([cx, h * 1.24, z - 1.8, w * 0.30, h * 0.14, d * 0.3, hash(k, 5)]);
      x += w + (hash(k, 7) < 0.25 ? 2 + 5 * hash(k, 8) : 0.4);
    }
  });
  const boxG = new THREE.BoxGeometry(1, 1, 1); boxG.translate(0, 0.5, 0);
  const city = new THREE.InstancedMesh(boxG, new THREE.ShaderMaterial({
    uniforms: U,
    vertexShader: "attribute float seed; varying vec3 vP, vN; varying float vS, vD, vTop; void main(){ vec4 w = instanceMatrix*vec4(position,1.0); vP = w.xyz; vN = normal; vS = seed; vTop = length(instanceMatrix[1].xyz)*(1.0-position.y); vec4 mv = modelViewMatrix*w; vD = -mv.z; gl_Position = projectionMatrix*mv; }",
    fragmentShader: `varying vec3 vP, vN; varying float vS, vD, vTop; ${DECL} ${NOISE} ${HAZE}
      void main(){ float side = abs(vN.x); vec3 wall = mix(vec3(0.0125,0.0120,0.034), vec3(0.030,0.018,0.034), vS); wall *= 0.75 + 0.5*smoothstep(0.0,1.0,vP.y/40.0); wall = mix(wall, vec3(0.034,0.015,0.040)*(0.5+0.8*vS), uDusk*0.8);
        vec3 c = wall * (side > 0.5 ? 1.5 : 1.0) + uSkyFlash*0.035;
        if(vN.y < 0.5){ vec2 cell = vec2(mix(0.72,1.25,fract(vS*7.3)), mix(1.05,1.45,fract(vS*3.7))); float own = 0.30 + 0.95*pow(fract(vS*61.0), 0.8); vec2 p = vec2(side > 0.5 ? vP.z : vP.x, vP.y - 0.9)/cell; vec2 id = floor(p); vec2 q = fract(p) - 0.5; vec2 fw = fwidth(p);
          float r1 = h21(id + floor(vS*97.0)*3.7), floorOn = h21(vec2(id.y, floor(vS*131.0)));
          float reach = smoothstep(0.0, 26.0, uWave - length(vP.xz*vec2(1.0,0.82)));
          float want = clamp((uCity*(0.40 + 0.75*floorOn) + 0.30*uParty*reach)*own, 0.0, 0.94); float on = smoothstep(want + 0.03, want - 0.03, r1);
          vec2 hw = vec2(0.24 + 0.16*fract(vS*11.0), 0.22 + 0.07*fract(vS*29.0)); vec2 m = smoothstep(hw + max(fw,0.02), hw - max(fw,0.02), abs(q)); float pane = m.x*m.y; pane = mix(pane, 4.0*hw.x*hw.y, clamp(max(fw.x,fw.y)*1.1 - 0.35, 0.0, 1.0));
          vec3 tone = r1*7.0 - floor(r1*7.0) < 0.74 ? vec3(1.0,0.56,0.22) : fract(r1*31.0) < 0.6 ? vec3(0.95,0.86,0.70) : vec3(0.42,0.62,1.0);
          float tw = 0.80 + 0.20*sin(uT*(0.6 + 2.2*fract(r1*53.0)) + r1*80.0); float hot = 0.42 + 0.75*fract(r1*19.0);
          c += tone * pane * on * hot * tw * (0.62 + 0.42*uParty*reach) * smoothstep(0.0,0.6,p.y) * smoothstep(0.35,0.8,vTop);
          c += vec3(1.0,0.62,0.26) * exp(-sq((uWave - length(vP.xz*vec2(1.0,0.82)))/7.0)) * pane * 0.7 * step(0.0,uWave);
          float crown = smoothstep(0.42,0.30,abs(vTop-0.42)) * step(0.72, fract(vS*17.0)); vec3 cc = fract(vS*23.0) < 0.5 ? vec3(1.0,0.60,0.24) : fract(vS*41.0) < 0.5 ? vec3(0.30,0.56,1.0) : vec3(1.0,0.26,0.42); c += cc * crown * 0.55 * (0.25 + 0.75*max(uCity, uParty)); }
        gl_FragColor = vec4(fogged(c, vD),1.0); }`,
  }), towers.length);
  { const o = new THREE.Object3D(), seed = []; towers.forEach(([x, y, z, w, h, d, s], i) => { o.position.set(x, y, z); o.scale.set(w, h, d); o.updateMatrix(); city.setMatrixAt(i, o.matrix); seed.push(s); }); city.geometry.setAttribute("seed", new THREE.InstancedBufferAttribute(new Float32Array(seed), 1)); }
  city.frustumCulled = false; scene.add(city);

  // the embankment and its trees, a dark line where the city meets the river
  const bank = new THREE.Mesh(new THREE.BoxGeometry(420, 2.0, 6).translate(0, 1.0, -77), new THREE.ShaderMaterial({ uniforms: U, vertexShader: "varying vec3 vP; varying float vD; void main(){ vP = position; vec4 mv = modelViewMatrix*vec4(position,1.0); vD = -mv.z; gl_Position = projectionMatrix*mv; }", fragmentShader: `varying vec3 vP; varying float vD; ${DECL} ${HAZE} void main(){ float l = exp(-sq((fract(vP.x/7.0)-0.5)*5.0))*smoothstep(0.0,2.0,vP.y); gl_FragColor = vec4(fogged(vec3(0.018,0.014,0.030) + vec3(1.0,0.55,0.22)*l*0.16, vD),1.0); }` }));
  scene.add(bank);

  // ---------- the bridge ----------
  const BZ = -58, BX0 = -104, BX1 = 92, TW = [-58, 46], DECK = 7.2, PANEL = 4;
  const chord = (x) => { const peak = 25.5, end = 9.4, mid = 12.4; if (x < TW[0]) return mix(end, peak, Math.pow(clamp((x - BX0) / (TW[0] - BX0)), 1.55)); if (x > TW[1]) return mix(end, peak, Math.pow(clamp((BX1 - x) / (BX1 - TW[1])), 1.55)); const m = (TW[0] + TW[1]) / 2, k = Math.abs(x - m) / (m - TW[0]); return mix(mid, peak, Math.pow(k, 2.3)); };
  const bars = [], lamps = [];
  const bar = (a, b, w) => bars.push([a, b, w]);
  for (const dz of [0, -4.6]) {
    const z = BZ + dz; let p = 0;
    for (let x = BX0; x < BX1 - 0.1; x += PANEL, p++) {
      const x2 = Math.min(BX1, x + PANEL), a = chord(x), b = chord(x2);
      bar([x, a, z], [x2, b, z], 0.62); bar([x, DECK, z], [x2, DECK, z], 0.8); bar([x, DECK, z], [x, a, z], 0.30);
      const right = p % 2 === 0; bar([right ? x : x2, DECK, z], [right ? x2 : x, right ? b : a, z], 0.26);
      if (dz === 0) { lamps.push([x, a + 0.45, z + 0.5, 0, x], [x + PANEL / 2, (a + b) / 2 + 0.45, z + 0.5, 0, x]); lamps.push([x, DECK - 0.7, z + 0.6, 1, x], [x + PANEL / 2, DECK - 0.7, z + 0.6, 1, x]); }
    }
  }
  for (const x of TW) for (const dz of [0, -4.6]) { bar([x - 1.6, 0, BZ + dz], [x, 26.5, BZ + dz], 1.25); bar([x + 1.6, 0, BZ + dz], [x, 26.5, BZ + dz], 1.25); }
  const steel = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), new THREE.ShaderMaterial({ uniforms: U,
    vertexShader: "varying vec3 vP, vN; varying float vD; void main(){ vec4 w = instanceMatrix*vec4(position,1.0); vP = w.xyz; vN = normalize(mat3(instanceMatrix)*normal); vec4 mv = modelViewMatrix*w; vD = -mv.z; gl_Position = projectionMatrix*mv; }",
    fragmentShader: `varying vec3 vP, vN; varying float vD; ${DECL} ${HAZE} void main(){ float up = exp(-max(vP.y-7.0,0.0)*0.085); vec3 wash = mix(vec3(0.46,0.13,0.52), vec3(1.0,0.42,0.14), 0.5+0.5*sin(vP.x*0.045 + uT*0.25)); vec3 c = vec3(0.012,0.012,0.028) + wash*(0.10+0.26*up)*(0.35 + 0.65*max(uCity,uParty))*(0.55+0.45*abs(vN.z)); c = mix(c, vec3(0.020,0.010,0.026) + wash*0.035, uDusk*0.75);
      c += vec3(1.0,0.66,0.30)*exp(-sq((uWave-length(vP.xz))/6.0))*0.8*step(0.0,uWave) + vec3(0.075,0.034,0.016)*uParty*step(length(vP.xz),uWave) + uSkyFlash*0.05; gl_FragColor = vec4(fogged(c,vD),1.0); }` }), bars.length);
  { const o = new THREE.Object3D(), d = new THREE.Vector3(), a3 = new THREE.Vector3(), b3 = new THREE.Vector3(), X = new THREE.Vector3(1, 0, 0); bars.forEach(([a, b, w], i) => { a3.set(...a); b3.set(...b); d.subVectors(b3, a3); const L = d.length(); o.position.addVectors(a3, b3).multiplyScalar(0.5); o.quaternion.setFromUnitVectors(X, d.normalize()); o.scale.set(L, w, w); o.updateMatrix(); steel.setMatrixAt(i, o.matrix); }); }
  steel.frustumCulled = false; scene.add(steel);
  for (const x of TW) { const pier = new THREE.Mesh(new THREE.BoxGeometry(9, 3.4, 9).translate(x, 1.7, BZ - 2.3), bank.material); scene.add(pier); }

  // ---------- points of light ----------
  const dot = softDot();
  const pts = (attrs, vs, fs, extra = {}) => {
    const g = new THREE.BufferGeometry(); for (const [k, v, n] of attrs) g.setAttribute(k, new THREE.Float32BufferAttribute(v, n));
    const m = new THREE.Points(g, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { ...U, map: { value: dot }, ...extra }, vertexShader: vs, fragmentShader: fs }));
    m.frustumCulled = false; scene.add(m); return m;
  };
  // the bridge's bulbs, the lamps along the bank
  const bank2 = []; for (let x = -190; x <= 190; x += 7) bank2.push([x + 3.5, 3.6, -73.6, 2, x]);
  const L = [...lamps, ...bank2];
  const bulbs = pts([["position", L.flatMap((l) => l.slice(0, 3)), 3], ["a", L.flatMap((l) => [l[3], l[4]]), 2]],
    "attribute vec2 a; uniform float uPx, uT, uCity, uParty, uWave, uDusk; varying vec3 vC; void main(){ float r = length(position.xz); float hit = step(0.0,uWave)*smoothstep(0.0,8.0,uWave-r); float on = a.x > 1.5 ? 1.0 : clamp(max((uCity-0.25)*1.7, hit), 0.0, 1.0); float tw = 0.78 + 0.22*sin(uT*3.0 + a.y*0.9); vC = (a.x < 0.5 ? vec3(1.0,0.74,0.38) : a.x < 1.5 ? vec3(1.0,0.36,0.20) : vec3(1.0,0.62,0.28)) * on * tw * (1.0 + 0.7*hit); vec4 mv = modelViewMatrix*vec4(position,1.0); gl_PointSize = max((a.x > 1.5 ? 2.5 : 1.55)*uPx/-mv.z, 1.5); gl_Position = projectionMatrix*mv; }",
    "uniform sampler2D map; varying vec3 vC; void main(){ float r = length(gl_PointCoord-0.5)*2.0; gl_FragColor = vec4(vC*(texture2D(map, gl_PointCoord).a*0.55 + smoothstep(0.30,0.12,r)*1.3), 1.0); }");

  // ---------- boats with a lamp ----------
  const boatG = (() => { const s = new THREE.Shape(); s.moveTo(-4.2, 1.15); s.quadraticCurveTo(-3.0, 0.42, -1.4, 0.40); s.lineTo(1.6, 0.40); s.quadraticCurveTo(3.4, 0.45, 4.8, 1.5); s.quadraticCurveTo(3.2, -0.05, 1.6, -0.05); s.lineTo(-1.6, -0.05); s.quadraticCurveTo(-3.2, 0, -4.2, 1.15); return new THREE.ExtrudeGeometry(s, { depth: 1.3, bevelEnabled: false, curveSegments: 10 }).translate(0, 0.05, -0.65); })();
  const hoodG = new THREE.CylinderGeometry(0.95, 0.95, 2.6, 16, 1, true, -Math.PI / 2, Math.PI).rotateZ(Math.PI / 2).rotateX(-Math.PI / 2).translate(-0.8, 0.42, 0);
  const boatM = new THREE.MeshBasicMaterial({ color: new THREE.Color(0.011, 0.009, 0.018), side: THREE.DoubleSide }), boats = [];
  for (const [x, z, s, v] of [[-27, -24, 1.0, 0.24], [24, -34, 1.1, -0.2], [-6, -46, 1.1, 0.16]]) {
    const g = new THREE.Group(); g.add(new THREE.Mesh(boatG, boatM), new THREE.Mesh(hoodG, boatM)); const lamp = new THREE.Sprite(new THREE.SpriteMaterial({ map: dot, color: new THREE.Color("#ffb45a").multiplyScalar(1.7), blending: THREE.AdditiveBlending, transparent: true, depthWrite: false })); lamp.position.set(1.4, 1.35, 0); lamp.scale.setScalar(2.6); g.add(lamp);
    g.scale.set(v > 0 ? s : -s, s, s); g.userData = { x, z, v }; scene.add(g); boats.push(g);
  }

  // ---------- sky lanterns ----------
  const NL = light ? 46 : 84, lp = [], la = []; for (let i = 0; i < NL; i++) { lp.push(mix(-78, 78, hash(i, 61)), hash(i, 62) * 50, mix(-70, -8, Math.pow(hash(i, 63), 0.7))); la.push(hash(i, 64), 0.75 + 0.6 * hash(i, 65), hash(i, 66) * TAU); }
  pts([["position", lp, 3], ["a", la, 3]],
    "attribute vec3 a; uniform float uT, uPx, uLan; varying float vA; void main(){ vec3 p = position; float h = mod(p.y + uT*(0.42+0.3*a.x), 50.0); p.y = h + 2.5; p.x += sin(uT*0.23 + a.z)*1.6 + h*0.10; vA = step(a.x, uLan)*smoothstep(0.0,3.0,h)*smoothstep(50.0,34.0,h)*(0.82+0.18*sin(uT*5.0+a.z*9.0)); vec4 mv = modelViewMatrix*vec4(p,1.0); gl_PointSize = a.y*2.5*uPx/-mv.z; gl_Position = projectionMatrix*mv; }",
    "uniform sampler2D map; varying float vA; void main(){ vec4 c = texture2D(map, gl_PointCoord); gl_FragColor = vec4(c.rgb*c.a*vA*0.95,1.0); }", { map: { value: lanternTexture() } });

  // ---------- fireworks: flowers of light ----------
  // each one: when, where, how big, colour, kind (0 round, 1 willow, 2 ring); after the first round they go on at their own pace
  const C = { gold: [1.0, 0.50, 0.11], rose: [1.0, 0.09, 0.20], sky: [0.09, 0.36, 1.0], mint: [0.08, 0.85, 0.42], pearl: [1.0, 0.70, 0.40], violet: [0.50, 0.14, 1.0], ember: [1.0, 0.24, 0.05] };
  const SHELLS = [
    [5.95, 8, 33, -66, 15, C.gold, 0], [6.35, -30, 29, -70, 12, C.rose, 0], [6.55, 38, 31, -72, 13, C.sky, 2], [6.95, -8, 38, -78, 16, C.pearl, 1], [7.3, 24, 38, -76, 13, C.violet, 0], [7.65, -46, 36, -80, 14, C.gold, 1],
    [8.0, 50, 27, -70, 11, C.mint, 0], [8.5, 14, 35, -74, 16, C.gold, 1], [9.1, 40, 37, -80, 14, C.rose, 0], [9.7, -22, 40, -84, 13, C.sky, 0], [10.4, 26, 32, -70, 13, C.ember, 2], [11.1, 4, 39, -80, 15, C.pearl, 0], [11.9, 48, 35, -78, 15, C.gold, 1], [12.7, -40, 39, -86, 13, C.violet, 0], [13.5, 30, 38, -78, 14, C.mint, 0], [14.2, 12, 31, -70, 12, C.rose, 2],
  ];
  const LOOP = 9.2, FIRST = 5.95;
  const N1 = light ? 120 : 230, TR = light ? 3 : 5, fpos = [], fa = [], fb = [], fc = [];
  SHELLS.forEach(([at, x, y, z, R, c, kind], s) => { for (let i = 0; i < N1; i++) {
    let dx, dy, dz; if (kind === 2) { const a = (i / N1) * TAU; if (i % 3) { dx = Math.cos(a); dy = Math.sin(a) * 0.34 + Math.cos(a) * 0.22; dz = Math.sin(a) * 0.9; } else { const u = 1 - 2 * ((i + 0.5) / N1), q = Math.sqrt(1 - u * u); dx = Math.cos(i * 2.39996) * q * 0.5; dy = u * 0.5; dz = Math.sin(i * 2.39996) * q * 0.5; } } else { const u = 1 - 2 * ((i + 0.5) / N1), a = i * 2.39996, q = Math.sqrt(1 - u * u); dx = Math.cos(a) * q; dy = u; dz = Math.sin(a) * q; }
    const v = R * (kind === 2 ? 0.92 : 0.80 + 0.24 * hash(i, s + 70)), tint = kind !== 1 && i % 6 === 0 ? [1, 0.80, 0.52] : c;
    for (let j = 0; j < TR; j++) { fpos.push(x, y, z); fa.push(dx * v, dy * v, dz * v); fb.push(at, j / TR, kind, hash(i, s + 71)); fc.push(...tint); }
  } });
  const flowers = pts([["position", fpos, 3], ["a", fa, 3], ["b", fb, 4], ["c", fc, 3]],
    `attribute vec3 a, c; attribute vec4 b; uniform float uT, uPx, uParty; varying vec3 vC; varying float vA; void main(){
      float t = uT - b.x; t = t > ${LOOP.toFixed(1)} ? mod(t, ${LOOP.toFixed(1)}) : t; float willow = step(0.5,b.z)*step(b.z,1.5); float life = mix(2.1, 3.3, willow) * (0.8 + 0.35*b.w); float age = t - b.y*mix(0.20,0.42,willow); float k = age/life;
      float dr = (1.0-exp(-max(age,0.0)*2.5)); vec3 p = position + a*dr - vec3(0.0, mix(1.15,1.7,willow)*age*age, 0.0);
      float fade = pow(1.0-clamp(k,0.0,1.0), mix(1.5,1.15,willow)); vA = step(0.0,age)*step(k,1.0)*step(0.5,uParty)*fade*(1.0-0.80*b.y)*(k > 0.55 ? 0.55+0.45*sin(uT*34.0+b.w*90.0) : 1.0);
      vC = mix(vec3(1.0,0.93,0.80), mix(c, vec3(1.0,0.50,0.15), willow*clamp(k*1.3,0.0,1.0)), smoothstep(0.0,0.09,k)); vec4 mv = modelViewMatrix*vec4(p,1.0); gl_PointSize = max((1.45 - 0.7*b.y)*uPx/-mv.z, 1.3); gl_Position = projectionMatrix*mv; }`,
    "varying vec3 vC; varying float vA; void main(){ float r = length(gl_PointCoord-0.5)*2.0; gl_FragColor = vec4(vC*(smoothstep(0.46,0.05,r)*1.05 + pow(max(0.0,1.0-r),2.0)*0.42)*vA, 1.0); }");
  // the light each one throws on the sky, the water and the abacus
  const flash = U.uSkyFlash.value, tmpC = new THREE.Color();
  const flashAt = (t, on) => { flash.setRGB(0, 0, 0); if (!on) return; for (const [at, , , , R, c] of SHELLS) { let s = t - at; if (s < 0) continue; if (s > LOOP) s %= LOOP; const k = Math.min(1, s * 14) * Math.exp(-s * 2.3) * (R / 15) * 0.55; flash.add(tmpC.setRGB(...c).multiplyScalar(k)); } };

  // ---------- the abacus ----------
  const abacus = new THREE.Group(); scene.add(abacus);
  const lacquer = new THREE.MeshStandardMaterial({ color: "#6a1016", roughness: 0.30, metalness: 0.10, envMapIntensity: 0.75 }), gold = new THREE.MeshStandardMaterial({ color: "#ffc45e", roughness: 0.22, metalness: 1, envMapIntensity: 1.1 }), stone = new THREE.MeshStandardMaterial({ color: "#2a2338", roughness: 0.55, metalness: 0.15, envMapIntensity: 0.55 });
  const FW = 4.55, IW = 4.0, D = 0.9;
  const ringShape = (x0, y0, x1, y1, r, hole) => { const s = new THREE.Shape(), rr = (p, a, b, c, d, q) => { p.moveTo(a + q, b); p.lineTo(c - q, b); p.quadraticCurveTo(c, b, c, b + q); p.lineTo(c, d - q); p.quadraticCurveTo(c, d, c - q, d); p.lineTo(a + q, d); p.quadraticCurveTo(a, d, a, d - q); p.lineTo(a, b + q); p.quadraticCurveTo(a, b, a + q, b); }; rr(s, x0, y0, x1, y1, r); const h = new THREE.Path(); rr(h, ...hole); s.holes.push(h); return s; };
  const frame = new THREE.Mesh(new THREE.ExtrudeGeometry(ringShape(-FW, BASE, FW, TOPY, 0.42, [-IW, IN0, IW, IN1, 0.10]), { depth: D * 2 - 0.2, bevelEnabled: true, bevelSize: 0.10, bevelThickness: 0.10, bevelSegments: 3, curveSegments: 8 }).translate(0, 0, -D + 0.1), lacquer); abacus.add(frame);
  // gold lines inlaid along the frame, front and back
  for (const z of [D + 0.012, -D - 0.012]) { const line = new THREE.Mesh(new THREE.ShapeGeometry(ringShape(-FW + 0.16, BASE + 0.16, FW - 0.16, TOPY - 0.16, 0.30, [-FW + 0.23, BASE + 0.23, FW - 0.23, TOPY - 0.23, 0.25]), 8), gold); line.position.z = z; if (z < 0) line.rotation.y = Math.PI; abacus.add(line); }
  const beam = new THREE.Mesh(new THREE.BoxGeometry(IW * 2, 0.34, D * 1.3), lacquer); beam.position.y = BEAM; abacus.add(beam);
  for (const s of [-1, 1]) { const e = new THREE.Mesh(new THREE.BoxGeometry(IW * 2, 0.05, 0.03), gold); e.position.set(0, BEAM + s * 0.12, D * 0.65 + 0.01); abacus.add(e); }
  const rodG = new THREE.CylinderGeometry(0.085, 0.085, IN1 - IN0, 14); RODS.forEach((x) => { const r = new THREE.Mesh(rodG, gold); r.position.set(x, (IN0 + IN1) / 2, 0); abacus.add(r); const pip = new THREE.Mesh(new THREE.SphereGeometry(0.075, 14, 10), new THREE.MeshBasicMaterial({ color: new THREE.Color(1.5, 1.15, 0.6) })); pip.position.set(x, BEAM, D * 0.65 + 0.03); abacus.add(pip); });
  // a bead: two cones and a rim, each with its own crisp edge
  const beadG = (() => { const P = [[0.12, -0.41], [0.34, -0.41], [0.80, -0.055], [0.80, 0.055], [0.34, 0.41], [0.12, 0.41]], pos = [], nor = [], idx = [], seg = light ? 28 : 48; for (let k = 0; k < P.length - 1; k++) { const [r0, y0] = P[k], [r1, y1] = P[k + 1], l = Math.hypot(r1 - r0, y1 - y0), nr = (y1 - y0) / l, ny = -(r1 - r0) / l, b = pos.length / 3; for (let i = 0; i <= seg; i++) { const a = (i / seg) * TAU, c = Math.cos(a), s = Math.sin(a); pos.push(c * r0, y0, s * r0, c * r1, y1, s * r1); nor.push(c * nr, ny, s * nr, c * nr, ny, s * nr); if (i < seg) { const q = b + i * 2; idx.push(q, q + 1, q + 2, q + 2, q + 1, q + 3); } } } const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3)); g.setIndex(idx); return g; })();
  const beads = []; const glowBack = [];
  RODS.forEach((x, r) => { for (const [kind, i] of [["up", 0], ["down", 0], ["down", 1], ["down", 2], ["down", 3]]) {
    const tone = kind === "up" ? "#ffb414" : "#ff6a12", m = new THREE.MeshStandardMaterial({ color: tone, roughness: 0.24, metalness: 0.05, envMapIntensity: 0.7, emissive: new THREE.Color(kind === "up" ? "#ff9c08" : "#ff4a06"), emissiveIntensity: 0, side: THREE.DoubleSide });
    // lit from within: brightest where you look straight into it
    m.onBeforeCompile = (s) => { s.fragmentShader = s.fragmentShader.replace("#include <emissivemap_fragment>", "#include <emissivemap_fragment>\n totalEmissiveRadiance *= 0.16 + 1.15*pow(clamp(abs(dot(normalize(vNormal), normalize(vViewPosition))),0.0,1.0), 2.6);"); };
    const b = new THREE.Mesh(beadG, m); b.position.set(x, beadY(kind, i, false), 0); abacus.add(b);
    const h = new THREE.Sprite(new THREE.SpriteMaterial({ map: dot, color: new THREE.Color(kind === "up" ? "#ffb52e" : "#ff7a26"), blending: THREE.AdditiveBlending, transparent: true, depthWrite: false, opacity: 0 })); h.scale.set(3.6, 2.7, 1); abacus.add(h); glowBack.push(h);
    beads.push({ b, h, r, kind, i, x });
  } });
  // the steps it stands on, with the year in lights
  const step1 = new THREE.Mesh(new THREE.BoxGeometry(10.6, 1.45, 3.2).translate(0, 1.0, 0), stone), step0 = new THREE.Mesh(new THREE.BoxGeometry(12.2, 0.42, 4.6).translate(0, 0.21, 0), stone); abacus.add(step1, step0);
  for (const [w, y, z] of [[10.6, 1.70, 1.61], [12.2, 0.40, 2.31]]) { const e = new THREE.Mesh(new THREE.BoxGeometry(w, 0.05, 0.03), gold); e.position.set(0, y, z); abacus.add(e); }
  const digitMap = canvasTexture(128, 128 * 11, (g) => { g.fillStyle = "#fff"; g.textAlign = "center"; g.textBaseline = "middle"; g.font = '800 128px "Gabarito", "Segoe UI", sans-serif'; for (let d = 0; d <= 10; d++) g.fillText(String(d % 10), 64, 128 * d + 70); });
  const plates = RODS.map((x) => { const m = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { map: { value: digitMap }, d: { value: 0 }, hot: { value: 0 } }, vertexShader: "varying vec2 vU; void main(){ vU = uv; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }", fragmentShader: "uniform sampler2D map; uniform float d, hot; varying vec2 vU; void main(){ float v = (d + 1.0 - vU.y)/11.0; float a = texture2D(map, vec2(vU.x, 1.0 - v)).a * smoothstep(0.0,0.10,vU.y)*smoothstep(1.0,0.90,vU.y); gl_FragColor = vec4(mix(vec3(1.0,0.62,0.26)*0.92, vec3(1.0,0.86,0.52)*1.5, hot), a); }" }); const p = new THREE.Mesh(new THREE.PlaneGeometry(1.16, 1.16), m); p.position.set(x, 1.03, 1.625); abacus.add(p); return m; });

  // its lights
  scene.add(new THREE.HemisphereLight("#6a6cff", "#1a0d20", 0.42));
  const key = new THREE.DirectionalLight("#b9c4ff", 0.75); key.position.set(-8, 12, 14); scene.add(key);
  const rim = new THREE.DirectionalLight("#ff9a5a", 0.9); rim.position.set(9, 5, -8); scene.add(rim);
  const sky2 = new THREE.DirectionalLight("#ffffff", 0); sky2.position.set(3, 14, 6); scene.add(sky2);
  const warm = new THREE.PointLight("#ff9a40", 0, 30, 1.6); warm.position.set(0, 4.5, 5); scene.add(warm);

  // the light that opens behind it
  const sprite = (map, color, z) => { const s = new THREE.Sprite(new THREE.SpriteMaterial({ map, color: new THREE.Color(color), blending: THREE.AdditiveBlending, transparent: true, depthWrite: false, opacity: 0 })); s.position.set(0, 6, z); scene.add(s); return s; };
  const halo = sprite(dot, "#ff9d45", -3), rays = sprite(rayTexture(), "#ffc27a", -4), spark = sprite(dot, "#ffe2b0", 1.4), ring3 = [];
  // gold dust from the bead
  const NS = light ? 380 : 800, bd = [], ba = []; for (let i = 0; i < NS; i++) { const a = hash(i, 91) * TAU, u = hash(i, 92) * 1.8 - 0.8, s = Math.sqrt(Math.max(0, 1 - u * u)), v = 1.6 + 7.5 * Math.pow(hash(i, 93), 1.5); bd.push(Math.cos(a) * s * v, u * v * 0.8 + 1.0, Math.abs(Math.sin(a) * s * v) * 0.8 + 0.3); ba.push(1.5 + 3.4 * hash(i, 94), 0.6 + 1.4 * hash(i, 95), hash(i, 96)); }
  const src = beads.find((b) => { const f = beadOn(FROM[b.r], b.kind, b.i), t = beadOn(TO[b.r], b.kind, b.i); return f !== t && t; }) || beads[0], srcY = beadY(src.kind, src.i, true);
  pts([["position", bd, 3], ["a", ba, 3]],
    `attribute vec3 a; uniform float uT, uPx; varying float vA; void main(){ float t = uT - ${T.click.toFixed(2)}; float k = t/a.x; vA = step(0.0,t)*step(k,1.0)*pow(1.0-clamp(k,0.0,1.0),1.3)*(0.55+0.45*sin(uT*14.0+a.z*60.0)); float dr = (1.0-exp(-t*1.6))/1.6; vec3 p = vec3(${src.x.toFixed(2)},${srcY.toFixed(2)},0.6) + position*dr - vec3(0,0.62*t*t*0.5,0); p.y = max(p.y, 0.05); vec4 mv = modelViewMatrix*vec4(p,1.0); gl_PointSize = a.y*0.15*uPx/-mv.z; gl_Position = projectionMatrix*mv; }`,
    "varying float vA; void main(){ float r = length(gl_PointCoord-0.5)*2.0; gl_FragColor = vec4(vec3(1.0,0.72,0.34)*(smoothstep(0.4,0.0,r)*2.4+pow(max(0.0,1.0-r),2.2)*0.6)*vA,1.0); }");

  // ---------- the river ----------
  // a true reflection: the world is drawn once more from under the water, small, and the ripples bend it
  const RS = light ? 0.34 : 0.5, mirror = new THREE.WebGLRenderTarget(8, 8, { type: THREE.HalfFloatType }), below = new THREE.PerspectiveCamera(), Uw = { ...U, map: { value: mirror.texture }, uRes: { value: new THREE.Vector2(1, 1) } };
  const water = new THREE.Mesh(new THREE.PlaneGeometry(900, 520, 1, 1).rotateX(-Math.PI / 2).translate(0, 0, -160), new THREE.ShaderMaterial({ uniforms: Uw,
    vertexShader: "varying vec3 vP; varying vec4 vS; void main(){ vP = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); vS = gl_Position; }",
    fragmentShader: `varying vec3 vP; varying vec4 vS; uniform sampler2D map; ${DECL} ${NOISE} ${HAZE}
      float wave(vec2 p){ return vn(p*vec2(0.55,1.3) + vec2(uT*0.10, uT*0.42)) + 0.5*vn(p*vec2(1.3,3.1) - vec2(uT*0.22, uT*0.55)) + 0.25*vn(p*vec2(3.1,7.0) + vec2(uT*0.3,-uT*0.7)); }
      void main(){ vec3 v = cameraPosition - vP; float d = length(v); v /= d; vec2 p = vP.xz; float e = 0.06 + d*0.004; float h = wave(p); vec2 n = vec2(wave(p+vec2(e,0.0)) - h, wave(p+vec2(0.0,e)) - h)/e; float calm = 1.0/(1.0 + d*0.055); n *= 0.16 + 0.34*calm;
        vec2 s = vS.xy/vS.w*0.5 + 0.5; vec2 uv = vec2(1.0 - s.x, s.y); vec2 off = vec2(-n.x*0.030, n.y*0.085)*(0.35 + 0.9*calm);
        float smear = 0.012 + 0.030*smoothstep(10.0,70.0,d); vec3 r = vec3(0.0); float w = 0.0; for(int i=0;i<7;i++){ float k = (float(i) - 3.0)/3.0; float g = exp(-k*k*1.6); vec2 q = uv + off + vec2(0.0, k*smear + 0.006*(h21(gl_FragCoord.xy + float(i)) - 0.5)); q = abs(q); q = 1.0 - abs(1.0 - q); r += texture2D(map, q).rgb*g; w += g; } r /= w;
        float f = 0.32 + 0.68*pow(1.0 - clamp(v.y + n.y*0.25, 0.0, 1.0), 3.4); vec3 deep = mix(vec3(0.0035,0.0055,0.020), vec3(0.020,0.010,0.034), uDusk); vec3 c = mix(deep, min(r, vec3(3.0)), f*0.92);
        float R = length(p); float ring = R - uWave; float band = exp(-ring*ring/(3.0 + max(uWave,0.0)*0.45)) + 0.25*exp(-max(-ring,0.0)*0.07)*step(ring,0.0); c += vec3(1.0,0.60,0.24)*band*step(0.0,uWave)*exp(-max(uWave,0.0)*0.020)*(0.16 + 1.1*smoothstep(0.75,1.35,h))*0.55;
        float gl = smoothstep(1.28,1.55,h)*smoothstep(60.0,10.0,d); c += (vec3(0.28,0.26,0.50) + uSkyFlash*1.2 + vec3(0.9,0.45,0.18)*uParty*exp(-R/14.0))*gl*0.20;
        gl_FragColor = vec4(mix(c, haze(), 0.65*(1.0 - exp(-pow(max(d-60.0,0.0)/210.0,1.4)))),1.0); }` }));
  scene.add(water);
  function reflect() {
    camera.updateMatrixWorld(); below.position.copy(camera.position); below.position.y *= -1; below.up.set(0, -1, 0); below.lookAt(look.x, -look.y, look.z);
    below.projectionMatrix.copy(camera.projectionMatrix); below.projectionMatrix.elements[8] *= -1; below.projectionMatrixInverse.copy(below.projectionMatrix).invert();
    const px = U.uPx.value, was = renderer.getRenderTarget(), auto = scene.background; water.visible = false; U.uPx.value = px * (mirror.height / PXH);
    renderer.setRenderTarget(mirror); renderer.clear(); renderer.render(scene, below); renderer.setRenderTarget(was); water.visible = true; U.uPx.value = px; scene.background = auto;
  }

  // ---------- the camera ----------
  // [t, angle, distance, height, looking at height, sideways look, how far the final framing has set in]
  const KEYS = [[0, -0.50, 41, 1.5, 7.2, -7.5, 0], [1.6, -0.36, 32, 1.9, 6.6, -4.0, 0], [3.2, -0.12, 19, 3.6, 5.9, -0.4, 0], [4.7, 0.10, 11.0, 4.6, 5.2, 2.3, 0], [5.5, 0.13, 9.6, 4.7, 5.05, 2.75, 0], [6.0, 0.12, 9.9, 4.7, 5.15, 2.6, 0], [8.5, -0.10, 33, 3.0, 8.3, 0, 1], [16, -0.04, 34, 3.1, 8.4, 0, 1], [60, 0.02, 34.6, 3.1, 8.4, 0, 1]];
  const sample = (t) => { let i = 0; while (i < KEYS.length - 2 && t > KEYS[i + 1][0]) i++; const a = KEYS[i], b = KEYS[i + 1], p = KEYS[Math.max(0, i - 1)], n = KEYS[Math.min(KEYS.length - 1, i + 2)], h = b[0] - a[0], u = clamp((t - a[0]) / h), u2 = u * u, u3 = u2 * u; return a.map((_, j) => { if (j === 0) return t; const slope = (x, y, z) => { const l = (y[j] - x[j]) / (y[0] - x[0] || 1), r = (z[j] - y[j]) / (z[0] - y[0] || 1); return l * r <= 0 ? 0 : (2 * l * r) / (l + r); }; const m0 = i === 0 ? (b[j] - a[j]) / h : slope(p, a, b), m1 = slope(a, b, n); return (2 * u3 - 3 * u2 + 1) * a[j] + (u3 - 2 * u2 + u) * h * m0 + (-2 * u3 + 3 * u2) * b[j] + (u3 - u2) * h * m1; }); };
  let W = 1, H = 1, PXH = 1, view = null, stage = null;
  const look = new THREE.Vector3(), CROWN = new THREE.Vector3(0, TOPY + 0.1, 0), FOOT = new THREE.Vector3(0, 0, 2.3);
  function place(t) {
    const asp = W / H, portrait = asp < 0.95, k = sample(t);
    let [, a, r, y, ly, lx, fin] = k; fin = clamp(fin);
    r *= portrait ? mix(mix(1.15, 1.7, clamp((0.75 - asp) / 0.3)), mix(1.0, 1.34, clamp((0.8 - asp) / 0.34)), fin) : 1; if (portrait && lx < 0) lx *= 0.2;
    if (view) { a = view.a; r = view.r; y = view.y; ly = view.ly; lx = view.lx || 0; }
    camera.position.set(Math.sin(a) * r, Math.max(0.6, y), Math.cos(a) * r);
    look.set(lx * Math.cos(a), ly, -lx * Math.sin(a)); camera.lookAt(look);
    camera.fov = view?.fov || 35; camera.aspect = asp;
    // the wish has its own place: beside the abacus on a wide screen, under it on a tall one
    const sx = view ? (view.sx || 0) : portrait ? 0 : -0.205 * fin * clamp((asp - 0.95) / 0.5), sy = view ? (view.sy || 0) : portrait ? mix(0.02, 0.155, fin) : 0;
    if (portrait && !view) return frameAbove(camera, W, H, sy, fin, CROWN, FOOT, 0.13);
    if (sx || sy) camera.setViewOffset(W, H, sx * W, sy * H, W, H); else camera.clearViewOffset();
    camera.updateProjectionMatrix();
  }

  function update(t) {
    // a stage asked for by name holds still where the pictures of that day are taken
    const day = stage ? stage === "day" : t >= T.click, go = stage ? (day ? 1 : 0) : clamp((t - T.click + 0.34) / 0.34), since = stage ? (day ? 30 : -1) : t - T.click;
    const party = stage ? (day ? 1 : 0) : smooth(0, 0.9, since), build2 = stage ? 0 : smooth(2.6, T.click, t) * (1 - smooth(0, 0.6, since));
    U.uT.value = t; U.uDusk.value = stage === "dusk" ? 1 : 0; U.uCity.value = stage === "dusk" ? 0.30 : 0.5; U.uParty.value = party; U.uLan.value = stage === "dusk" ? 0 : stage === "eve" ? 0.34 : mix(0.16, 1, smooth(0.4, 5, since)); if (view?.lanterns !== undefined) U.uLan.value = view.lanterns;
    U.uWave.value = since > 0.04 ? Math.min(400, (since - 0.04) * 30 + Math.pow(since, 1.7) * 12) : -20;
    place(t);
    // three slow heartbeats of light before the bead moves
    const beat = stage ? 0 : [3.1, 3.9, 4.7].reduce((s, b) => s + (t > b ? Math.exp(-(t - b) * 5.5) * Math.min(1, (t - b) * 24) : 0), 0), hit = stage ? 0 : since > 0 ? Math.exp(-since * 3.2) : 0;
    const e = go * go * (3 - 2 * go);
    for (const q of beads) {
      const f = beadOn(FROM[q.r], q.kind, q.i) ? 1 : 0, g = beadOn(TO[q.r], q.kind, q.i) ? 1 : 0, on = mix(f, g, e), y0 = beadY(q.kind, q.i, !!f), y1 = beadY(q.kind, q.i, !!g), mover = f !== g;
      q.b.position.y = mix(y0, y1, e) + (mover && since > 0 && since < 0.3 ? Math.sin(since * 34) * 0.03 * Math.exp(-since * 12) : 0); q.b.rotation.y = q.x + (mover ? e * 1.4 : 0);
      const lit = on * (0.82 + 0.25 * party + 0.55 * beat + 0.9 * hit + (mover && !stage ? 0.9 * Math.exp(-Math.max(0, since) * 1.1) : 0)) + (mover && !stage ? build2 * 0.30 * (1 - on) : 0);
      q.b.material.emissiveIntensity = lit * 0.92; q.b.material.envMapIntensity = mix(0.42, 0.95, on); q.b.material.color.set(q.kind === "up" ? "#ffb414" : "#ff6a12").multiplyScalar(mix(0.40, 1, on));
      q.h.position.set(q.x, q.b.position.y, -0.9); q.h.material.opacity = on * (0.20 + 0.12 * party + 0.18 * beat) + (mover ? hit * 0.35 : 0);
    }
    plates.forEach((m, r) => { const d0 = FROM[r]; let d1 = TO[r]; if (d1 < d0) d1 += 10; m.uniforms.d.value = mix(d0, d1, smooth(0, 1, e)) % 10; m.uniforms.hot.value = clamp(party * 0.8 + hit + beat * 0.4 + (stage === "eve" ? 0.12 : 0)); });
    flashAt(t, party > 0.5);
    const fl = stage ? flash.setRGB(0.05, 0.03, 0.02) && 0 : hit; sky2.color.copy(flash); sky2.intensity = flash.r + flash.g + flash.b > 0.01 ? 1.5 : 0;
    key.intensity = stage === "dusk" ? 1.0 : 0.75; key.color.set(stage === "dusk" ? "#ffb9a0" : "#b9c4ff"); rim.intensity = stage === "dusk" ? 2.6 : 0.9 + party * 0.4; warm.intensity = 6 + 8 * beat + 14 * party + 60 * fl;
    halo.material.opacity = 0.05 + 0.10 * party + 0.32 * hit + 0.08 * beat; const hz = mix(20, 26, party) + hit * 14; halo.scale.set(hz, hz * 0.9, 1);
    rays.material.opacity = party * (0.085 + 0.02 * Math.sin(t * 0.9)) + hit * 0.28; const rz = mix(20, 58, smooth(0, 1.6, stage ? 9 : since)); rays.scale.set(rz, rz, 1); rays.material.rotation = t * 0.025;
    spark.position.set(src.x, src.b.position.y, 1.3); spark.material.opacity = stage ? 0 : hit * 0.85 + build2 * 0.10; const sz = 2.2 + hit * 10; spark.scale.set(sz * 1.5, sz, 1);
    for (const g of boats) { g.position.set(g.userData.x + g.userData.v * t, 0.05 * Math.sin(t * 1.1 + g.userData.x), g.userData.z); g.rotation.z = 0.02 * Math.sin(t * 0.9 + g.userData.z); }
    if (abacus.visible !== !view?.noAbacus) abacus.visible = !view?.noAbacus;
    reflect();
  }
  function resize(w, h, pr) { W = w; H = h; PXH = Math.max(1, h * pr); U.uPx.value = PXH / (2 * Math.tan(THREE.MathUtils.degToRad(17.5))); const rh = Math.max(2, Math.round(Math.min(PXH, 1100) * RS)); mirror.setSize(Math.max(2, Math.round(rh * w / h)), rh); }
  // where the bridge's bulbs sit on the screen, for the sign-in page (tools only)
  const project = () => { const c = new THREE.Vector3(), out = []; camera.updateMatrixWorld(); for (const [x, y, z, k] of lamps) { if (k !== 0) continue; c.set(x, y, z).project(camera); if (Math.abs(c.x) < 1 && Math.abs(c.y) < 1) out.push([+((c.x + 1) / 2).toFixed(4), +((1 - c.y) / 2).toFixed(4)]); } return out; };
  return { scene, camera, update, resize, busy: T.click + 1.6, bloom: { strength: 0.30, radius: 0.62, threshold: 0.92 }, exposure: 1.06, setView: (v) => { view = v; if (v && "stage" in v) stage = v.stage; const low = v?.low; city.scale.y = low?.[0] ?? 1; steel.scale.y = bulbs.scale.y = low?.[1] ?? 1; flowers.position.y = low?.[2] ?? 0; }, project };
}
