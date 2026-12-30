// What the festival worlds of 2027 share (2026-12-29): the maths, the noise,
// small round lights, birds, and the camera that keeps the subject beside the
// wish on a wide screen and above it on a tall one. A world keeps its own
// place, light and story; nothing here decides what a festival looks like.
import * as THREE from "three";

export const TAU = Math.PI * 2;
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const mix = (a, b, k) => a + (b - a) * k;
export const smooth = (a, b, x) => { const k = clamp((x - a) / (b - a)); return k * k * (3 - 2 * k); };
export const hash = (i, k = 0) => { const v = Math.sin(i * 12.9898 + k * 78.233) * 43758.5453; return v - Math.floor(v); };

// sq(x), not pow(x, 2.0): pow of a negative number is undefined, and some phones draw it black
export const GLSL = `
float sq(float x){ return x*x; }
float h21(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float vn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f); return mix(mix(h21(i), h21(i+vec2(1,0)), f.x), mix(h21(i+vec2(0,1)), h21(i+vec2(1,1)), f.x), f.y); }
float fbm(vec2 p){ float a = 0.5, s = 0.0; for(int i=0;i<5;i++){ s += a*vn(p); p = mat2(1.6,1.2,-1.2,1.6)*p + 17.1; a *= 0.5; } return s; }`;

export function canvasTexture(w, h, paint, srgb = true) {
  const cv = document.createElement("canvas"); cv.width = w; cv.height = h;
  paint(cv.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(cv);
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}
export const softDot = () => canvasTexture(128, 128, (g) => {
  const r = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  r.addColorStop(0, "rgba(255,255,255,1)"); r.addColorStop(0.18, "rgba(255,255,255,.55)"); r.addColorStop(0.5, "rgba(255,255,255,.12)"); r.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = r; g.fillRect(0, 0, 128, 128);
});
/** Soft shafts of light from the middle, for a sprite. */
export const rayTexture = (n = 40) => canvasTexture(1024, 1024, (g) => {
  g.translate(512, 512); g.globalCompositeOperation = "lighter";
  for (let i = 0; i < n; i++) {
    const a = (i / n) * TAU + (hash(i, 5) - 0.5) * 0.12, L = 500 * (0.5 + 0.5 * hash(i, 3)), w = 7 + 24 * hash(i, 7);
    g.save(); g.rotate(a);
    const gr = g.createLinearGradient(0, 0, L, 0); gr.addColorStop(0, "rgba(255,255,255,.34)"); gr.addColorStop(0.4, "rgba(255,255,255,.13)"); gr.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = gr; g.beginPath(); g.moveTo(0, -1); g.lineTo(L, -w); g.lineTo(L, w); g.lineTo(0, 1); g.fill(); g.restore();
  }
});

/** Points with their own attributes: [name, numbers, how many each]. */
export function points(scene, attrs, uniforms, vertexShader, fragmentShader, blending = THREE.AdditiveBlending) {
  const g = new THREE.BufferGeometry(); for (const [k, v, n] of attrs) g.setAttribute(k, new THREE.Float32BufferAttribute(v, n));
  const m = new THREE.Points(g, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending, uniforms, vertexShader, fragmentShader }));
  m.frustumCulled = false; scene.add(m); return m;
}
/** One small shape drawn many times by a shader: shape = triangles, per = [name, numbers, how many each]. */
export function swarm(scene, shape, count, per, uniforms, vertexShader, fragmentShader, more = {}) {
  const g = new THREE.InstancedBufferGeometry(); g.instanceCount = count;
  for (const [k, v, n] of shape) g.setAttribute(k, new THREE.Float32BufferAttribute(v, n));
  for (const [k, v, n] of per) g.setAttribute(k, new THREE.InstancedBufferAttribute(new Float32Array(v), n));
  const m = new THREE.Mesh(g, new THREE.ShaderMaterial({ side: THREE.DoubleSide, uniforms, vertexShader, fragmentShader, ...more }));
  m.frustumCulled = false; scene.add(m); return m;
}
// a bird: a body and two wings, each wing in two parts. x out along the wing, z along the body; b = how far out (for the beat)
export const BIRD = (() => {
  const p = [], tri = (...v) => p.push(...v.flat());
  tri([0, 0, -0.55], [0.09, 0, 0.1], [-0.09, 0, 0.1]); tri([0.09, 0, 0.1], [0, 0, 0.62], [-0.09, 0, 0.1]);
  for (const s of [1, -1]) { tri([0.05 * s, 0, -0.22], [0.62 * s, 0, -0.30], [0.05 * s, 0, 0.18]); tri([0.62 * s, 0, -0.30], [0.60 * s, 0, 0.05], [0.05 * s, 0, 0.18]); tri([0.62 * s, 0, -0.30], [1.35 * s, 0, 0.14], [0.60 * s, 0, 0.05]); }
  return [["position", p, 3]];
})();
/** GLSL: a wing's beat and the bird turned to where it flies. */
export const FLAP = `vec3 flap(vec3 p, float beat, float amt){ float o = abs(p.x); p.y += (sin(beat)*o*0.62 + sin(beat - 0.9)*max(o-0.6,0.0)*0.75)*amt; p.x *= 1.0 - 0.16*amt*abs(sin(beat)); return p; }
  vec3 turned(vec3 p, vec3 v){ vec3 f = normalize(v), r = normalize(cross(vec3(0.0,1.0,0.0), f)), u = cross(f, r); return r*p.x + u*p.y - f*p.z; }`;

