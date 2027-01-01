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
export function rig({ camera, frameAbove, KEYS, top, foot, fov = 35, aside = 0.2, highest = 0.12, tall = [0.02, 0.15], back = 1.35, backAside = back }) {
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
    const far = clamp((0.9 - asp) / 0.4), k = portrait ? mix(1, back, far) : 1, kx = portrait ? mix(1, backAside, far) : 1;
    camera.position.set(lx + (x - lx) * kx, y, lz + (z - lz) * k); look.set(lx, ly, lz); camera.lookAt(look);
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

/** A ribbon that follows something that flies: SEG pieces from its front (u = 0) to its tail (u = 1); position = (side, u, 0). */
export const ribbonShape = (seg) => { const p = []; for (let i = 0; i < seg; i++) { const a = i / seg, b = (i + 1) / seg; p.push(-1, a, 0, 1, a, 0, 1, b, 0, -1, a, 0, 1, b, 0, -1, b, 0); } return [["position", p, 3]]; };
/** GLSL: a point of that ribbon, where a is on the path and b a little behind it; wide in the world's measure, never thinner than least of the screen. */
export const RIBBON = `vec4 ribbon(vec3 a, vec3 b, float side, float wide, float least){ vec4 p = projectionMatrix*modelViewMatrix*vec4(a,1.0), q = projectionMatrix*modelViewMatrix*vec4(b,1.0); vec2 asp = vec2(projectionMatrix[1][1]/projectionMatrix[0][0], 1.0); vec2 d = (q.xy/q.w - p.xy/p.w)*asp; float l = length(d); d = l > 1e-5 ? d/l : vec2(0.0,1.0); float hw = max(wide*projectionMatrix[1][1]/p.w, least); p.xy += vec2(-d.y, d.x)/asp*side*hw*p.w; return p; }`;
/** Clouds painted once, thick and thin (r, g of the first) and the shade each lies in (the second): textures for a sky that looks up at them. */
export function cloudsOf({ renderer, light, toward = [0.108, 1.0], cover = 0.44 }) {
  const W = Math.min(renderer.capabilities.maxTextureSize, light ? 3072 : 8192), H = light ? 512 : 1280, w = light ? 1024 : 2048, o = { wrapS: THREE.MirroredRepeatWrapping, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false };
  const dense = new THREE.WebGLRenderTarget(W, H, o), shade = new THREE.WebGLRenderTarget(w, w / 4, { ...o, type: THREE.HalfFloatType }), s = new THREE.Scene(), cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1), uFine = { value: 0 }, L = Math.hypot(...toward);
  s.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ depthTest: false, depthWrite: false, uniforms: { uFine }, vertexShader: "varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }",
    fragmentShader: `varying vec2 vUv; ${GLSL}
      float fb(vec2 p){ float a = 0.5, s = 0.0; for(int i = 0; i < 10; i++){ s += a*vn(p); p = mat2(1.6,1.2,-1.2,1.6)*p + 17.1; a *= 0.53; } return s; }
      vec2 plane(vec2 uv){ float az = (uv.x - 0.5)*3.6, y = uv.y*0.82, c = sqrt(max(1.0 - y*y, 0.0)); return vec2(sin(az), cos(az))*c/(y + 0.085); }
      float puff(vec2 p){ vec2 q = p*vec2(0.62, 0.92); vec2 w = vec2(fb(q*0.9 + 3.1), fb(q*0.9 + 9.4)); float n = fb(q*1.15 + 1.35*w); float cover = ${cover.toFixed(3)} + 0.10*sin(p.y*0.55 + 0.6) - 0.05*sin(p.x*0.8 + 1.0); return smoothstep(cover, cover + 0.23, n); }
      float veil(vec2 p){ vec2 w = vec2(fb(p*0.7 + 2.0), fb(p*0.7 + 8.0)); float mask = smoothstep(0.42, 0.66, fb(p*0.42 + 1.2*w)); float n = fb(p*vec2(2.6,3.4) + 1.6*w); return mask*smoothstep(0.44, 0.66, n)*0.80; }
      uniform float uFine; void main(){ vec2 p = plane(vUv); float d = puff(p); if(uFine > 0.5){ gl_FragColor = vec4(d, veil(p + 30.0), 0.0, 1.0); return; } vec2 L = vec2(${(toward[0] / L).toFixed(4)}, ${(toward[1] / L).toFixed(4)}); float o = 0.0; for(int i = 1; i < 11; i++) o += puff(p + L*float(i)*0.075*(0.6 + 0.08*float(i))); gl_FragColor = vec4(exp(-o*0.42)); }` })));
  const was = renderer.getRenderTarget(), auto = renderer.autoClear; renderer.setRenderTarget(shade); renderer.render(s, cam); uFine.value = 1; renderer.autoClear = false; dense.scissorTest = true;
  // in strips, so that no single draw keeps a slow graphics chip busy for long
  for (let i = 0, n = 8; i < n; i++) { dense.scissor.set(0, Math.floor(H * i / n), W, Math.ceil(H / n)); renderer.setRenderTarget(dense); renderer.render(s, cam); renderer.getContext().flush(); }
  renderer.autoClear = auto; renderer.setRenderTarget(was);
  return { dense: dense.texture, shade: shade.texture };
}
export const CLOUD_UV = "vec2 cloudUv(vec3 d){ return vec2(atan(d.x, -d.z)/3.6 + 0.5, clamp(d.y, 0.0, 0.82)/0.82); }";

