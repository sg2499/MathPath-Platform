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

const { swarm, mirrorOf } = await import(new URL(`./kit.js${new URL(import.meta.url).search}`, import.meta.url).href);

// A short film in three shots, cut on the bars of its music (88 beats a minute): over the river to
// the abacus; close on the one bead, three drum beats, and it clicks up on the fourth; then on the
// next downbeat the wide shot, with the lights running through the city and the first burst.
const BEAT = 60 / 88, BAR = 4 * BEAT, CUT = BAR, NEW = 2 * BAR;
export const T = { click: NEW - BEAT, wave: NEW, title: NEW + BAR, line: NEW + BAR + 0.75, actions: NEW + 1.5 * BAR };
export const LOOK = { a: "#fffdf3", b: "#ffd772", c: "#ff9a4a", glow: "#ffb65c", shade: "39%", film: true };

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
const HAZE = `vec3 haze(){ return mix(vec3(0.012,0.018,0.070), vec3(0.150,0.052,0.088), uDusk) + uSkyFlash*0.008 + vec3(0.010,0.004,0.008)*uParty; }
  vec3 fogged(vec3 c, float d){ float f = 1.0 - exp(-pow(max(d - 60.0, 0.0) / 260.0, 1.4)); return mix(c, haze()*0.62, f*0.62); }`;

