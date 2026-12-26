// Christmas (2026-12-25, Shailesh): a moonlit valley under snow. A golden
// spark flies in, winds up a dark fir and lights it branch by branch; the
// ornaments are abacus beads. The star catches at the top, a ring of light
// rolls out over the snow and the village wakes window by window, and a
// sleigh crosses the moon as the wish appears.
//
// Everything is drawn in code: no pictures, nothing fetched. The whole scene
// is a function of the time t, so any moment can be drawn on its own.
import * as THREE from "three";

export const T = { spark: 0.35, climb: 2.3, top: 6.2, wave: 6.35, back: 6.7, title: 8.1, line: 8.8, actions: 9.6 };
export const LOOK = { a: "#fffdf3", b: "#ffd98a", c: "#d99a35", glow: "#ffcf7a" };

const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const mix = (a, b, k) => a + (b - a) * k;
const smooth = (a, b, x) => { const k = clamp((x - a) / (b - a)); return k * k * (3 - 2 * k); };
const hash = (i, k = 0) => { const v = Math.sin(i * 12.9898 + k * 78.233) * 43758.5453; return v - Math.floor(v); };
const TAU = Math.PI * 2;

const BASE = 0.75, TOP = 10.1;                                   // the foliage, in metres
const radiusAt = (y) => 3.75 * Math.pow(clamp(1 - (y - BASE) / (TOP - BASE)), 0.9) + 0.06;

// sq(x), not pow(x, 2.0): pow of a negative number is undefined, and some phones draw it black
const NOISE = `
float sq(float x){ return x*x; }
float h21(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float vn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f); return mix(mix(h21(i), h21(i+vec2(1,0)), f.x), mix(h21(i+vec2(0,1)), h21(i+vec2(1,1)), f.x), f.y); }
float fbm(vec2 p){ float a = 0.5, s = 0.0; for(int i=0;i<4;i++){ s += a*vn(p); p = p*2.03 + 17.1; a *= 0.5; } return s; }`;
const FOG = `vec3 fogged(vec3 c, float d){ float f = 1.0 - exp(-pow(max(d - 14.0, 0.0) / 62.0, 1.15)); return mix(c, vec3(0.016, 0.031, 0.088), f); }`;
// the snow's height, shared by the ground and everything that stands on it
const heightJS = (x, z) => {
  const r = Math.hypot(x, z);
  const roll = 0.55 * Math.sin(x * 0.13 + 1.3) * Math.cos(z * 0.11 - 0.4) + 0.28 * Math.sin(x * 0.31 - z * 0.22);
  return roll * smooth(4, 13, r) + 2.4 * Math.pow(smooth(26, 74, r), 1.3);
};
const HEIGHT_GL = `float hgt(vec2 p){ float r = length(p); float roll = 0.55*sin(p.x*0.13+1.3)*cos(p.y*0.11-0.4) + 0.28*sin(p.x*0.31 - p.y*0.22); return roll*smoothstep(4.0,13.0,r) + 2.4*pow(smoothstep(26.0,74.0,r),1.3); }`;