/**
 * The camera. KEYS: [t, x, y, z, lookX, lookY, lookZ, how far the final framing has set in].
 * top and foot: the subject's highest and lowest points. aside: how far right it stands beside the wish.
 */
export function rig({ camera, frameAbove, KEYS, top, foot, fov = 35, aside = 0.2, highest = 0.12, tall = [0.02, 0.15], back = 1.35 }) {
  const TOP = new THREE.Vector3(...top), FOOT = new THREE.Vector3(...foot), look = new THREE.Vector3();
  const sample = (t) => { let i = 0; while (i < KEYS.length - 2 && t > KEYS[i + 1][0]) i++; const a = KEYS[i], b = KEYS[i + 1], p = KEYS[Math.max(0, i - 1)], n = KEYS[Math.min(KEYS.length - 1, i + 2)], h = b[0] - a[0], u = clamp((t - a[0]) / h), u2 = u * u, u3 = u2 * u; return a.map((_, j) => { if (j === 0) return t; const slope = (x, y, z) => { const l = (y[j] - x[j]) / (y[0] - x[0] || 1), r = (z[j] - y[j]) / (z[0] - y[0] || 1); return l * r <= 0 ? 0 : (2 * l * r) / (l + r); }; const m0 = i === 0 ? (b[j] - a[j]) / h : slope(p, a, b), m1 = slope(a, b, n); return (2 * u3 - 3 * u2 + 1) * a[j] + (u3 - 2 * u2 + u) * h * m0 + (-2 * u3 + 3 * u2) * b[j] + (u3 - u2) * h * m1; }); };
  const R = { W: 1, H: 1, px: 1, view: null, look };
  R.size = (w, h, pr) => { R.W = w; R.H = h; R.px = Math.max(1, h * pr) / (2 * Math.tan(THREE.MathUtils.degToRad(fov / 2))); };
  R.place = (t) => {
    const { W, H, view } = R, asp = W / H, portrait = asp < 0.95; let [, x, y, z, lx, ly, lz, fin] = sample(t); fin = clamp(fin);
    camera.aspect = asp; camera.fov = view?.fov || fov;
    if (view) {
      camera.position.set(...view.at); look.set(...view.to); camera.lookAt(look);
      if (view.sx || view.sy) camera.setViewOffset(W, H, (view.sx || 0) * W, (view.sy || 0) * H, W, H); else camera.clearViewOffset();
      camera.updateProjectionMatrix(); return;
    }
    // a tall screen is narrow: stand further back from what is looked at
    const k = portrait ? mix(1, back, clamp((0.9 - asp) / 0.4)) : 1;
    camera.position.set(lx + (x - lx) * k, y, lz + (z - lz) * k); look.set(lx, ly, lz); camera.lookAt(look);
    const sx = portrait ? 0 : -aside * fin * clamp((asp - 0.95) / 0.5), sy = portrait ? mix(tall[0], tall[1], fin) : 0;
    if (portrait) { frameAbove(camera, W, H, sy, fin, TOP, FOOT, highest); return; }
    if (sx) camera.setViewOffset(W, H, sx * W, 0, W, H); else camera.clearViewOffset();
    camera.updateProjectionMatrix();
  };
  /** Where points of the world are on the picture now, 0 to 1 (tools: the sign-in page's own lights). */
  R.project = (list) => { const c = new THREE.Vector3(), out = []; camera.updateMatrixWorld(); for (const p of list) { c.set(...p).project(camera); if (Math.abs(c.x) < 1 && Math.abs(c.y) < 1 && c.z < 1) out.push([+((c.x + 1) / 2).toFixed(4), +((1 - c.y) / 2).toFixed(4)]); } return out; };
  return R;
}