function canvasTexture(w, h, paint, srgb = true) {
  const cv = document.createElement("canvas"); cv.width = w; cv.height = h;
  paint(cv.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(cv);
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}
const softDot = () => canvasTexture(128, 128, (g) => {
  const r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  r.addColorStop(0, "rgba(255,255,255,1)"); r.addColorStop(0.18, "rgba(255,255,255,.55)"); r.addColorStop(0.5, "rgba(255,255,255,.12)"); r.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = r; g.fillRect(0, 0, 128, 128);
});
// a paper sky lantern, lit from inside
const lanternTexture = () => canvasTexture(256, 256, (g) => {
  const halo = g.createRadialGradient(128, 136, 40, 128, 136, 122); halo.addColorStop(0, "rgba(255,150,60,.16)"); halo.addColorStop(1, "rgba(255,140,50,0)"); g.fillStyle = halo; g.fillRect(0, 0, 256, 256);
  const path = () => { g.beginPath(); g.moveTo(92, 190); g.bezierCurveTo(64, 140, 66, 82, 102, 68); g.quadraticCurveTo(128, 58, 154, 68); g.bezierCurveTo(190, 82, 192, 140, 164, 190); g.closePath(); };
  const body = g.createLinearGradient(0, 62, 0, 190); body.addColorStop(0, "#a83c10"); body.addColorStop(0.45, "#f07a24"); body.addColorStop(0.8, "#ffc25e"); body.addColorStop(1, "#fff3c4"); g.fillStyle = body; path(); g.fill();
  g.save(); path(); g.clip(); const side = g.createLinearGradient(66, 0, 190, 0); side.addColorStop(0, "rgba(90,20,0,.50)"); side.addColorStop(0.3, "rgba(90,20,0,0)"); side.addColorStop(0.7, "rgba(90,20,0,0)"); side.addColorStop(1, "rgba(90,20,0,.50)"); g.fillStyle = side; g.fillRect(0, 0, 256, 256);
  g.strokeStyle = "rgba(120,40,5,.45)"; g.lineWidth = 2.5; for (const x of [-34, -12, 12, 34]) { g.beginPath(); g.moveTo(128 + x * 0.7, 62); g.quadraticCurveTo(128 + x * 1.75, 120, 128 + x * 0.95, 190); g.stroke(); } g.restore();
  g.strokeStyle = "#6e2a0a"; g.lineWidth = 5; g.beginPath(); g.moveTo(91, 190); g.lineTo(165, 190); g.stroke(); const fl = g.createRadialGradient(128, 184, 1, 128, 184, 22); fl.addColorStop(0, "#fffbe6"); fl.addColorStop(0.5, "rgba(255,235,170,.9)"); fl.addColorStop(1, "rgba(255,220,140,0)"); g.fillStyle = fl; g.fillRect(100, 156, 56, 40);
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
  const pm = new THREE.PMREMGenerator(renderer), envScene = new THREE.Scene(); envScene.background = new THREE.Color("#0c0b22");
  for (const [x, y, z, w, h, c, k] of [[-7, 4, 6, 1.8, 7, "#cfd8ff", 4.2], [7.5, 3, 5, 1.2, 8, "#ffc890", 5], [0, 9, 3, 9, 1.6, "#dfe4ff", 4.5], [-8, 2, -5, 1.4, 6, "#ff9a5a", 5], [8, 4, -6, 1.6, 7, "#8fa8ff", 5], [0, -7, 4, 12, 3, "#ff8a3a", 0.8], [0, 1, 11, 20, 13, "#ffb272", 0.85]]) { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(c).multiplyScalar(k), side: THREE.DoubleSide })); m.position.set(x, y, z); m.lookAt(0, 0, 0); envScene.add(m); }
  const env = pm.fromScene(envScene, 0.035).texture; scene.environment = env; pm.dispose();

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
        c = mix(c, mix(vec3(0.050,0.034,0.092), mix(vec3(1.25,0.46,0.20), vec3(0.42,0.10,0.20), smoothstep(0.12,0.34,y)), uDusk) + uSkyFlash*0.10 + vec3(0.040,0.018,0.012)*uParty, cl*0.40);
        c += uSkyFlash * (0.006 + 0.034*exp(-y*4.0));
        for(int k = 0; k < 2; k++){ float D = k == 0 ? 62.0 : 128.0; vec2 g = vec2(az, asin(clamp(d.y,-1.0,1.0)))*D; vec2 id = floor(g); float s = h21(id + float(k)*17.0); vec2 q = fract(g) - 0.5 - (vec2(h21(id+3.1), h21(id+7.7)) - 0.5)*0.6;
        float st = smoothstep(k == 0 ? 0.91 : 0.86,1.0,s) * exp(-dot(q,q)*(k == 0 ? 420.0 : 260.0)) * (0.65 + 0.35*sin(uT*(1.0+4.0*h21(id+1.7)) + s*40.0)); c += mix(vec3(0.78,0.86,1.0), vec3(1.0,0.86,0.68), h21(id+9.0)) * st * mix(k == 0 ? 2.2 : 0.9, 0.35*smoothstep(0.2,0.5,y), uDusk) * smoothstep(0.05,0.3,y) * (1.0-cl); }
        gl_FragColor = vec4(c,1.0); }`,
  })));

  // ---------- the city ----------
  const towers = [], masts = [];
  const ROWS = [[-84, 8, 20, 5.5, 9.5], [-98, 14, 31, 6, 11], [-116, 22, 46, 7, 12], [-140, 30, 62, 8, 14]];
  ROWS.forEach(([z, h0, h1, w0, w1], r) => {
    let x = -165 - r * 14; const end = 165 + r * 14; let i = 0;
    while (x < end) {
      const k = r * 400 + i++, w = mix(w0, w1, hash(k, 1)), env2 = 0.62 + 0.38 * Math.sin(x * 0.031 + r * 1.7) * Math.cos(x * 0.013 - r), h = mix(h0, h1, Math.pow(hash(k, 2), 1.5)) * (0.72 + 0.45 * env2), d = mix(6, 10, hash(k, 3)), cx = x + w / 2;
      towers.push([cx, 0, z - hash(k, 4) * 6, w, h, d, hash(k, 5)]);
      if (hash(k, 6) > 0.52) towers.push([cx, h, z - 1.5, w * 0.62, h * 0.24, d * 0.6, hash(k, 5)]);
      if (hash(k, 6) > 0.80) towers.push([cx, h * 1.24, z - 1.8, w * 0.30, h * 0.14, d * 0.3, hash(k, 5)]);
      if (h > 24 && hash(k, 9) > 0.45) { const top = h * (hash(k, 6) > 0.80 ? 1.38 : hash(k, 6) > 0.52 ? 1.24 : 1); towers.push([cx, top, z - 1.8, 0.22, 5 + 5 * hash(k, 10), 0.22, 0.02]); masts.push([cx, top + 5 + 5 * hash(k, 10), z - 1.8]); }
      x += w + (hash(k, 7) < 0.25 ? 2 + 5 * hash(k, 8) : 0.4);
    }
  });
  const boxG = new THREE.BoxGeometry(1, 1, 1); boxG.translate(0, 0.5, 0);
  const city = new THREE.InstancedMesh(boxG, new THREE.ShaderMaterial({
    uniforms: U,
    vertexShader: "attribute float seed; varying vec3 vP, vN; varying float vS, vD, vTop; void main(){ vec4 w = instanceMatrix*vec4(position,1.0); vP = w.xyz; vN = normal; vS = seed; vTop = length(instanceMatrix[1].xyz)*(1.0-position.y); vec4 mv = modelViewMatrix*w; vD = -mv.z; gl_Position = projectionMatrix*mv; }",
    fragmentShader: `varying vec3 vP, vN; varying float vS, vD, vTop; ${DECL} ${NOISE} ${HAZE}
      void main(){ float side = abs(vN.x); vec3 wall = mix(vec3(0.0125,0.0120,0.034), vec3(0.030,0.018,0.034), vS); wall *= 0.75 + 0.5*smoothstep(0.0,1.0,vP.y/40.0); wall = mix(wall, vec3(0.034,0.015,0.040)*(0.5+0.8*vS), uDusk*0.8);
        vec3 c = wall * (vN.y > 0.5 ? 0.55 : side > 0.5 ? 1.7 : 1.0) + uSkyFlash*0.050*(0.4 + 0.6*abs(vN.z)); c += vec3(0.050,0.022,0.010)*exp(-vP.y*0.16)*(0.5 + uCity);
        if(vN.y < 0.5){ vec2 cell = vec2(mix(0.72,1.25,fract(vS*7.3)), mix(1.05,1.45,fract(vS*3.7))); float own = 0.30 + 0.95*pow(fract(vS*61.0), 0.8); vec2 p = vec2(side > 0.5 ? vP.z : vP.x, vP.y - 0.9)/cell; vec2 id = floor(p); vec2 q = fract(p) - 0.5; vec2 fw = fwidth(p); { float bay = 3.0 + floor(fract(vS*13.0)*3.0), u = abs(fract(p.x/bay) - 0.5)*bay, px = fw.x*1.2; float pier = smoothstep(0.16 + px, 0.16, abs(u - bay*0.5)); float slab = smoothstep(0.075 + fw.y, 0.075, abs(q.y - 0.5) < 0.5 ? 0.5 - abs(q.y) : 1.0); c *= 1.0 + (0.85*pier + 0.5*slab)*smoothstep(0.9, 0.3, max(fw.x, fw.y)); }
          float r1 = h21(id + floor(vS*97.0)*3.7), floorOn = h21(vec2(id.y, floor(vS*131.0)));
          float reach = smoothstep(0.0, 26.0, uWave - length(vP.xz*vec2(1.0,0.82)));
          float want = clamp((uCity*(0.40 + 0.75*floorOn) + 0.30*uParty*reach)*own, 0.0, 0.94); float on = smoothstep(want + 0.03, want - 0.03, r1);
          vec2 hw = vec2(0.24 + 0.16*fract(vS*11.0), 0.22 + 0.07*fract(vS*29.0)); vec2 m = smoothstep(hw + max(fw,0.02), hw - max(fw,0.02), abs(q)); float pane = m.x*m.y; pane = mix(pane, 4.0*hw.x*hw.y, clamp(max(fw.x,fw.y)*1.1 - 0.35, 0.0, 1.0));
          vec3 tone = r1*7.0 - floor(r1*7.0) < 0.74 ? vec3(1.0,0.56,0.22) : fract(r1*31.0) < 0.6 ? vec3(0.95,0.86,0.70) : vec3(0.42,0.62,1.0);
          float tw = 0.80 + 0.20*sin(uT*(0.6 + 2.2*fract(r1*53.0)) + r1*80.0); float hot = 0.42 + 0.75*fract(r1*19.0);
          c += tone * pane * on * hot * tw * (0.95 + 0.42*uParty*reach) * smoothstep(0.0,0.6,p.y) * smoothstep(0.35,0.8,vTop);
          c += vec3(1.0,0.62,0.26) * exp(-sq((uWave - length(vP.xz*vec2(1.0,0.82)))/7.0)) * pane * 0.7 * step(0.0,uWave);
          float crown = smoothstep(0.17,0.12,abs(vTop-0.34)) * step(0.72, fract(vS*17.0)); vec3 cc = fract(vS*23.0) < 0.5 ? vec3(1.0,0.60,0.24) : fract(vS*41.0) < 0.5 ? vec3(0.30,0.56,1.0) : vec3(1.0,0.26,0.42); c += cc * crown * 1.5 * (0.25 + 0.75*max(uCity, uParty)); }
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
    fragmentShader: `varying vec3 vP, vN; varying float vD; ${DECL} ${HAZE} void main(){ float up = exp(-max(vP.y-7.0,0.0)*0.085); vec3 wash = mix(vec3(0.30,0.16,0.80), vec3(1.0,0.50,0.16), smoothstep(0.15, 0.85, 0.5+0.5*sin(vP.x*0.045 + uT*0.25))); float face = 0.16 + 0.62*abs(vN.z) + 0.75*max(-vN.y, 0.0) + 0.20*max(vN.x, 0.0); vec3 c = vec3(0.006,0.007,0.018) + wash*(0.05+0.40*up)*(0.35 + 0.65*max(uCity,uParty))*face; c *= 1.0 - 0.45*step(0.86, fract(vP.x*0.5))*step(0.9, abs(vN.z))*smoothstep(9.0, 7.0, vP.y); c = mix(c, vec3(0.020,0.010,0.026) + wash*0.035, uDusk*0.75);
      c += vec3(1.0,0.66,0.30)*exp(-sq((uWave-length(vP.xz))/5.0))*0.30*step(0.0,uWave) + vec3(0.075,0.034,0.016)*uParty*step(length(vP.xz),uWave) + uSkyFlash*0.05; gl_FragColor = vec4(fogged(c,vD),1.0); }` }), bars.length);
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
    "attribute vec2 a; uniform float uPx, uT, uCity, uParty, uWave, uDusk; varying vec3 vC; void main(){ float r = length(position.xz); float hit = step(0.0,uWave)*smoothstep(0.0,8.0,uWave-r); float on = a.x > 1.5 ? 1.0 : clamp(max((uCity-0.25)*1.7, hit), 0.0, 1.0); float tw = 0.78 + 0.22*sin(uT*3.0 + a.y*0.9); vC = (a.x < 0.5 ? vec3(1.0,0.74,0.38) : a.x < 1.5 ? vec3(1.0,0.36,0.20) : vec3(1.0,0.62,0.28)) * on * tw * (1.0 + 0.7*hit); vec4 mv = modelViewMatrix*vec4(position,1.0); gl_PointSize = max((a.x > 1.5 ? 1.5 : 1.05)*uPx/-mv.z, 3.0); gl_Position = projectionMatrix*mv; }",
    "uniform sampler2D map; varying vec3 vC; void main(){ float r = length(gl_PointCoord-0.5)*2.0; gl_FragColor = vec4(vC*(exp(-r*r*7.0)*0.22 + smoothstep(0.26 + fwidth(r), 0.26, r)*2.6), 1.0); }");

  pts([["position", masts.flat(), 3]], "uniform float uPx, uT; varying float vA; void main(){ vA = 0.35 + 0.65*smoothstep(0.2,0.9,sin(uT*1.8 + position.x*3.0)); vec4 mv = modelViewMatrix*vec4(position,1.0); gl_PointSize = max(1.0*uPx/-mv.z, 3.0); gl_Position = projectionMatrix*mv; }", "varying float vA; void main(){ float r = length(gl_PointCoord-0.5)*2.0; gl_FragColor = vec4(vec3(1.0,0.06,0.05)*(exp(-r*r*6.0)*0.3 + smoothstep(0.34,0.22,r)*2.4)*vA, 1.0); }");

  // ---------- boats with a lamp ----------
  const boatG = (() => { const s = new THREE.Shape(); s.moveTo(-4.2, 1.15); s.quadraticCurveTo(-3.0, 0.42, -1.4, 0.40); s.lineTo(1.6, 0.40); s.quadraticCurveTo(3.4, 0.45, 4.8, 1.5); s.quadraticCurveTo(3.2, -0.05, 1.6, -0.05); s.lineTo(-1.6, -0.05); s.quadraticCurveTo(-3.2, 0, -4.2, 1.15); return new THREE.ExtrudeGeometry(s, { depth: 1.3, bevelEnabled: false, curveSegments: 10 }).translate(0, 0.05, -0.65); })();
  const hoodG = new THREE.CylinderGeometry(0.95, 0.95, 2.6, 16, 1, true, -Math.PI / 2, Math.PI).rotateZ(Math.PI / 2).rotateX(-Math.PI / 2).translate(-0.8, 0.42, 0);
  const boatM = new THREE.ShaderMaterial({ side: THREE.DoubleSide, vertexShader: "varying vec3 vP, vN; void main(){ vP = position; vN = normal; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }", fragmentShader: "varying vec3 vP, vN; void main(){ vec3 L = vec3(1.4,1.35,0.0) - vP; float d = length(L), k = max(dot(normalize(vN), L/d)*(gl_FrontFacing ? 1.0 : -1.0)*0.6 + 0.4, 0.0)/(0.35 + d*d); float plank = 0.75 + 0.25*smoothstep(0.03, 0.06, abs(fract(vP.y*5.0 + 0.3*vP.x*0.2) - 0.5)); gl_FragColor = vec4(vec3(0.012,0.010,0.020) + vec3(0.42,0.17,0.055)*k*plank, 1.0); }" }), boats = [];
  for (const [x, z, s, v] of [[-27, -24, 1.0, 0.24], [24, -34, 1.1, -0.2], [-6, -46, 1.1, 0.16]]) {
    const g = new THREE.Group(); g.add(new THREE.Mesh(boatG, boatM), new THREE.Mesh(hoodG, boatM)); const lamp = new THREE.Sprite(new THREE.SpriteMaterial({ map: dot, color: new THREE.Color("#ffb45a").multiplyScalar(1.7), blending: THREE.AdditiveBlending, transparent: true, depthWrite: false })); lamp.position.set(1.4, 1.35, 0); lamp.scale.setScalar(1.0); lamp.material.opacity = 0.35; const glass = new THREE.Mesh(new THREE.CapsuleGeometry(0.11, 0.12, 6, 14), new THREE.MeshBasicMaterial({ color: new THREE.Color(3.4, 1.9, 0.75) })), post = new THREE.Mesh(new THREE.CylinderGeometry(0.025, 0.03, 1.1, 6), boatM); glass.position.copy(lamp.position); post.position.set(1.4, 0.75, 0); g.add(lamp, glass, post);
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
  const B0 = NEW, b_ = BEAT, SHELLS = [
    [B0, 2, 38, -72, 25, C.gold, 0], [B0 + 0.02, -38, 44, -80, 15, C.rose, 0], [B0 + 0.04, 33, 40, -80, 15, C.sky, 0], [B0 + b_, -14, 46, -78, 16, C.violet, 0], [B0 + 1.5 * b_, 24, 33, -74, 13, C.rose, 2], [B0 + 2 * b_, -42, 51, -82, 10, C.pearl, 1], [B0 + 3 * b_, 20, 43, -78, 15, C.ember, 0], [B0 + 3.5 * b_, 2, 31, -70, 11, C.mint, 0],
    [B0 + 4 * b_, 8, 40, -78, 17, C.gold, 1], [B0 + 5 * b_, -64, 48, -84, 11, C.sky, 0], [B0 + 6 * b_, 26, 38, -80, 13, C.rose, 0], [B0 + 7 * b_, -8, 44, -84, 13, C.ember, 0], [B0 + 8 * b_, 14, 34, -72, 14, C.pearl, 0], [B0 + 9 * b_, -36, 47, -82, 11, C.violet, 0],
    [B0 + 10 * b_, 30, 42, -80, 13, C.gold, 1], [B0 + 11 * b_, 2, 37, -76, 13, C.mint, 2], [B0 + 12 * b_, 18, 44, -84, 16, C.gold, 0], [B0 + 13 * b_, -56, 47, -84, 11, C.rose, 0],
  ];
  const LOOP = 14 * BEAT, N1 = light ? 120 : 320, SEG = light ? 5 : 8, RISE = 1.05, fo = [], fv = [], fb = [], fc = [];
  const star = (o, v, at, kind, seed, tint, life) => { fo.push(...o, life); fv.push(...v, kind); fb.push(at, seed); fc.push(...tint); };
  SHELLS.forEach(([at, x, y, z, R, c, kind], s) => {
    for (let i = 0; i < N1; i++) {
      const u = 1 - 2 * ((i + 0.5) / N1), a = i * 2.39996, q = Math.sqrt(1 - u * u); let d = [Math.cos(a) * q, u, Math.sin(a) * q], v = R * (0.86 + 0.18 * hash(i, s + 70)), tint = c;
      if (kind === 2) { if (i % 5 < 3) { const g = (i / N1) * TAU * 5; d = [Math.cos(g), Math.sin(g) * 0.34 + Math.cos(g) * 0.22, Math.sin(g) * 0.9]; v = R; } else { v *= 0.42; tint = [1, 0.80, 0.52]; } }
      else if (kind === 0 && i % 4 === 0) { v *= 0.48; tint = s % 2 ? [1, 0.82, 0.55] : [1, 0.55, 0.16]; }     // a heart of another colour
      star([x, y, z], d.map((k) => k * v), at, kind, hash(i, s + 71), tint, (kind === 1 ? 3.5 : 2.5) * (0.78 + 0.36 * hash(i, s + 72)));
    }
    star([x, y, z], [(hash(s, 74) - 0.5) * 7, 0, 0], at, 3, hash(s, 73), [1, 0.72, 0.40], RISE);        // the rocket that carries it up
  });
  const RIB = []; for (let i = 0; i < SEG; i++) { const a = i / SEG, b = (i + 1) / SEG; RIB.push(-1, a, 0, 1, a, 0, 1, b, 0, -1, a, 0, 1, b, 0, -1, b, 0); }
  // a ribbon that follows its star: where it is now at the front, where it has been behind
  const RIBBON = `vec4 ribbon(vec3 a, vec3 b, float side, float wide, float least){ vec4 p = projectionMatrix*modelViewMatrix*vec4(a,1.0), q = projectionMatrix*modelViewMatrix*vec4(b,1.0); vec2 asp = vec2(projectionMatrix[1][1]/projectionMatrix[0][0], 1.0); vec2 d = (q.xy/q.w - p.xy/p.w)*asp; float l = length(d); d = l > 1e-5 ? d/l : vec2(0.0,1.0); float hw = max(wide*projectionMatrix[1][1]/p.w, least); p.xy += vec2(-d.y, d.x)/asp*side*hw*p.w; return p; }`;
  const flowers = swarm(scene, [["position", RIB, 3]], fb.length / 2, [["o", fo, 4], ["v", fv, 4], ["b", fb, 2], ["c", fc, 3]], { ...U, uLeast: { value: 0.0021 } },
    `attribute vec4 o, v; attribute vec2 b; attribute vec3 c; uniform float uT, uWave, uLeast; varying vec3 vC; varying float vA, vX; ${RIBBON}
      vec3 at(float a){ if(v.w > 2.5){ float k = clamp(a/o.w, 0.0, 1.0), e = 1.0 - pow(1.0 - k, 1.7); return vec3(o.x + v.x*(1.0 - e), mix(2.0, o.y, e), o.z); } float w = step(0.5,v.w)*step(v.w,1.5); a = max(a, 0.0); return o.xyz + v.xyz*(1.0 - exp(-a*2.6)) - vec3(0.0, mix(1.10,1.75,w)*a*a, 0.0); }
      void main(){ float t = uT - b.x + (v.w > 2.5 ? o.w : 0.0); t = t > ${LOOP.toFixed(4)} ? mod(t, ${LOOP.toFixed(4)}) : t; float w = step(0.5,v.w)*step(v.w,1.5), up = step(2.5, v.w); float u = position.y, trail = mix(mix(0.34, 0.85, w), 0.30, up)*smoothstep(0.0, 0.4, t + 0.06); float a0 = max(t, 0.0), now_ = a0 - u*trail; vec3 p = at(now_), n = at(now_ - 0.012);
        float k = t/o.w, on = step(0.0,t)*step(k,1.0)*max(step(0.0,uWave), up*step(${(NEW - RISE).toFixed(3)}, uT)); float fade = up > 0.5 ? 1.0 : pow(1.0 - clamp(k,0.0,1.0), 0.75); float glint = k > 0.58 && up < 0.5 ? 0.35 + 0.65*step(0.25, fract(sin(floor(uT*22.0) + b.y*917.0)*43758.5)) : 1.0;
        vA = on*fade*glint*pow(1.0 - u, mix(1.25, 0.75, w))*step(0.0, now_ + 0.001); vX = position.x; vec3 hot = vec3(1.0,0.95,0.86); vC = mix(hot, mix(c, vec3(1.0,0.46,0.12), w*clamp(k*1.2,0.0,1.0)), smoothstep(0.0, 0.07, k + u*0.10)); vC = mix(vC, hot, 0.42*pow(1.0 - u, 9.0)*(1.0 - k)); vC *= up > 0.5 ? 1.6 : 4.4*mix(0.16, 1.0, smoothstep(0.0, 0.55, t))*(v.w > 1.5 && v.w < 2.5 ? 0.45 : 1.0);
        gl_Position = on > 0.0 ? ribbon(p, n, position.x, mix(0.19, 0.070, u)*(1.0 - 0.35*clamp(k,0.0,1.0)), uLeast*mix(1.0, 0.55, u)) : vec4(2.0,2.0,2.0,1.0); }`,
    "varying vec3 vC; varying float vA, vX; void main(){ float e = fwidth(vX); gl_FragColor = vec4(vC*vA*(1.0 - smoothstep(1.0 - max(e, 0.25), 1.0, abs(vX))), 1.0); }", { transparent: true, depthWrite: false, blending: THREE.AdditiveBlending });
  // the light each one throws on the sky, the water and the abacus
  const flash = U.uSkyFlash.value, tmpC = new THREE.Color();
  const flashAt = (t, on) => { flash.setRGB(0, 0, 0); if (!on) return; for (const [at, , , , R, c] of SHELLS) { let s = t - at; if (s < 0) continue; if (s > LOOP) s %= LOOP; const k = Math.min(1, s * 14) * Math.exp(-s * 2.3) * (R / 15) * 0.55; flash.add(tmpC.setRGB(...c).multiplyScalar(k)); } };

  // ---------- the abacus ----------
  const abacus = new THREE.Group(); scene.add(abacus);
  const coat = (o) => light ? new THREE.MeshStandardMaterial(o) : new THREE.MeshPhysicalMaterial({ ...o, clearcoat: 1, clearcoatRoughness: 0.12 });
  const lacquer = coat({ color: "#7a0d14", roughness: 0.42, metalness: 0.0, envMapIntensity: 0.62 }), gold = new THREE.MeshStandardMaterial({ color: "#ffc45e", roughness: 0.17, metalness: 1, envMapIntensity: 1.25 }), stone = coat({ color: "#16131f", roughness: 0.5, metalness: 0.1, envMapIntensity: 0.55 });
  // the frame carries a chain of small gold lotuses, inlaid
  const inlaid = lacquer.clone(); inlaid.onBeforeCompile = (s) => {
    s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vQ, vQN;").replace("#include <begin_vertex>", "#include <begin_vertex>\n vQ = position; vQN = normal;");
    s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
      varying vec3 vQ, vQN; float inlay(){ if(abs(vQN.z) < 0.9) return 0.0; float dx = ${(4.55).toFixed(2)} - abs(vQ.x), dy = min(vQ.y - ${BASE.toFixed(3)}, ${TOPY.toFixed(3)} - vQ.y); bool along = dy < dx; float across = (along ? dy : dx) - 0.355, run = along ? vQ.x : vQ.y - ${((BASE + TOPY) / 2).toFixed(3)}; float P = 0.46; vec2 q = vec2((fract(run/P + 0.5) - 0.5)*P, across); if(max(abs(dx - dy), 0.0) < 0.30 && max(dx, dy) < 0.62) return 0.0;
        float r = length(q), a = atan(q.y, q.x), e = fwidth(r)*0.8 + 0.001; float petal = 0.052 + 0.040*pow(abs(cos(a*2.0)), 0.8), m = smoothstep(petal + e, petal - e, r)*(1.0 - smoothstep(0.026 + e, 0.026 - e, r)) + smoothstep(0.014 + e, 0.014 - e, r); vec2 d = vec2(abs(q.x) - P*0.5, q.y); m += smoothstep(0.034 + e, 0.034 - e, abs(d.x)*0.75 + abs(d.y)); return clamp(m, 0.0, 1.0); }`)
      .replace("#include <color_fragment>", "#include <color_fragment>\n float gi = inlay(); diffuseColor.rgb = mix(diffuseColor.rgb, vec3(1.0,0.56,0.12), gi);")
      .replace("#include <roughnessmap_fragment>", "#include <roughnessmap_fragment>\n roughnessFactor = mix(roughnessFactor, 0.20, gi);").replace("#include <metalnessmap_fragment>", "#include <metalnessmap_fragment>\n metalnessFactor = mix(metalnessFactor, 1.0, gi);"); };
  const FW = 4.55, IW = 4.0, D = 0.9;
  const ringShape = (x0, y0, x1, y1, r, hole) => { const s = new THREE.Shape(), rr = (p, a, b, c, d, q) => { p.moveTo(a + q, b); p.lineTo(c - q, b); p.quadraticCurveTo(c, b, c, b + q); p.lineTo(c, d - q); p.quadraticCurveTo(c, d, c - q, d); p.lineTo(a + q, d); p.quadraticCurveTo(a, d, a, d - q); p.lineTo(a, b + q); p.quadraticCurveTo(a, b, a + q, b); }; rr(s, x0, y0, x1, y1, r); const h = new THREE.Path(); rr(h, ...hole); s.holes.push(h); return s; };
  const frame = new THREE.Mesh(new THREE.ExtrudeGeometry(ringShape(-FW, BASE, FW, TOPY, 0.42, [-IW, IN0, IW, IN1, 0.10]), { depth: D * 2 - 0.2, bevelEnabled: true, bevelSize: 0.10, bevelThickness: 0.10, bevelSegments: 6, curveSegments: 20 }).translate(0, 0, -D + 0.1), inlaid); abacus.add(frame);
  // gold lines inlaid along the frame, front and back
  for (const z of [D + 0.012, -D - 0.012]) { const line = new THREE.Mesh(new THREE.ShapeGeometry(ringShape(-FW + 0.16, BASE + 0.16, FW - 0.16, TOPY - 0.16, 0.30, [-FW + 0.20, BASE + 0.20, FW - 0.20, TOPY - 0.20, 0.27]), 8), gold); line.position.z = z; if (z < 0) line.rotation.y = Math.PI; abacus.add(line); }
  const beam = new THREE.Mesh(new THREE.BoxGeometry(IW * 2, 0.34, D * 1.3), lacquer); beam.position.y = BEAM; abacus.add(beam);
  for (const s of [-1, 1]) { const e = new THREE.Mesh(new THREE.BoxGeometry(IW * 2, 0.05, 0.03), gold); e.position.set(0, BEAM + s * 0.12, D * 0.65 + 0.01); abacus.add(e); }
  const rodG = new THREE.CylinderGeometry(0.085, 0.085, IN1 - IN0, 40); RODS.forEach((x) => { const r = new THREE.Mesh(rodG, gold); r.position.set(x, (IN0 + IN1) / 2, 0); abacus.add(r); const pip = new THREE.Mesh(new THREE.SphereGeometry(0.075, 14, 10), new THREE.MeshBasicMaterial({ color: new THREE.Color(1.5, 1.15, 0.6) })); pip.position.set(x, BEAM, D * 0.65 + 0.03); abacus.add(pip); });
  // a bead: two cones and a rim, each with its own crisp edge
  const beadG = (() => { const P = [[0.10, -0.405], [0.30, -0.405], [0.335, -0.39], [0.765, -0.075], [0.795, -0.045], [0.80, 0], [0.795, 0.045], [0.765, 0.075], [0.335, 0.39], [0.30, 0.405], [0.10, 0.405]], pos = [], nor = [], idx = [], seg = light ? 48 : 128; for (let k = 0; k < P.length - 1; k++) { const [r0, y0] = P[k], [r1, y1] = P[k + 1], l = Math.hypot(r1 - r0, y1 - y0), nr = (y1 - y0) / l, ny = -(r1 - r0) / l, b = pos.length / 3; for (let i = 0; i <= seg; i++) { const a = (i / seg) * TAU, c = Math.cos(a), s = Math.sin(a); pos.push(c * r0, y0, s * r0, c * r1, y1, s * r1); nor.push(c * nr, ny, s * nr, c * nr, ny, s * nr); if (i < seg) { const q = b + i * 2; idx.push(q, q + 1, q + 2, q + 2, q + 1, q + 3); } } } const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3)); g.setIndex(idx); return g; })();
  const beads = []; const glowBack = [];
  RODS.forEach((x, r) => { for (const [kind, i] of [["up", 0], ["down", 0], ["down", 1], ["down", 2], ["down", 3]]) {
    const tone = kind === "up" ? "#ffb414" : "#ff6a12", m = coat({ color: tone, roughness: 0.38, metalness: 0.0, envMapIntensity: 0.6, emissive: new THREE.Color(kind === "up" ? "#ff9c08" : "#ff4a06"), emissiveIntensity: 0, side: THREE.DoubleSide });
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
  const spark = sprite(dot, "#ffe2b0", 1.4);
  // gold dust from the bead
  const NS = light ? 240 : 460, bd = [], ba = []; for (let i = 0; i < NS; i++) { const a = hash(i, 91) * TAU, u = hash(i, 92) * 1.8 - 0.8, s = Math.sqrt(Math.max(0, 1 - u * u)), v = 1.6 + 7.5 * Math.pow(hash(i, 93), 1.5); bd.push(Math.cos(a) * s * v, u * v * 0.8 + 1.0, Math.abs(Math.sin(a) * s * v) * 0.8 + 0.3); ba.push(1.5 + 3.4 * hash(i, 94), 0.6 + 1.4 * hash(i, 95), hash(i, 96)); }
  const src = beads.find((b) => { const f = beadOn(FROM[b.r], b.kind, b.i), t = beadOn(TO[b.r], b.kind, b.i); return f !== t && t; }) || beads[0], srcY = beadY(src.kind, src.i, true);
  swarm(scene, [["position", RIB, 3]], NS, [["d", bd, 3], ["a", ba, 3]], { ...U, uLeast: { value: 0.0011 } },
    `attribute vec3 d, a; uniform float uT, uLeast; varying vec3 vC; varying float vA, vX; ${RIBBON} vec3 at(float t){ t = max(t, 0.0); vec3 p = vec3(${src.x.toFixed(2)},${srcY.toFixed(2)},0.75) + d*(1.0-exp(-t*2.1))/2.1*1.5 - vec3(0.0, 1.9*t*t, 0.0); return p; }
      void main(){ float t = uT - ${T.click.toFixed(3)}, life = a.x*0.62, k = t/life, u = position.y; float n = t - u*0.085; vec3 p = at(n), q = at(n - 0.008); vA = step(0.0,t)*step(k,1.0)*(1.0-clamp(k,0.0,1.0))*pow(1.0-u,1.2)*(0.7+0.3*sin(uT*30.0+a.z*60.0)); vX = position.x; vC = mix(vec3(1.0,0.93,0.76), vec3(1.0,0.50,0.12), clamp(k*1.5 + u*0.9 + 0.10, 0.0, 1.0))*2.3; gl_Position = vA > 0.0 ? ribbon(p, q, position.x, a.y*mix(0.0058,0.0018,u), uLeast*mix(1.0,0.5,u)) : vec4(2.0,2.0,2.0,1.0); }`,
    "varying vec3 vC; varying float vA, vX; void main(){ gl_FragColor = vec4(vC*vA*(1.0 - smoothstep(0.55, 1.0, abs(vX))), 1.0); }", { transparent: true, depthWrite: false, blending: THREE.AdditiveBlending });

  // ---------- the river ----------
  // a true reflection: the world is drawn once more from under the water, and the ripples bend it
  const water = new THREE.Mesh(new THREE.PlaneGeometry(900, 520, 1, 1).rotateX(-Math.PI / 2).translate(0, 0, -160), new THREE.ShaderMaterial({ uniforms: { ...U, map: { value: null } },
    vertexShader: "varying vec3 vP; varying vec4 vS; void main(){ vP = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); vS = gl_Position; }",
    fragmentShader: `varying vec3 vP; varying vec4 vS; uniform sampler2D map; ${DECL} ${NOISE} ${HAZE}
      const mat2 R1 = mat2(0.80,0.60,-0.60,0.80);
      float wave(vec2 p){ float h = 0.25*sin(p.y*0.55 + p.x*0.09 + uT*0.8), a = 0.55; vec2 q = p*vec2(0.42,0.95); for(int i = 0; i < 5; i++){ h += a*vn(q + vec2(uT*0.16, uT*(0.42 + 0.20*float(i)))); q = R1*q*2.05 + 5.7; a *= 0.48; } return h; }
      void main(){ vec3 v = cameraPosition - vP; float d = length(v); v /= d; vec2 p = vP.xz; float e = 0.030 + d*0.0032; float h = wave(p); vec2 n = vec2(wave(p+vec2(e,0.0)) - h, wave(p+vec2(0.0,e)) - h)/e; float far = smoothstep(10.0, 120.0, d); n *= mix(0.30, 0.070, far);
        vec2 s = vS.xy/vS.w*0.5 + 0.5; vec2 uv = vec2(1.0 - s.x, s.y), off = vec2(-n.x*0.050, n.y*0.150)*(0.40 + 0.75/(1.0 + d*0.05)); vec3 r = vec3(0.0); for(int i = 0; i < 3; i++){ vec2 q = uv + off + vec2(0.0, (float(i) - 1.0)*mix(0.0022, 0.0060, far)); q = abs(q); q = 1.0 - abs(1.0 - q); r += min(texture2D(map, q).rgb, vec3(3.5)); } r /= 3.0;
        float f = 0.10 + 0.90*pow(1.0 - clamp(v.y + n.y*0.30, 0.0, 1.0), 4.0); vec3 deep = mix(vec3(0.0020,0.0042,0.016), vec3(0.020,0.010,0.034), uDusk); vec3 c = mix(deep, r, f*0.95);
        float R = length(p), ring = R - uWave; float band = exp(-ring*ring/(2.0 + max(uWave,0.0)*0.30)); c += vec3(1.0,0.60,0.24)*band*step(0.0,uWave)*exp(-max(uWave,0.0)*0.022)*(0.10 + 1.4*smoothstep(0.62,0.95,h));
        gl_FragColor = vec4(mix(c, haze()*0.62, 0.40*(1.0 - exp(-pow(max(d-70.0,0.0)/230.0,1.5)))),1.0); }` }));
  scene.add(water);
  const look = new THREE.Vector3(), mirror = mirrorOf({ renderer, scene, camera, water, look, light, uPx: U.uPx, sharp: light ? 0.45 : 0.85, clip: true });

  // ---------- the camera ----------
  // [t, angle, distance, height, looking at height, sideways look, how far the final framing has set in]
  const KEYS = [[0, 0.24, 25, 1.4, 7.7, -1.2, 0], [NEW, 0.24, 25, 1.4, 7.7, -1.2, 0], [NEW + 1.5, 0.09, 28, 2.1, 8.5, -0.4, 0.35], [NEW + 3.0, -0.06, 32.6, 2.9, 8.5, 0, 1], [NEW + 11, -0.03, 34, 3.1, 8.4, 0, 1], [60, 0.02, 34.6, 3.1, 8.4, 0, 1]];
  const BX = src.x, BY = srcY, SHOTS = [
    { from: 0, to: CUT, at: [[-17.5, 1.05, 31], [-8.2, 2.1, 20.5]], look: [[-3.4, 5.9, 0], [-0.6, 5.0, 0]], fov: [35, 35] },
    { from: CUT, to: NEW, at: [[BX + 3.1, BY + 0.55, 6.4], [BX + 1.35, BY - 0.15, 5.0]], look: [[BX - 0.55, BY + 0.05, 0], [BX - 0.45, BY + 0.02, 0]], fov: [33, 30] },
  ];
  const sample = (t) => { let i = 0; while (i < KEYS.length - 2 && t > KEYS[i + 1][0]) i++; const a = KEYS[i], b = KEYS[i + 1], p = KEYS[Math.max(0, i - 1)], n = KEYS[Math.min(KEYS.length - 1, i + 2)], h = b[0] - a[0], u = clamp((t - a[0]) / h), u2 = u * u, u3 = u2 * u; return a.map((_, j) => { if (j === 0) return t; const slope = (x, y, z) => { const l = (y[j] - x[j]) / (y[0] - x[0] || 1), r = (z[j] - y[j]) / (z[0] - y[0] || 1); return l * r <= 0 ? 0 : (2 * l * r) / (l + r); }; const m0 = i === 0 ? (b[j] - a[j]) / h : slope(p, a, b), m1 = slope(a, b, n); return (2 * u3 - 3 * u2 + 1) * a[j] + (u3 - 2 * u2 + u) * h * m0 + (-2 * u3 + 3 * u2) * b[j] + (u3 - u2) * h * m1; }); };
  const grade = { t: 0, contrast: 0.42, colour: 1.12, corners: 0.16, sharp: 0.115, low: [0.0, 0.002, 0.016], high: [1.02, 1.0, 0.98], flare: [1, 0.6, 0.3], fade: 1, bars: 0 };
  let W = 1, H = 1, PXH = 1, view = null, stage = null;
  const CROWN = new THREE.Vector3(0, TOPY + 0.1, 0), FOOT = new THREE.Vector3(0, 0, 2.3);
  function place(t) {
    const asp = W / H, portrait = asp < 0.95, k = sample(t);
    const shot = view || stage ? null : SHOTS.find((s) => t >= s.from && t < s.to);
    if (shot) { const u = clamp((t - shot.from) / (shot.to - shot.from)), e = shot === SHOTS[0] ? u * (2 - u) * 0.35 + u * 0.65 : u * u * (3 - 2 * u) * 0.5 + u * 0.5, at3 = (p) => p[0].map((q, i) => mix(q, p[1][i], e)); camera.clearViewOffset(); camera.aspect = asp; camera.fov = portrait ? Math.min(66, THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(mix(...shot.fov, e) / 2)) * (shot === SHOTS[0] ? 1.75 : 1.5)))) : mix(...shot.fov, e); camera.position.set(...at3(shot.at)); look.set(...at3(shot.look)); if (portrait && shot === SHOTS[0]) look.x += 1.8; camera.lookAt(look); camera.updateProjectionMatrix(); U.uPx.value = PXH / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2))); return; }
    U.uPx.value = PXH / (2 * Math.tan(THREE.MathUtils.degToRad(17.5)));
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
    const since_ = stage ? -1 : t - T.click, day = stage ? stage === "day" : t >= NEW, go = stage ? (day ? 1 : 0) : clamp((t - T.click + 0.30) / 0.30), since = stage ? (day ? 30 : -1) : t - NEW;
    const party = stage ? (day ? 1 : 0) : smooth(0, 0.35, since), build2 = stage ? 0 : smooth(CUT, T.click, t) * (1 - smooth(0, 0.4, since_));
    U.uT.value = t; U.uDusk.value = stage === "dusk" ? 1 : 0; U.uCity.value = stage === "dusk" ? 0.30 : 0.5; U.uParty.value = party; U.uLan.value = stage === "dusk" ? 0 : stage === "eve" ? 0.34 : mix(0.16, 1, smooth(0.4, 5, since)); if (view?.lanterns !== undefined) U.uLan.value = view.lanterns;
    U.uWave.value = since >= 0 ? Math.min(400, since * 30 + Math.pow(since, 1.7) * 12) : -20;
    place(t); grade.t = t; grade.fade = 1; grade.corners = view ? 0.04 : 0.16;
    // three slow heartbeats of light before the bead moves
    const beat = stage ? 0 : [CUT, CUT + BEAT, CUT + 2 * BEAT].reduce((s, b) => s + (t > b ? Math.exp(-(t - b) * 5.5) * Math.min(1, (t - b) * 24) : 0), 0), hit = stage ? 0 : (since_ > 0 && since < 0 ? Math.exp(-since_ * 3.2) : 0) + (since > 0 ? Math.exp(-since * 3.0) * 0.8 : 0);
    const e = go * go * (3 - 2 * go);
    for (const q of beads) {
      const f = beadOn(FROM[q.r], q.kind, q.i) ? 1 : 0, g = beadOn(TO[q.r], q.kind, q.i) ? 1 : 0, on = mix(f, g, e), y0 = beadY(q.kind, q.i, !!f), y1 = beadY(q.kind, q.i, !!g), mover = f !== g;
      q.b.position.y = mix(y0, y1, e) + (mover && since_ > 0 && since_ < 0.3 ? Math.sin(since_ * 34) * 0.03 * Math.exp(-since_ * 12) : 0); q.b.rotation.y = q.x + (mover ? e * 1.4 : 0);
      const lit = on * (0.82 + 0.25 * party + 0.50 * beat + 0.26 * hit + (mover && !stage ? 0.42 * Math.exp(-Math.max(0, since_) * 1.1) : 0)) + (mover && !stage ? build2 * 0.30 * (1 - on) : 0);
      q.b.material.emissiveIntensity = lit * 0.92; q.b.material.envMapIntensity = mix(0.42, 0.95, on); q.b.material.color.set(q.kind === "up" ? "#ffb414" : "#ff6a12").multiplyScalar(mix(0.40, 1, on));
      q.h.position.set(q.x, q.b.position.y, -0.9); q.h.material.opacity = on * (0.05 + 0.03 * party + 0.06 * beat) + (mover ? hit * 0.10 : 0);
    }
    plates.forEach((m, r) => { const d0 = FROM[r]; let d1 = TO[r]; if (d1 < d0) d1 += 10; m.uniforms.d.value = mix(d0, d1, smooth(0, 1, e)) % 10; m.uniforms.hot.value = clamp(party * 0.8 + hit + beat * 0.4 + (stage === "eve" ? 0.12 : 0)); });
    flashAt(t, stage ? day : since >= 0);
    const fl = stage ? flash.setRGB(0.05, 0.03, 0.02) && 0 : hit; sky2.color.copy(flash); sky2.intensity = flash.r + flash.g + flash.b > 0.01 ? 1.5 : 0;
    key.intensity = stage === "dusk" ? 1.0 : 0.75; key.color.set(stage === "dusk" ? "#ffb9a0" : "#b9c4ff"); rim.intensity = stage === "dusk" ? 2.6 : 0.9 + party * 0.4; warm.intensity = 6 + 8 * beat + 12 * party + 16 * fl;
    spark.position.set(src.x, src.b.position.y, 1.3); spark.material.opacity = stage ? 0 : Math.exp(-Math.max(since_, 0) * 9) * (since_ > 0 ? 0.28 : 0); const sz = 2.4 + hit * 2.4; spark.scale.set(sz * 1.5, sz, 1);
    for (const g of boats) { g.position.set(g.userData.x + g.userData.v * t, 0.05 * Math.sin(t * 1.1 + g.userData.x), g.userData.z); g.rotation.z = 0.02 * Math.sin(t * 0.9 + g.userData.z); }
    if (abacus.visible !== !view?.noAbacus) abacus.visible = !view?.noAbacus;
    mirror.draw();
  }
  function resize(w, h, pr) { W = w; H = h; PXH = Math.max(1, h * pr); U.uPx.value = PXH / (2 * Math.tan(THREE.MathUtils.degToRad(17.5))); mirror.size(w, h, pr); }
  // where the bridge's bulbs sit on the screen, for the sign-in page (tools only)
  const project = () => { const c = new THREE.Vector3(), out = []; camera.updateMatrixWorld(); for (const [x, y, z, k] of lamps) { if (k !== 0) continue; c.set(x, y, z).project(camera); if (Math.abs(c.x) < 1 && Math.abs(c.y) < 1) out.push([+((c.x + 1) / 2).toFixed(4), +((1 - c.y) / 2).toFixed(4)]); } return out; };
  return { scene, camera, update, resize, cinema: { grade }, busy: NEW + 1.6, busy2: CUT + 1.4, bloom: { strength: 0.10, radius: 0.30, threshold: 1.15 }, exposure: 1.12, setView: (v) => { view = v; if (v && "stage" in v) stage = v.stage; const low = v?.low; city.scale.y = low?.[0] ?? 1; steel.scale.y = bulbs.scale.y = low?.[1] ?? 1; flowers.position.y = low?.[2] ?? 0; }, project };
}