/** Normals that join only across gentle angles, so that a moulding keeps its edge. */
export function crease(g0, deg = 38) {
  const g = g0.index ? g0.toNonIndexed() : g0, p = g.attributes.position, n = p.count, key = new Map(), N = new Float32Array(n * 3), A = new THREE.Vector3(), Q = new THREE.Vector3(), C = new THREE.Vector3(), lim = Math.cos(deg * Math.PI / 180), F = [];
  for (let i = 0; i < n; i += 3) { A.fromBufferAttribute(p, i); Q.fromBufferAttribute(p, i + 1).sub(A); C.fromBufferAttribute(p, i + 2).sub(A); const f = Q.clone().cross(C), a = f.length(); f.divideScalar(a || 1); F.push([f.x, f.y, f.z, a]); for (let j = 0; j < 3; j++) { const k = `${Math.round(p.getX(i + j) * 2e4)},${Math.round(p.getY(i + j) * 2e4)},${Math.round(p.getZ(i + j) * 2e4)}`; if (!key.has(k)) key.set(k, []); key.get(k).push(i + j); } }
  for (const at of key.values()) for (const v of at) { const f = F[(v / 3) | 0]; let x = 0, y = 0, z = 0; for (const w of at) { const o = F[(w / 3) | 0]; if (o[0] * f[0] + o[1] * f[1] + o[2] * f[2] >= lim) { x += o[0] * o[3]; y += o[1] * o[3]; z += o[2] * o[3]; } } const l = Math.hypot(x, y, z) || 1; N[v * 3] = x / l; N[v * 3 + 1] = y / l; N[v * 3 + 2] = z / l; }
  g.setAttribute("normal", new THREE.BufferAttribute(N, 3)); return g;
}
/** Something turned on a lathe. P: [radius, height, out by so much on the way here]; flute(angle, height) shapes it round. */
export function turned(P, seg, flute, deg = 34, steps = 9) {
  const pts = P.flatMap(([r, y, b], i) => { if (!b || !i) return [[r, y]]; const [r0, y0] = P[i - 1]; return Array.from({ length: steps }, (_, j) => { const k = (j + 1) / steps, h = 4 * k * (1 - k) * b, dr = r - r0, dy = y - y0, l = Math.hypot(dr, dy) || 1; return [mix(r0, r, k) + (dy / l) * h, mix(y0, y, k) - (dr / l) * h]; }); });
  const g = new THREE.LatheGeometry(pts.map(([r, y]) => new THREE.Vector2(Math.max(r, 0), y)), seg);
  if (flute) { const p = g.attributes.position; for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), k = flute(Math.atan2(z, x), y); p.setX(i, x * k); p.setZ(i, z * k); } }
  return crease(g, deg);
}
/** Oil flames: at = [x, y, z, size] each; the uniforms need uT; on = GLSL for how far each is lit (0..1), from its place `at` and the seed s. */
export function flames(scene, at, uniforms, on = "1.0", decl = "") {
  return swarm(scene, [["position", [-0.5, 0, 0, 0.5, 0, 0, 0.5, 1, 0, -0.5, 0, 0, 0.5, 1, 0, -0.5, 1, 0], 3]], at.length, [["at", at.flat(), 4], ["s", at.map((_, i) => hash(i, 31)), 1]], uniforms,
    `attribute vec4 at; attribute float s; varying vec2 vP; varying float vS, vL; uniform float uT; ${GLSL} ${decl} void main(){ vP = position.xy; vS = s; vL = ${on}; vec3 c = (viewMatrix*vec4(FLOAT(at),1.0)).xyz; float up = sign(viewMatrix[1][1]); float h = at.w*(1.0 + 0.09*sin(uT*11.0 + s*40.0) + 0.06*sin(uT*17.3 + s*9.0))*mix(0.25,1.0,vL); c += vec3(position.x*at.w, up*(position.y*h*1.08 - h*0.07), 0.02); gl_Position = vL > 0.01 ? projectionMatrix*vec4(c,1.0) : vec4(2.0,2.0,2.0,1.0); }`.replace("FLOAT(at)", decl.includes("vec3 floating(") ? "floating(at)" : "at.xyz"),
    `varying vec2 vP; varying float vS, vL; uniform float uT; ${GLSL} void main(){ float lean = (vn(vec2(vP.y*2.2 - uT*2.6, vS*30.0 + uT*0.7)) - 0.5)*0.34*vP.y*vP.y; float x = (vP.x - lean)*2.0, y = clamp(vP.y, 0.0, 1.0); float w = 0.84*pow(y + 0.012, 0.62)*pow(max(1.0 - y, 0.0), 1.18); float d = abs(x)/max(w, 0.001), pxw = fwidth(x)/max(w, 0.02); float body = (1.0 - smoothstep(0.90 - pxw*1.5, 1.0, d))*smoothstep(0.0,0.03,y);
      float inner = 1.0 - smoothstep(0.10, 0.95, d*(0.72 + 0.55*y)), dark = exp(-sq((y - 0.10)/0.085))*(1.0 - smoothstep(0.0, 0.75, d)); vec3 c = mix(vec3(1.30,0.22,0.016), vec3(1.50,0.56,0.075), inner); c = mix(c, vec3(1.70,1.06,0.36), smoothstep(0.42, 1.0, inner)*smoothstep(0.90, 0.40, y)); c = mix(c, vec3(0.62,0.20,0.05), dark*0.72); c = mix(c, vec3(0.10,0.24,1.10), smoothstep(0.13, 0.02, y)*0.80); gl_FragColor = vec4(c*1.25, body*vL); }`, { transparent: true, depthWrite: false });
}

/** For the films: a shader that a graphics driver cannot build ends the scene, and the film plays; and a tablet gets the lighter build. */
export function careful(renderer, light) {
  renderer.debug.onShaderError = () => { throw new Error("shader"); };
  return light || (!/[?&]detail=/.test(location.search) && navigator.maxTouchPoints > 1 && !matchMedia("(any-pointer: fine)").matches);
}