/**
 * Water that mirrors the world above it: the scene drawn once more from below, small.
 * water: the surface (its material reads uniform sampler2D map with uv = vec2(1.0 - s.x, s.y), s being the place on the screen).
 * Returns { size, draw }: draw it after the camera has been placed.
 */
export function mirrorOf({ renderer, scene, camera, water, look, light, uPx, sharp = 0, clip = false, hide = [] }) {
  const target = new THREE.WebGLRenderTarget(8, 8, { type: THREE.HalfFloatType }), below = new THREE.PerspectiveCamera(), share = sharp || (light ? 0.35 : 0.5), plane = new THREE.Plane(), up = new THREE.Vector3(0, 1, 0), zero = new THREE.Vector3(), cut = new THREE.Vector4(), q = new THREE.Vector4(); let PXH = 1;
  water.material.uniforms.map.value = target.texture;
  return {
    size(w, h, pr) { PXH = Math.max(1, h * pr); const rh = Math.max(2, Math.round(Math.min(PXH, 1100) * share)); target.setSize(Math.max(2, Math.round(rh * w / h)), rh); },
    draw() {
      camera.updateMatrixWorld(); below.position.copy(camera.position); below.position.y *= -1; below.up.set(0, -1, 0); below.lookAt(look.x, -look.y, look.z);
      below.projectionMatrix.copy(camera.projectionMatrix); below.projectionMatrix.elements[8] *= -1; below.projectionMatrixInverse.copy(below.projectionMatrix).invert();
      // only what stands above the water: the near plane is laid along the surface
      if (clip) { below.updateMatrixWorld(); plane.setFromNormalAndCoplanarPoint(up, zero).applyMatrix4(below.matrixWorldInverse); const e = below.projectionMatrix.elements; cut.set(plane.normal.x, plane.normal.y, plane.normal.z, plane.constant); q.set((Math.sign(cut.x) + e[8]) / e[0], (Math.sign(cut.y) + e[9]) / e[5], -1, (1 + e[10]) / e[14]); cut.multiplyScalar(2 / cut.dot(q)); e[2] = cut.x; e[6] = cut.y; e[10] = cut.z + 1; e[14] = cut.w; }
      const px = uPx.value, was = renderer.getRenderTarget(); water.visible = false; uPx.value = px * (target.height / PXH);
      const a0 = renderer.getClearAlpha(); if (hide.length) renderer.setClearAlpha(0); for (const o of hide) o.visible = false; renderer.setRenderTarget(target); renderer.clear(); renderer.render(scene, below); for (const o of hide) o.visible = true; renderer.setClearAlpha(a0); renderer.setRenderTarget(was); water.visible = true; uPx.value = px;
    },
  };
}