function canvasTexture(w, h, paint, srgb = true) {
  const cv = document.createElement("canvas"); cv.width = w; cv.height = h;
  paint(cv.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(cv);
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}

// one fir branch seen from above: a stem, side twigs, hundreds of needles, snow along the top
function branchTexture(size) {
  return canvasTexture(size * 2, size, (g, w, h) => {
    g.lineCap = "round";
    const needle = (x, y, ang, len, shade, width) => {
      g.strokeStyle = shade; g.lineWidth = width;
      g.beginPath(); g.moveTo(x, y); g.lineTo(x + Math.cos(ang) * len, y + Math.sin(ang) * len); g.stroke();
    };
    const twig = (x0, y0, ang, len, k) => {
      const n = Math.round(len / (w * 0.0052));
      for (let i = 0; i < n; i++) {
        const f = i / n, x = x0 + Math.cos(ang) * len * f, y = y0 + Math.sin(ang) * len * f;
        for (const side of [-1, 1]) for (let j = 0; j < 2; j++) {
          const r = hash(i * 3.1 + j, k * 7.7 + side), L = w * (0.030 + 0.020 * r) * (1 - f * 0.45);
          const light = 6 + r * 12 + f * 6;
          needle(x, y, ang + side * (0.72 + r * 0.5), L, `hsl(${128 + r * 20} ${60 + r * 14}% ${light}%)`, w * 0.0034);
        }
      }
      g.strokeStyle = "#2a1c12"; g.lineWidth = w * 0.005; g.beginPath(); g.moveTo(x0, y0); g.lineTo(x0 + Math.cos(ang) * len, y0 + Math.sin(ang) * len); g.stroke();
      // snow lying on the twig
      for (let i = 0; i < n * 0.22; i++) {
        const f = 0.25 + 0.75 * hash(i, k + 41), x = x0 + Math.cos(ang) * len * f, y = y0 + Math.sin(ang) * len * f;
        g.fillStyle = `rgba(214,228,240,${0.25 + 0.45 * hash(i, k + 43)})`;
        g.beginPath(); g.ellipse(x + (hash(i, k + 45) - 0.5) * w * 0.02, y + (hash(i, k + 47) - 0.5) * w * 0.022, w * (0.004 + 0.006 * hash(i, k + 49)), w * 0.0042, ang, 0, TAU); g.fill();
      }
    };
    const m = h / 2;
    for (let i = 0; i < 9; i++) {
      const f = 0.10 + i * 0.092, len = w * 0.27 * (1 - f * 0.72);
      twig(w * f, m, 0.80 - f * 0.22, len, i * 2 + 1);
      twig(w * (f + 0.03), m, -0.80 + f * 0.22, len, i * 2 + 2);
    }
    twig(w * 0.01, m, 0, w * 0.95, 99);
  });
}

const softDot = () => canvasTexture(128, 128, (g) => {
  const r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  r.addColorStop(0, "rgba(255,255,255,1)"); r.addColorStop(0.18, "rgba(255,255,255,.55)"); r.addColorStop(0.5, "rgba(255,255,255,.12)"); r.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = r; g.fillRect(0, 0, 128, 128);
});

// the star's rays
const rayTexture = () => canvasTexture(512, 512, (g) => {
  g.translate(256, 256); g.globalCompositeOperation = "lighter";
  for (let i = 0; i < 26; i++) {
    const long = i % 13 === 0 ? 1 : 0.32 + 0.42 * hash(i, 3), a = (i / 26) * TAU + (hash(i, 5) - 0.5) * 0.12, L = 250 * long, w = i % 13 === 0 ? 5 : 2 + 3 * hash(i, 7);
    g.save(); g.rotate(a);
    const gr = g.createLinearGradient(0, 0, L, 0); gr.addColorStop(0, "rgba(255,255,255,.55)"); gr.addColorStop(0.35, "rgba(255,255,255,.16)"); gr.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = gr; g.beginPath(); g.moveTo(0, -w); g.lineTo(L, 0); g.lineTo(0, w); g.fill(); g.restore();
  }
  for (const a of [0, Math.PI / 2, Math.PI, -Math.PI / 2]) {
    g.save(); g.rotate(a);
    const gr = g.createLinearGradient(0, 0, 254, 0); gr.addColorStop(0, "rgba(255,255,255,.95)"); gr.addColorStop(0.5, "rgba(255,255,255,.22)"); gr.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = gr; g.beginPath(); g.moveTo(0, -7); g.lineTo(254, 0); g.lineTo(0, 7); g.fill(); g.restore();
  }
});

// a sleigh and three reindeer, small against the moon
const sleighTexture = () => canvasTexture(1024, 320, (g) => {
  g.fillStyle = g.strokeStyle = "#0a0d1c"; g.lineCap = g.lineJoin = "round";
  const deer = (x, y, s, leg) => {
    g.save(); g.translate(x, y); g.rotate(-0.10); g.scale(s, s);
    g.beginPath(); g.ellipse(0, 0, 44, 18, -0.06, 0, TAU); g.fill();                                  // body
    g.beginPath(); g.moveTo(26, -8); g.quadraticCurveTo(46, -26, 52, -50); g.lineTo(66, -48); g.quadraticCurveTo(62, -20, 42, 8); g.closePath(); g.fill();  // neck
    g.beginPath(); g.ellipse(70, -54, 17, 8.5, 0.32, 0, TAU); g.fill();                                // head
    g.beginPath(); g.ellipse(52, -60, 9, 3.6, -0.7, 0, TAU); g.fill();                                 // ear
    g.lineWidth = 4;                                                                                    // antlers
    g.beginPath(); g.moveTo(60, -60); g.quadraticCurveTo(50, -84, 62, -106); g.moveTo(54, -80); g.quadraticCurveTo(40, -86, 36, -102); g.moveTo(56, -92); g.quadraticCurveTo(70, -94, 78, -108); g.stroke();
    g.beginPath(); g.moveTo(64, -60); g.quadraticCurveTo(66, -82, 84, -92); g.stroke();
    g.lineWidth = 7;                                                                                    // legs in full stretch
    const L = leg;
    g.beginPath(); g.moveTo(34, 8); g.quadraticCurveTo(60, 10 + L, 78, 4 + L); g.moveTo(28, 12); g.quadraticCurveTo(48, 28 - L, 66, 26 - L); g.stroke();
    g.beginPath(); g.moveTo(-32, 6); g.quadraticCurveTo(-54, 16 - L, -76, 24 - L); g.moveTo(-26, 12); g.quadraticCurveTo(-40, 30 + L, -62, 38 + L); g.stroke();
    g.beginPath(); g.ellipse(-46, -8, 8, 5, 0.7, 0, TAU); g.fill();
    g.restore();
  };
  deer(830, 122, 1, 0); deer(664, 146, 1, 8); deer(498, 170, 1, -3);
  g.lineWidth = 3.4; g.beginPath(); g.moveTo(862, 118); g.quadraticCurveTo(560, 160, 262, 204); g.stroke();
  g.save(); g.translate(196, 214); g.rotate(-0.10);                                                      // the sleigh
  g.beginPath(); g.moveTo(-92, -58); g.quadraticCurveTo(-104, -6, -66, 22); g.lineTo(48, 22); g.quadraticCurveTo(84, 14, 80, -26); g.quadraticCurveTo(62, -6, 36, -10); g.quadraticCurveTo(-28, -10, -44, -42); g.quadraticCurveTo(-58, -70, -92, -58); g.fill();
  g.lineWidth = 7; g.beginPath(); g.moveTo(-90, 46); g.lineTo(70, 46); g.quadraticCurveTo(112, 44, 108, 6); g.moveTo(-50, 22); g.lineTo(-54, 46); g.moveTo(34, 22); g.lineTo(38, 46); g.stroke();
  g.beginPath(); g.ellipse(-60, -62, 34, 38, 0.2, 0, TAU); g.fill();                                     // the sack
  g.beginPath(); g.ellipse(2, -34, 24, 30, 0, 0, TAU); g.fill(); g.beginPath(); g.arc(8, -72, 15, 0, TAU); g.fill();   // the driver
  g.beginPath(); g.moveTo(-8, -78); g.quadraticCurveTo(4, -104, -20, -104); g.quadraticCurveTo(14, -112, 24, -80); g.closePath(); g.fill(); g.beginPath(); g.arc(-21, -102, 6, 0, TAU); g.fill();
  g.lineWidth = 9; g.beginPath(); g.moveTo(10, -42); g.lineTo(52, -44); g.stroke();
  g.restore();
});

// where the spark is at time t: in from the dark, low over the snow, then up the tree
const TURNS = 5.25;
export function sparkAt(t, out = new THREE.Vector3()) {
  const y0 = 0.55;
  const helix = (k) => {
    const y = mix(y0, TOP + 0.75, k), a = 0.9 + k * TURNS * TAU, r = (k > 0.96 ? mix(radiusAt(y), 0, smooth(0.96, 1, k)) : radiusAt(Math.max(y, BASE))) + 0.55 * (1 - k * 0.7);
    return [Math.sin(a) * r, y, Math.cos(a) * r];
  };
  if (t < T.climb) {
    const k = clamp((t - T.spark) / (T.climb - T.spark)), e = k * k * (3 - 2 * k), h0 = helix(0);
    const P = [[-15, 4.6, 7.5], [-7, 1.2, 9.6], [1.5, 0.75, 8.4], h0];
    const u = 1 - e, b = [u * u * u, 3 * u * u * e, 3 * u * e * e, e * e * e];
    return out.set(...[0, 1, 2].map((i) => P.reduce((s, p, j) => s + p[i] * b[j], 0)));
  }
  const k = clamp((t - T.climb) / (T.top - T.climb));
  return out.set(...helix(1 - Math.pow(1 - k, 1.25)));
}
const litHeight = (t) => (t < T.climb ? -1 : t >= T.top ? mix(TOP + 0.8, TOP + 3, clamp((t - T.top) * 2)) : sparkAt(t).y);

export function build({ renderer, light, small, frameAbove }) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color("#050a1c");
  const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 400);
  const U = { uT: { value: 0 }, uLit: { value: -1 }, uWarm: { value: 0 }, uWave: { value: -1 }, uStar: { value: 0 }, uPx: { value: 1 }, uFlash: { value: 0 }, uMoon: { value: 0.0576 } };
  const moonDir = new THREE.Vector3(-0.40, 0.315, -0.95).normalize();

  // reflections for the gold: a dark blue night with warm lights all round
  const pm = new THREE.PMREMGenerator(renderer);
  const envScene = new THREE.Scene(); envScene.background = new THREE.Color("#0a1430");
  for (let i = 0; i < 46; i++) {
    const a = hash(i, 1) * TAU, y = hash(i, 2) * 8 - 3, big = i < 5;
    const m = new THREE.Mesh(new THREE.SphereGeometry(big ? 1.3 : 0.22 + 0.3 * hash(i, 4), 10, 8), new THREE.MeshBasicMaterial({ color: new THREE.Color(big ? "#9ec0ff" : i % 4 === 0 ? "#ff8a5a" : "#ffd28a").multiplyScalar(big ? 3 : 9) }));
    m.position.set(Math.cos(a) * 9, y, Math.sin(a) * 9); envScene.add(m);
  }
  const env = pm.fromScene(envScene, 0.02).texture; scene.environment = env; pm.dispose();

  // ---------- sky ----------
  const sky = new THREE.Mesh(new THREE.SphereGeometry(300, 48, 32), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, uniforms: { ...U, moon: { value: moonDir } },
    vertexShader: "varying vec3 vD; void main(){ vD = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }",
    fragmentShader: `varying vec3 vD; uniform vec3 moon; uniform float uT, uMoon; ${NOISE}
      void main(){ vec3 d = normalize(vD); float y = clamp(d.y, -0.05, 1.0);
        vec3 c = mix(vec3(0.022,0.044,0.125), vec3(0.0052,0.0125,0.049), smoothstep(0.0,0.38,y)); c = mix(c, vec3(0.0016,0.0040,0.019), smoothstep(0.3,0.95,y));
        float az = atan(d.x, -d.z);
        for(int i=0;i<2;i++){ float fi = float(i); float w = 0.23 + 0.10*fi + 0.055*sin(az*2.6 + fi*2.1 + uT*0.10) + 0.03*sin(az*6.3 - uT*0.16 + fi);
          float rays = 0.55 + 0.45*vn(vec2(az*22.0 + fi*9.0, uT*0.35)); float b = smoothstep(w-0.035, w+0.03, y) * exp(-max(y-w,0.0)*8.0) * rays;
          vec3 ac = mix(vec3(0.02,0.34,0.21), vec3(0.20,0.05,0.36), clamp((y-w)*4.6,0.0,1.0)); c += ac * b * 0.21 * smoothstep(2.6,0.4,abs(az-0.55)); }
        vec2 g = vec2(az*150.0/6.2831*2.6, asin(clamp(d.y,-1.0,1.0))*62.0); vec2 id = floor(g); float s = h21(id); vec2 q = fract(g) - 0.5 - (vec2(h21(id+3.1), h21(id+7.7)) - 0.5)*0.6;
        float st = smoothstep(0.90,1.0,s) * exp(-dot(q,q)*150.0) * (0.55 + 0.45*sin(uT*(1.0+4.0*h21(id+1.7)) + s*40.0)); c += vec3(0.85,0.92,1.0) * st * 1.25 * smoothstep(0.03,0.2,y);
        float m = dot(d, moon); float ang = acos(clamp(m,-1.0,1.0));
        vec3 ux = normalize(cross(moon, vec3(0,1,0))); vec3 uy = cross(ux, moon); vec2 mp = vec2(dot(d,ux), dot(d,uy)) / uMoon;
        float disc = smoothstep(uMoon + 0.0008, uMoon - 0.0008, ang); float mar = 0.72 + 0.42*fbm(mp*2.1 + 4.0) - 0.20*smoothstep(0.45,0.75,fbm(mp*1.3+9.0)); float limb = sqrt(max(0.0,1.0-dot(mp,mp)*0.92));
        c = mix(c, vec3(1.32,1.20,0.95)*mar*(0.55+0.42*limb)*0.92, disc);
        c += vec3(0.42,0.52,0.86) * (0.15*exp(-max(ang-uMoon,0.0)*20.0) + 0.045*exp(-ang*4.2)) * (1.0-disc);
        gl_FragColor = vec4(c,1.0); }`,
  }));
  scene.add(sky);

  // ---------- far ridges ----------
  for (let k = 0; k < 3; k++) {
    const R = 190 - k * 38, n = 260, pos = [], idx = [], top = [];
    for (let i = 0; i <= n; i++) {
      const a = (i / n) * TAU, x = Math.sin(a) * R, z = -Math.cos(a) * R; let h = 0, amp = 1, f = 3 + k;
      for (let o = 0; o < 6; o++) { h += amp * (1 - Math.abs(Math.sin(a * f + k * 7 + o * 1.9))); f *= 2.07; amp *= 0.47; }
      const H = (30 - k * 8) * (h / 1.9) * (0.55 + 0.45 * Math.sin(a * 2 + k)) + 5 - k;
      pos.push(x, -6, z, x, H, z); top.push(0, H, 1, H); if (i < n) idx.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 2, i * 2 + 1, i * 2 + 3);
    }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("tp", new THREE.Float32BufferAttribute(top, 2)); g.setIndex(idx);
    scene.add(new THREE.Mesh(g, new THREE.ShaderMaterial({ side: THREE.DoubleSide, uniforms: { k: { value: k } },
      vertexShader: "attribute vec2 tp; varying vec3 vP; varying vec2 vTp; void main(){ vP = position; vTp = tp; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
      fragmentShader: `uniform float k; varying vec3 vP; varying vec2 vTp; ${NOISE} void main(){ float d = vTp.y - vP.y; float az = atan(vP.x,-vP.z); float n = fbm(vec2(az*34.0, vP.y*0.34 + az*12.0)); float n2 = fbm(vec2(az*70.0+3.0, vP.y*0.5));
        float snow = smoothstep(0.38,0.62,n + 0.16*exp(-d*0.18)); float lit = smoothstep(0.42,0.66,n2 + 0.10);
        vec3 c = mix(vec3(0.008,0.015,0.040), vec3(0.046,0.074,0.165)*(0.55+0.75*lit), snow); c = mix(c, vec3(0.017,0.033,0.092), 0.62 - 0.17*k); c = mix(c, vec3(0.020,0.039,0.108), smoothstep(8.0,-2.0,vP.y)*0.85); gl_FragColor = vec4(c,1.0); }` })));
  }

  // ---------- the snow ----------
  const seg = light ? 110 : 190, gg = new THREE.PlaneGeometry(190, 190, seg, seg); gg.rotateX(-Math.PI / 2);
  { const p = gg.attributes.position; for (let i = 0; i < p.count; i++) { let x = p.getX(i), z = p.getZ(i); const r = Math.max(Math.abs(x), Math.abs(z)) / 95, s = 0.25 + 0.75 * r * r; x *= s; z *= s; p.setXYZ(i, x, heightJS(x, z), z); } }
  scene.add(new THREE.Mesh(gg, new THREE.ShaderMaterial({ uniforms: { ...U, moon: { value: moonDir } },
    vertexShader: "varying vec3 vP; varying float vD; void main(){ vP = position; vec4 mv = modelViewMatrix*vec4(position,1.0); vD = -mv.z; gl_Position = projectionMatrix*mv; }",
    fragmentShader: `varying vec3 vP; varying float vD; uniform vec3 moon; uniform float uT, uWarm, uWave, uStar; ${NOISE} ${FOG} ${HEIGHT_GL}
      float hh(vec2 p){ return hgt(p) + 0.16*fbm(p*0.55) + 0.028*fbm(p*3.4)*smoothstep(46.0,8.0,vD); }
      void main(){ vec2 p = vP.xz; float e = 0.05 + vD*0.004; float h = hh(p); vec3 n = normalize(vec3(h - hh(p+vec2(e,0)), e, h - hh(p+vec2(0,e))));
        float r = length(p); float l = clamp(dot(n, normalize(moon + vec3(0,0.22,0))), 0.0, 1.0);
        vec3 c = vec3(0.011,0.022,0.066) + vec3(0.105,0.158,0.310) * pow(l, 1.7) * 0.80;
        vec3 v = normalize(cameraPosition - vP); c += vec3(0.20,0.29,0.52) * pow(clamp(dot(reflect(-moon,n), v),0.0,1.0), 7.0) * 0.30;
        float shade = 1.0 - 0.62*exp(-r*r/7.5); vec2 sd = p - normalize(vec2(-moon.x,-moon.z))*1.0*clamp(dot(p, normalize(vec2(-moon.x,-moon.z))),0.0,11.0); shade *= 1.0 - 0.42*exp(-dot(sd,sd)/5.0)*smoothstep(12.0,2.0,r); c *= shade;
        float facing = clamp(dot(n, normalize(vec3(-p.x, 2.2, -p.y))), 0.0, 1.0);
        c += vec3(1.0,0.56,0.20) * uWarm * (1.0*exp(-r*r/26.0) + 0.26*exp(-r/8.0)) * (0.30 + 0.80*facing) * 0.62;
        c += vec3(1.0,0.72,0.36) * uStar * 0.055 * exp(-r/26.0);
        float ring = r - uWave; float w = exp(-ring*ring/(3.0+max(uWave,0.0)*0.16)) + 0.34*exp(-max(-ring,0.0)*0.13)*step(ring,0.0); c += vec3(1.0,0.66,0.28) * w * 0.55 * step(0.0,uWave) * exp(-max(uWave,0.0)*0.028);
        vec2 gp = p*17.0; vec2 id = floor(gp); vec2 q = fract(gp) - 0.5; float s = h21(id); float gl = smoothstep(0.955,1.0,s) * exp(-dot(q,q)*22.0) * pow(0.5+0.5*sin(s*90.0 + dot(v.xz,vec2(41.0,33.0)) + uT*1.3), 6.0);
        c += mix(vec3(0.75,0.88,1.0), vec3(1.0,0.78,0.45), clamp(uWarm*exp(-r/8.0),0.0,1.0)) * gl * 2.0 * smoothstep(26.0,5.0,vD);
        gl_FragColor = vec4(fogged(c, vD),1.0); }` })));

  // ---------- the forest ----------
  const pine = (() => {
    const pos = [], nor = [], tip = [], idx = []; const seg = light ? 10 : 18; let b = 0;
    for (let k = 0; k < 9; k++) { const y0 = 0.08 + k * 0.098, y1 = y0 + 0.21 - k * 0.008, r = 0.205 * (1 - k * 0.100);
      for (let i = 0; i <= seg; i++) { const a = (i / seg) * TAU + k * 0.7, j = (1 - 0.30 * (i % 2)) * (0.88 + 0.24 * hash(i % seg, k + 200)), x = Math.cos(a) * r * j, z = Math.sin(a) * r * j; pos.push(x, y0 + (i % 2) * 0.03, z, 0, y1, 0); nor.push(Math.cos(a), 0.55, Math.sin(a), Math.cos(a), 0.9, Math.sin(a)); tip.push(0, 1); if (i < seg) idx.push(b + i * 2, b + i * 2 + 1, b + i * 2 + 2); }
      b += (seg + 1) * 2; }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute("tip", new THREE.Float32BufferAttribute(tip, 1)); g.setIndex(idx); return g;
  })();
  const spots = [];
  for (let i = 0; spots.length < (light ? 230 : 420) && i < 6000; i++) {
    const a = hash(i, 11) * TAU, r = 11.5 + 62 * Math.pow(hash(i, 12), 0.8), x = Math.sin(a) * r, z = Math.cos(a) * r;
    if (z > 1.5 && Math.abs(x) < 4.5 + z * 0.62) continue;                                // the glade in front stays open
    if (z < -6 && Math.abs(x + 0.55 * z * 0.6) < 0 ) continue;
    const s = (3.6 + 5.4 * hash(i, 13)) * (r < 17 ? 0.75 : 1);
    if (inVillage(x, z, 2.6)) continue;
    if (spots.some((q) => Math.hypot(q[0] - x, q[1] - z) < 1.7)) continue;
    spots.push([x, z, s, hash(i, 14) * TAU]);
  }
  const forest = new THREE.InstancedMesh(pine, new THREE.ShaderMaterial({ side: THREE.DoubleSide, uniforms: { ...U, moon: { value: moonDir } },
    vertexShader: `attribute float tip; varying vec3 vN; varying float vD, vR, vT; varying vec3 vL; void main(){ vec4 w = instanceMatrix*vec4(position,1.0); vN = normalize(mat3(instanceMatrix)*normal); vR = length(w.xz); vT = tip; vL = position; vec4 mv = modelViewMatrix*w; vD = -mv.z; gl_Position = projectionMatrix*mv; }`,
    fragmentShader: `uniform vec3 moon; uniform float uWarm, uWave; varying vec3 vN, vL; varying float vD, vR, vT; ${NOISE} ${FOG} void main(){ vec3 n = normalize(vN); float l = clamp(dot(n, moon)*0.6+0.4,0.0,1.0);
      float fine = 0.6*vn(vL.xz*95.0 + vL.y*70.0) + 0.4*vn(vL.xz*210.0 + vL.y*150.0); float sn = smoothstep(0.50,0.74, vT*0.42 + 0.62*fine); vec3 c = mix(vec3(0.0025,0.0085,0.011), vec3(0.070,0.112,0.225), sn*0.80) * (0.18 + 0.95*l) * (0.72 + 0.5*fine);
      float ring = vR - uWave; c += vec3(1.0,0.60,0.25) * (exp(-ring*ring/9.0)*exp(-max(uWave,0.0)*0.024)*0.55*step(0.0,uWave) + uWarm*0.035*exp(-(vR-9.0)/8.0)) * (0.05+0.55*sn); gl_FragColor = vec4(fogged(c,vD),1.0); }` }), spots.length);
  { const o = new THREE.Object3D(); spots.forEach(([x, z, s, a], i) => { o.position.set(x, heightJS(x, z) - 0.25, z); o.rotation.set(0, a, 0); o.scale.set(s * (0.86 + 0.3 * hash(i, 15)), s, s * (0.86 + 0.3 * hash(i, 15))); o.updateMatrix(); forest.setMatrixAt(i, o.matrix); }); }
  forest.frustumCulled = false; scene.add(forest);

  // ---------- the village ----------
  const V = { pos: [], nor: [], col: [], win: [], idx: [] }; const winPts = [];
  const quad = (a, b, c, d, n, col, win) => { const s = V.pos.length / 3; for (const p of [a, b, c, d]) { V.pos.push(...p); V.nor.push(...n); V.col.push(...col); V.win.push(win); } V.idx.push(s, s + 1, s + 2, s, s + 2, s + 3); };
  VILLAGE.forEach(([cx, cz, w, h, dp, turn, steeple], i) => {
    const gy = heightJS(cx, cz) - 0.2, ca = Math.cos(turn), sa = Math.sin(turn), at = (x, y, z) => [cx + x * ca + z * sa, gy + y, cz - x * sa + z * ca], nn = (x, y, z) => [x * ca + z * sa, y, -x * sa + z * ca];
    const dist = Math.hypot(cx, cz), wall = [0.030 + 0.02 * hash(i, 21), 0.019, 0.017], X = w / 2, Z = dp / 2, snow = [0.105, 0.155, 0.300], R = h + w * 0.44, o = 0.24;
    quad(at(-X, 0, Z), at(X, 0, Z), at(X, h, Z), at(-X, h, Z), nn(0, 0, 1), wall, 0); quad(at(X, 0, -Z), at(-X, 0, -Z), at(-X, h, -Z), at(X, h, -Z), nn(0, 0, -1), wall, 0);
    quad(at(X, 0, Z), at(X, 0, -Z), at(X, h, -Z), at(X, h, Z), nn(1, 0, 0), wall, 0); quad(at(-X, 0, -Z), at(-X, 0, Z), at(-X, h, Z), at(-X, h, -Z), nn(-1, 0, 0), wall, 0);
    quad(at(-X, h, Z), at(X, h, Z), at(0, R, Z), at(0, R, Z), nn(0, 0, 1), wall, 0); quad(at(X, h, -Z), at(-X, h, -Z), at(0, R, -Z), at(0, R, -Z), nn(0, 0, -1), wall, 0);
    for (const s of [-1, 1]) { const ex = X + o, ey = h - o * 0.86, th = 0.16; quad(at(s * ex, ey + th, Z + o), at(s * ex, ey + th, -Z - o), at(0, R + th, -Z - o), at(0, R + th, Z + o), nn(s * 0.65, 0.76, 0), snow, 0); quad(at(s * ex, ey - 0.05, Z + o), at(0, R - 0.05, Z + o), at(0, R + th, Z + o), at(s * ex, ey + th, Z + o), nn(0, 0, 1), snow, 0); }
    quad(at(X * 0.35, h, -0.2), at(X * 0.35 + 0.34, h, -0.2), at(X * 0.35 + 0.34, R + 0.45, -0.2), at(X * 0.35, R + 0.45, -0.2), nn(0, 0, 1), wall, 0); quad(at(X * 0.35, R + 0.45, -0.2), at(X * 0.35 + 0.34, R + 0.45, -0.2), at(X * 0.35 + 0.34, R + 0.6, -0.5), at(X * 0.35, R + 0.6, -0.5), nn(0, 1, 0), snow, 0);
    const pane = (x, y, ww, hh, face) => { const e = 0.02, at2 = face === "z" ? (u, v) => at(u, v, Z + e) : (u, v) => at(face * (X + e), v, -face * u); const n = face === "z" ? nn(0, 0, 1) : nn(face, 0, 0); quad(at2(x - ww / 2, y), at2(x + ww / 2, y), at2(x + ww / 2, y + hh), at2(x - ww / 2, y + hh), n, [1, 0.60, 0.22], dist + 1 + 3 * hash(i, y + x)); winPts.push([...at2(x, y + hh / 2), dist, ww]); };
    pane(-X * 0.48, h * 0.36, w * 0.20, h * 0.34, "z"); pane(X * 0.48, h * 0.36, w * 0.20, h * 0.34, "z"); pane(0, h * 1.02, w * 0.16, h * 0.24, "z");
    pane(-Z * 0.4, h * 0.36, dp * 0.2, h * 0.34, 1); pane(Z * 0.4, h * 0.36, dp * 0.2, h * 0.34, 1); pane(-Z * 0.4, h * 0.36, dp * 0.2, h * 0.34, -1); pane(Z * 0.4, h * 0.36, dp * 0.2, h * 0.34, -1);
  });
  const vg = new THREE.BufferGeometry(); vg.setAttribute("position", new THREE.Float32BufferAttribute(V.pos, 3)); vg.setAttribute("normal", new THREE.Float32BufferAttribute(V.nor, 3)); vg.setAttribute("col", new THREE.Float32BufferAttribute(V.col, 3)); vg.setAttribute("win", new THREE.Float32BufferAttribute(V.win, 1)); vg.setIndex(V.idx);
  scene.add(new THREE.Mesh(vg, new THREE.ShaderMaterial({ side: THREE.DoubleSide, uniforms: { ...U, moon: { value: moonDir } },
    vertexShader: "attribute vec3 col; attribute float win; varying vec3 vN, vC; varying float vW, vD; void main(){ vN = normal; vC = col; vW = win; vec4 mv = modelViewMatrix*vec4(position,1.0); vD = -mv.z; gl_Position = projectionMatrix*mv; }",
    fragmentShader: `uniform vec3 moon; uniform float uWave; varying vec3 vN, vC; varying float vW, vD; ${FOG} void main(){ float l = clamp(dot(normalize(vN), moon)*0.55+0.45,0.0,1.0); vec3 c = vC*(0.22+0.95*l); if(vW > 0.5){ float on = smoothstep(vW, vW+1.6, uWave); c = mix(vec3(0.012,0.018,0.036), vC*vec3(2.3,1.9,1.5), on); gl_FragColor = vec4(c,1.0); } else gl_FragColor = vec4(fogged(c,vD),1.0); }` })));

  const dot = softDot();
  // glow in front of each window
  const pts = (count, attrs, vs, fs, extra = {}) => {
    const g = new THREE.BufferGeometry(); for (const [k, v, n] of attrs) g.setAttribute(k, new THREE.Float32BufferAttribute(v, n));
    const m = new THREE.Points(g, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { ...U, map: { value: dot }, ...extra }, vertexShader: vs, fragmentShader: fs }));
    m.frustumCulled = false; return m;
  };
  scene.add(pts(winPts.length, [["position", winPts.flatMap((p) => p.slice(0, 3)), 3], ["a", winPts.flatMap((p) => [p[3], p[4]]), 2]],
    "attribute vec2 a; uniform float uWave, uPx; varying float vA; void main(){ vA = smoothstep(a.x+1.0, a.x+3.5, uWave); vec4 mv = modelViewMatrix*vec4(position,1.0); mv.z += 0.5; gl_PointSize = a.y*5.6*uPx/-mv.z; gl_Position = projectionMatrix*mv; }",
    "uniform sampler2D map; varying float vA; void main(){ gl_FragColor = vec4(vec3(1.0,0.55,0.18)*0.42*vA, texture2D(map, gl_PointCoord).a); }"));

  // ---------- the tree ----------
  const tree = new THREE.Group(); scene.add(tree);
  const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.36, 3, 14), new THREE.MeshStandardMaterial({ color: "#2b1b12", roughness: 1, envMapIntensity: 0.2 })); trunk.position.y = 1; tree.add(trunk);
  const inner = new THREE.Mesh(new THREE.ConeGeometry(2.55, 8.6, 24, 1, true), new THREE.MeshBasicMaterial({ color: new THREE.Color(0.0025, 0.0075, 0.007) })); inner.position.y = 5.2; tree.add(inner);
  const bg = new THREE.PlaneGeometry(1, 0.62, 6, 2); { const p = bg.attributes.position, n = bg.attributes.normal; for (let i = 0; i < p.count; i++) { const x = p.getX(i) + 0.5, w = p.getY(i); p.setXYZ(i, x, 0.10 * x - 0.30 * x * x - 0.42 * w * w, w); n.setXYZ(i, 0.62, 0.75, w * 0.9); } }
  const btex = branchTexture(small || light ? 256 : 512);
  const B = []; const levels = 31;
  for (let l = 0; l < levels; l++) {
    const f = l / (levels - 1), y = mix(BASE + 0.35, TOP - 0.25, Math.pow(f, 0.94)), r = radiusAt(y - 0.25) * 1.06, n = Math.round(mix(29, 7, Math.pow(f, 0.8)) * (light ? 0.78 : 1));
    for (let i = 0; i < n; i++) { const j = l * 101 + i, a = ((i + (l % 2) * 0.5 + (hash(j, 31) - 0.5) * 0.6) / n) * TAU; B.push([y + (hash(j, 32) - 0.5) * 0.22, a, r * (0.84 + 0.26 * hash(j, 33)), 0.10 - 0.30 * (1 - f) + (hash(j, 34) - 0.5) * 0.18 + f * 0.42, (hash(j, 35) - 0.5) * 0.9]); }
  }
  const foliage = new THREE.MeshStandardMaterial({ map: btex, alphaTest: 0.42, side: THREE.DoubleSide, roughness: 0.92, metalness: 0, envMapIntensity: 0.16 });
  foliage.onBeforeCompile = (s) => {
    Object.assign(s.uniforms, U);
    s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vW2;").replace("#include <project_vertex>", "#include <project_vertex>\n vW2 = (instanceMatrix * vec4(transformed,1.0)).xyz;");
    s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>\nvarying vec3 vW2; uniform float uLit, uWarm, uFlash, uT; ${NOISE}`)
      .replace("#include <emissivemap_fragment>", `#include <emissivemap_fragment>
        float on = smoothstep(vW2.y - 0.5, vW2.y + 0.9, uLit); float an = atan(vW2.x, vW2.z); float pool = 0.42 + 0.95*pow(vn(vec2(an*6.5, vW2.y*2.3)), 1.5); float depth = smoothstep(0.45, 1.0, length(vW2.xz) / (3.75*pow(clamp(1.0-(vW2.y-0.75)/9.35,0.0,1.0),0.9)+0.35));
        float front = exp(-sq((uLit - vW2.y - 0.1)/0.75));
        totalEmissiveRadiance += diffuseColor.rgb * vec3(1.0,0.62,0.12) * (on * pool * (0.32 + 1.0*depth) * 3.3 + front * 2.4 + uFlash * smoothstep(5.0,10.0,vW2.y) * 2.2);`);
  };
  const branches = new THREE.InstancedMesh(bg, foliage, B.length);
  { const o = new THREE.Object3D(); o.rotation.order = "YZX"; B.forEach(([y, a, len, tilt, roll], i) => { o.position.set(Math.cos(a) * 0.05, y, -Math.sin(a) * 0.05); o.rotation.set(roll, a, tilt); o.scale.set(len, len, len * 0.86); o.updateMatrix(); branches.setMatrixAt(i, o.matrix); }); }
  branches.frustumCulled = false; tree.add(branches);

  // strings of light: one long spiral, bulbs sitting just outside the needles
  const bulbs = [], NB = light ? 360 : 560; const tint = [[1, 0.58, 0.20], [1, 0.60, 0.22], [1, 0.68, 0.32], [1, 0.16, 0.10], [1, 0.60, 0.22], [0.16, 0.45, 1], [1, 0.62, 0.26], [0.18, 0.9, 0.32]];
  for (let i = 0; i < NB; i++) { const k = i / (NB - 1), f = 1 - Math.pow(1 - k, 0.62), y = mix(BASE + 0.15, TOP - 0.1, f), a = f * 11.5 * TAU + 0.4, sag = 0.10 * Math.sin(i * 0.9), r = radiusAt(y) * (0.97 + 0.07 * hash(i, 51)) + 0.05; const c = tint[i % tint.length]; bulbs.push({ p: [Math.sin(a) * r, y + sag, Math.cos(a) * r], c, s: 0.8 + 0.5 * hash(i, 52), h: hash(i, 53) }); }
  tree.add(pts(NB, [["position", bulbs.flatMap((b) => b.p), 3], ["col", bulbs.flatMap((b) => b.c), 3], ["a", bulbs.flatMap((b) => [b.s, b.h]), 2]],
    `attribute vec3 col; attribute vec2 a; uniform float uLit, uT, uPx; varying vec3 vC; varying float vA; void main(){ float on = smoothstep(position.y-0.05, position.y+0.18, uLit); float pop = exp(-(uLit-position.y-0.30)*(uLit-position.y-0.30)/0.1764); float tw = 0.74 + 0.26*sin(uT*(1.6+3.2*a.y) + a.y*50.0); vC = col*(1.0 + pop*0.35); vA = on*(tw + pop*0.25);
      vec4 mv = modelViewMatrix*vec4(position,1.0); vec3 out3 = normalize((modelViewMatrix*vec4(position.x,0.0,position.z,0.0)).xyz); vA *= smoothstep(-0.45,0.1,out3.z); mv.z += 0.16; gl_PointSize = a.x*(0.50+0.16*pop)*uPx/-mv.z; gl_Position = projectionMatrix*mv; }`,
    "varying vec3 vC; varying float vA; void main(){ float r = length(gl_PointCoord-0.5)*2.0; float core = smoothstep(0.20,0.10,r); float halo = pow(max(0.0,1.0-r),2.6); gl_FragColor = vec4((mix(vC,vec3(1.0,0.93,0.80),0.42)*core*2.3 + vC*halo*0.55)*vA, 1.0); }"));

  // ornaments: abacus beads in gold, ruby, champagne and emerald
  const bead = (() => { const p = []; const prof = [[0.10, -0.33], [0.17, -0.335], [0.30, -0.24], [0.44, -0.10], [0.50, -0.025], [0.50, 0.025], [0.44, 0.10], [0.30, 0.24], [0.17, 0.335], [0.10, 0.33]]; prof.forEach(([r, y]) => p.push(new THREE.Vector2(r, y))); const g = new THREE.LatheGeometry(new THREE.SplineCurve(p).getPoints(light ? 12 : 22), light ? 18 : 30); g.computeVertexNormals(); return g; })();
  const NO = 104, ornMat = new THREE.MeshPhysicalMaterial({ metalness: 0.92, roughness: 0.17, clearcoat: 1, clearcoatRoughness: 0.08, envMapIntensity: 1 });
  const orn = new THREE.InstancedMesh(bead, ornMat, NO), caps = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.075, 0.095, 0.13, 12), new THREE.MeshStandardMaterial({ color: "#f3cf7e", metalness: 1, roughness: 0.25 }), NO);
  const ornC = ["#ffc24a", "#d5132e", "#ffc24a", "#ffe2b8", "#0c9a5a", "#d5132e"].map((c) => new THREE.Color(c)); const ornP = [];
  { const o = new THREE.Object3D(); for (let i = 0; i < NO; i++) { const f = (i + 0.5) / NO, y = mix(BASE + 0.35, TOP - 1.0, 1 - Math.pow(1 - f, 0.60)), a = i * 2.39996 + 0.3, r = radiusAt(y) * 1.0 + 0.10, s = mix(0.60, 0.36, y / TOP) * (0.86 + 0.28 * hash(i, 61)); o.position.set(Math.sin(a) * r, y - 0.16, Math.cos(a) * r); o.rotation.set((hash(i, 62) - 0.5) * 0.22, a, (hash(i, 63) - 0.5) * 0.22); o.scale.setScalar(s); o.updateMatrix(); orn.setMatrixAt(i, o.matrix); orn.setColorAt(i, ornC[i % ornC.length]); ornP.push(y); o.translateY(0.38 * s); o.updateMatrix(); caps.setMatrixAt(i, o.matrix); } }
  orn.frustumCulled = caps.frustumCulled = false; tree.add(orn, caps);

  // a garland of small gold beads in swags
  const gar = []; for (let k = 0; k < 6; k++) { const y0 = 1.75 + k * 1.42, r = radiusAt(y0) + 0.14, sw = Math.max(5, Math.round(r * 3.1)), per = Math.round((r * TAU) / 0.125); for (let i = 0; i < per; i++) { const u = (i / per) * sw, f = u - Math.floor(u), a = (i / per) * TAU + k; gar.push([Math.sin(a) * (r + 0.05), y0 - 0.44 * 4 * f * (1 - f) * 0.9, Math.cos(a) * (r + 0.05)]); } }
  const garland = new THREE.InstancedMesh(new THREE.SphereGeometry(0.043, 8, 6), new THREE.MeshStandardMaterial({ color: "#ffd27a", metalness: 1, roughness: 0.22 }), gar.length);
  { const m = new THREE.Matrix4(); gar.forEach((p, i) => garland.setMatrixAt(i, m.makeTranslation(...p))); } garland.frustumCulled = false; tree.add(garland);

  // the star
  const sg = new THREE.BufferGeometry(); { const p = [], ring = Array.from({ length: 10 }, (_, i) => { const a = (i / 10) * TAU, r = i % 2 ? 0.30 : 0.74; return [Math.sin(a) * r, Math.cos(a) * r, 0]; }); for (let i = 0; i < 10; i++) { const a = ring[i], b = ring[(i + 1) % 10]; p.push(...b, ...a, 0, 0, 0.23, ...a, ...b, 0, 0, -0.23); } sg.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); sg.computeVertexNormals(); }
  const starMat = new THREE.MeshStandardMaterial({ color: "#ffcf6b", metalness: 1, roughness: 0.24, emissive: "#ff9d2e", emissiveIntensity: 0, flatShading: true });
  const star = new THREE.Mesh(sg, starMat); star.position.y = TOP + 0.80; tree.add(star);
  const sprite = (map, color, s) => { const m = new THREE.Sprite(new THREE.SpriteMaterial({ map, color, blending: THREE.AdditiveBlending, transparent: true, depthWrite: false, opacity: 0 })); m.scale.set(s, s, 1); return m; };
  const halo = sprite(dot, "#ffb24d", 7), rays = sprite(rayTexture(), "#ffd99a", 7); halo.position.copy(star.position); rays.position.copy(star.position); tree.add(halo, rays);

  // presents
  const box = new THREE.BoxGeometry(1, 1, 1), giftC = [["#a50f24", "#ffd27a"], ["#0b5b3b", "#fff0cf"], ["#f1e3c4", "#b3122a"], ["#163a7a", "#ffd27a"], ["#b77a1c", "#fff0cf"]];
  for (let i = 0; i < 11; i++) { const a = -1.25 + i * 0.25 + (hash(i, 71) - 0.5) * 0.12, r = 2.75 + 0.95 * hash(i, 72), w = 0.55 + 0.55 * hash(i, 73), h = 0.38 + 0.5 * hash(i, 74), g = new THREE.Group(), [c, rb] = giftC[i % 5]; const m = new THREE.MeshPhysicalMaterial({ color: c, roughness: 0.38, metalness: 0.15, clearcoat: 0.6, envMapIntensity: 0.5 }), rm = new THREE.MeshStandardMaterial({ color: rb, roughness: 0.25, metalness: 0.75, envMapIntensity: 0.8 });
    const add = (sx, sy, sz, y, mat) => { const b = new THREE.Mesh(box, mat); b.scale.set(sx, sy, sz); b.position.y = y; g.add(b); }; add(w, h, w, h / 2, m); add(w * 1.06, h * 0.2, w * 1.06, h * 0.93, m); add(w * 0.17, h * 1.05, w * 1.075, h * 0.52, rm); add(w * 1.075, h * 1.05, w * 0.17, h * 0.52, rm);
    for (const s of [-1, 1]) { const b = new THREE.Mesh(new THREE.TorusGeometry(w * 0.15, w * 0.045, 8, 18), rm); b.position.set(s * w * 0.13, h * 1.13, 0); b.rotation.set(0.5, 0, s * 0.7); g.add(b); }
    g.position.set(Math.sin(a) * r, 0.02, Math.cos(a) * r); g.rotation.y = a + (hash(i, 75) - 0.5); tree.add(g); }

  // ---------- light ----------
  scene.add(new THREE.HemisphereLight("#32508f", "#070d1c", 0.62));
  const moonL = new THREE.DirectionalLight("#a9c3ff", 1.9); moonL.position.copy(moonDir).multiplyScalar(30); scene.add(moonL);
  const face = new THREE.DirectionalLight("#7f9ee6", 0.42); face.position.set(6, 7, 14); scene.add(face);
  const sparkL = new THREE.PointLight("#ffb45a", 0, 11, 1.7); scene.add(sparkL);
  const warmL = new THREE.PointLight("#ff9f4a", 0, 16, 1.5); warmL.position.set(1.5, 1.6, 6.2); scene.add(warmL);
  const starL = new THREE.PointLight("#ffc069", 0, 12, 1.4); starL.position.set(0, TOP + 0.9, 1.4); scene.add(starL);

  // ---------- the spark and its trail ----------
  const NT = light ? 900 : 1900, tp = [], ta = [], td = [], v3 = new THREE.Vector3();
  for (let i = 0; i < NT; i++) { const b = T.spark + (T.top - T.spark) * (i / NT); sparkAt(b, v3); tp.push(v3.x + (hash(i, 81) - 0.5) * 0.16, v3.y + (hash(i, 82) - 0.5) * 0.16, v3.z + (hash(i, 83) - 0.5) * 0.16); ta.push(b, 0.5 + 1.5 * Math.pow(hash(i, 84), 2.4), 0.7 + 1.5 * hash(i, 85)); td.push(hash(i, 86) - 0.5, hash(i, 87) * 0.5, hash(i, 88) - 0.5); }
  scene.add(pts(NT, [["position", tp, 3], ["a", ta, 3], ["d", td, 3]],
    "attribute vec3 a, d; uniform float uT, uPx; varying float vA; varying float vK; void main(){ float age = uT - a.x; float k = age/a.y; vK = k; vA = step(0.0,age)*step(k,1.0)*pow(1.0-clamp(k,0.0,1.0),1.6); vec3 p = position + d*age*0.55 - vec3(0,0.32*age*age,0); vec4 mv = modelViewMatrix*vec4(p,1.0); mv.z += 0.3; gl_PointSize = a.z*0.165*uPx/-mv.z; gl_Position = projectionMatrix*mv; }",
    "varying float vA, vK; void main(){ float r = length(gl_PointCoord-0.5)*2.0; float c = smoothstep(0.34,0.0,r)*1.25 + pow(max(0.0,1.0-r),2.4)*0.30; gl_FragColor = vec4(mix(vec3(1.0,0.86,0.58), vec3(1.0,0.42,0.12), vK)*c*vA, 1.0); }"));
  const head = sprite(dot, "#ffdca0", 1.9), headRay = sprite(rays.material.map, "#ffe6b8", 2.6); scene.add(head, headRay);

  // the burst when the star catches, falling as gold dust
  const NS = light ? 420 : 900, bd = [], ba = []; for (let i = 0; i < NS; i++) { const a = hash(i, 91) * TAU, u = hash(i, 92) * 1.7 - 0.7, s = Math.sqrt(Math.max(0, 1 - u * u)), v = 1.4 + 5.6 * Math.pow(hash(i, 93), 1.6); bd.push(Math.cos(a) * s * v, u * v * 0.8 + 0.6, Math.sin(a) * s * v); ba.push(1.6 + 3.8 * hash(i, 94), 0.6 + 1.5 * hash(i, 95), hash(i, 96)); }
  scene.add(pts(NS, [["position", bd, 3], ["a", ba, 3]],
    `attribute vec3 a; uniform float uT, uPx; varying float vA; void main(){ float t = uT - ${T.top.toFixed(2)}; float k = t/a.x; vA = step(0.0,t)*step(k,1.0)*pow(1.0-clamp(k,0.0,1.0),1.3)*(0.55+0.45*sin(uT*14.0+a.z*60.0)); float dr = (1.0-exp(-t*1.5))/1.5; vec3 p = vec3(0.0,${(TOP + 0.8).toFixed(2)},0.0) + position*dr - vec3(0,0.42*t*t*0.5,0); vec4 mv = modelViewMatrix*vec4(p,1.0); gl_PointSize = a.y*0.17*uPx/-mv.z; gl_Position = projectionMatrix*mv; }`,
    "varying float vA; void main(){ float r = length(gl_PointCoord-0.5)*2.0; gl_FragColor = vec4(vec3(1.0,0.76,0.38)*(smoothstep(0.4,0.0,r)*2.4+pow(max(0.0,1.0-r),2.2)*0.6)*vA,1.0); }"));

  // ---------- falling snow ----------
  const NF = light ? 900 : 2300, fp = [], fa = []; for (let i = 0; i < NF; i++) { fp.push((hash(i, 101) - 0.5) * 44, hash(i, 102) * 20, (hash(i, 103) - 0.5) * 44); fa.push(0.7 + 0.9 * hash(i, 104), 0.5 + 1.1 * Math.pow(hash(i, 105), 2), hash(i, 106) * TAU); }
  const snow = pts(NF, [["position", fp, 3], ["a", fa, 3]],
    "attribute vec3 a; uniform float uT, uPx, uWarm; varying float vA; varying float vW; void main(){ vec3 p = position; p.y = mod(p.y - uT*a.x*0.85, 20.0) - 0.4; p.x += sin(uT*0.7*a.x + a.z)*0.6; p.z += cos(uT*0.5*a.x + a.z*1.7)*0.5; p.xz = mod(p.xz - cameraPosition.xz + 22.0, 44.0) - 22.0 + cameraPosition.xz; vec4 mv = modelViewMatrix*vec4(p,1.0); float d = -mv.z; vA = smoothstep(0.7,2.4,d)*smoothstep(34.0,16.0,d)*mix(0.42,0.85,smoothstep(2.0,8.0,d)); vW = uWarm*exp(-length(p.xz)/5.5); gl_PointSize = min(a.y*0.095*uPx/d, uPx*0.016); gl_Position = projectionMatrix*mv; }",
    "varying float vA, vW; void main(){ float r = length(gl_PointCoord-0.5)*2.0; float s = smoothstep(1.0,0.15,r); gl_FragColor = vec4(mix(vec3(0.62,0.74,1.0), vec3(1.0,0.74,0.44), clamp(vW,0.0,0.85))*s*vA*0.62,1.0); }");
  snow.name = "snow"; scene.add(snow);

  // ---------- the sleigh across the moon ----------
  const sleigh = new THREE.Mesh(new THREE.PlaneGeometry(1, 0.3125), new THREE.MeshBasicMaterial({ map: sleighTexture(), transparent: true, depthWrite: false, fog: false })); scene.add(sleigh);
  const mx = new THREE.Vector3().crossVectors(moonDir, new THREE.Vector3(0, 1, 0)).normalize(), my = new THREE.Vector3().crossVectors(mx, moonDir);

  // ---------- the camera ----------
  // [t, angle round the tree, distance, height, looking at height, sideways look, how far the final framing has set in]
  const KEYS = [[0, -0.62, 15.5, 0.95, 2.5, -4.4, 0], [1.3, -0.52, 13.6, 1.05, 2.3, -2.6, 0], [2.5, -0.30, 11.2, 1.7, 2.3, -0.2, 0], [4.2, 0.02, 11.4, 4.2, 5.2, 0, 0], [5.6, 0.13, 10.0, 8.0, 8.9, 0, 0], [6.5, 0.15, 9.4, 9.9, 10.2, 0, 0], [8.6, 0.10, 22.6, 4.1, 5.35, 0, 1], [16, 0.02, 23.2, 4.0, 5.35, 0, 1], [60, -0.02, 23.6, 4.0, 5.35, 0, 1]];
  const sample = (t) => { let i = 0; while (i < KEYS.length - 2 && t > KEYS[i + 1][0]) i++; const a = KEYS[i], b = KEYS[i + 1], p = KEYS[Math.max(0, i - 1)], n = KEYS[Math.min(KEYS.length - 1, i + 2)], h = b[0] - a[0], u = clamp((t - a[0]) / h), u2 = u * u, u3 = u2 * u; return a.map((_, j) => { if (j === 0) return t; const slope = (x, y, z) => { const l = (y[j] - x[j]) / (y[0] - x[0] || 1), r = (z[j] - y[j]) / (z[0] - y[0] || 1); return l * r <= 0 ? 0 : (2 * l * r) / (l + r); }; const m0 = i === 0 ? (b[j] - a[j]) / h : slope(p, a, b), m1 = slope(a, b, n); return (2 * u3 - 3 * u2 + 1) * a[j] + (u3 - 2 * u2 + u) * h * m0 + (-2 * u3 + 3 * u2) * b[j] + (u3 - u2) * h * m1; }); };
  let W = 1, H = 1, view = null;
  const look = new THREE.Vector3(), CROWN = new THREE.Vector3(0, TOP + 1.4, 0), FOOT = new THREE.Vector3(0, 0, 3.8);
  function place(t) {
    const asp = W / H, portrait = asp < 0.95, k = sample(t);
    let [, a, r, y, ly, lx, fin] = k; fin = clamp(fin);
    // a tall screen needs more distance to keep the tree in it
    const need = portrait ? mix(mix(1.12, 1.5, clamp((0.75 - asp) / 0.3)), mix(1.05, 1.52, clamp((0.8 - asp) / 0.34)), fin) : 1;
    r *= need;
    if (view) { a = view.a; r = view.r; y = view.y; ly = view.ly; lx = view.lx || 0; }
    camera.position.set(Math.sin(a) * r, y, Math.cos(a) * r); camera.position.y = Math.max(camera.position.y, heightJS(camera.position.x, camera.position.z) + 0.55);
    look.set(lx * Math.cos(a), ly, -lx * Math.sin(a)); camera.lookAt(look);
    camera.fov = view?.fov || 35; camera.aspect = asp;
    // the wish has its own place: beside the tree on a wide screen, under it on a tall one
    const sx = view ? (view.sx || 0) : portrait ? 0 : -0.185 * fin * clamp((asp - 0.95) / 0.5), sy = view ? (view.sy || 0) : portrait ? mix(0.02, 0.155, fin) : mix(0, -0.012, fin);
    if (portrait && !view) return frameAbove(camera, W, H, sy, fin, CROWN, FOOT, 0.05);
    if (sx || sy) camera.setViewOffset(W, H, sx * W, sy * H, W, H); else camera.clearViewOffset();
    camera.updateProjectionMatrix();
  }

  function update(t) {
    const lit = litHeight(t), k = clamp((lit - BASE) / (TOP - BASE)), on = smooth(0, 1, k), st = smooth(T.top - 0.05, T.top + 0.25, t), fl = Math.exp(-Math.pow((t - T.top - 0.08) / 0.22, 2));
    U.uT.value = t; U.uLit.value = lit; U.uWarm.value = on * (0.94 + 0.06 * Math.sin(t * 2.1)); U.uStar.value = st; U.uFlash.value = fl;
    U.uWave.value = t > T.wave ? (t - T.wave) * 15 + Math.pow(Math.max(0, t - T.wave), 1.6) * 5 : -20;
    place(t);
    const sp = sparkAt(t, v3), vis = smooth(T.spark, T.spark + 0.3, t) * (1 - smooth(T.top - 0.05, T.top + 0.15, t)), fk = 0.9 + 0.1 * Math.sin(t * 31);
    head.position.copy(sp); headRay.position.copy(sp); head.material.opacity = vis * 0.62; headRay.material.opacity = vis * 0.55; headRay.material.rotation = t * 0.6; const hs = 2.2 * fk; headRay.scale.set(hs, hs, 1);
    sparkL.position.copy(sp); sparkL.intensity = vis * 22 * fk; warmL.intensity = on * 9; starL.intensity = st * 9 + fl * 40;
    starMat.emissiveIntensity = st * 1.15 + fl * 3.2; star.rotation.y = 0.35 * Math.sin(t * 0.5) + camera.position.x * 0.02; star.lookAt(camera.position.x * 0.8, star.position.y, camera.position.z);
    halo.material.opacity = st * 0.42 + fl * 0.3; const hz = 5.6 + fl * 7; halo.scale.set(hz, hz, 1); rays.material.opacity = st * (0.44 + 0.07 * Math.sin(t * 1.7)) + fl * 0.42; const rz = 5.2 + fl * 6.5; rays.scale.set(rz, rz, 1); rays.material.rotation = 0;
    ornMat.envMapIntensity = 0.16 + 1.25 * on; garland.material.envMapIntensity = 0.14 + 1.25 * on; caps.material.envMapIntensity = 0.2 + on; starMat.envMapIntensity = 0.3 + 0.9 * on;
    const m = (t - (T.back + 1.5)) / 4.6, q = mix(-1.7, 1.7, m); sleigh.visible = m > -0.2 && m < 1.2 && !view?.noSleigh;
    if (sleigh.visible) { const D = 280, S = D * 0.058; sleigh.position.copy(camera.position).addScaledVector(moonDir, D).addScaledVector(mx, q * S).addScaledVector(my, S * (0.02 + 0.10 * q + 0.03 * Math.sin(t * 2.2))); sleigh.lookAt(camera.position); const s = S * 1.36; sleigh.scale.set(s, s, 1); sleigh.material.opacity = smooth(-1.55, -0.95, q) * (1 - smooth(0.95, 1.55, q)); }
  }
  function resize(w, h, pr) { W = w; H = h; U.uPx.value = (h * pr) / (2 * Math.tan(THREE.MathUtils.degToRad(17.5))); }
  // the lights' places on the screen, for the sign-in page (tools only)
  const project = () => { const out = [], c = new THREE.Vector3(); tree.updateMatrixWorld(); camera.updateMatrixWorld(); bulbs.forEach((b) => { c.set(...b.p); const o = new THREE.Vector3(b.p[0], 0, b.p[2]).normalize().dot(new THREE.Vector3(camera.position.x, 0, camera.position.z).normalize()); if (o < 0.25) return; const d = c.distanceTo(camera.position); c.project(camera); if (Math.abs(c.x) < 1 && Math.abs(c.y) < 1) out.push([+((c.x + 1) / 2).toFixed(4), +((1 - c.y) / 2).toFixed(4), b.c, +(b.s / d).toFixed(4)]); }); return out; };
  return { scene, camera, update, resize, busy: T.top + 0.12, bloom: { strength: 0.22, radius: 0.55, threshold: 0.95 }, exposure: 1.04, setView: (v) => { view = v; if (v?.moon) moonDir.set(...v.moon).normalize(); if (v?.moonSize) U.uMoon.value = v.moonSize; }, project };
}

// x, z, width, wall height, depth, turn
const VILLAGE = [[-15, -13, 2.8, 1.7, 2.6, 0.5], [-20.5, -9.5, 2.5, 1.5, 2.9, 0.9], [-19, -17.5, 3.1, 1.9, 2.8, 0.35], [-26, -14.5, 2.7, 1.6, 2.6, 0.75], [-11.5, -21, 2.9, 1.7, 2.7, 0.2], [-25, -23, 3.0, 1.8, 2.8, 0.45], [-17, -27, 2.7, 1.6, 2.6, 0.3], [14, -14.5, 2.9, 1.8, 2.6, -0.45], [19.5, -10, 2.6, 1.6, 2.8, -0.85], [21, -18.5, 3.1, 1.9, 2.8, -0.55], [12, -23.5, 2.7, 1.6, 2.6, -0.15], [27, -14, 2.7, 1.6, 2.7, -0.8], [18, -28, 3.0, 1.8, 2.8, -0.35], [3.5, -30, 2.9, 1.7, 2.7, 0.05], [-5, -33, 2.7, 1.6, 2.6, 0.1]];
function inVillage(x, z, m) { return VILLAGE.some((v) => Math.hypot(v[0] - x, v[1] - z) < v[2] * 0.75 + m); }
