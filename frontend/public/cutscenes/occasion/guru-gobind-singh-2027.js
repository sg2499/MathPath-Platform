// Guru Gobind Singh Jayanti 2027 (15 January): a calm golden morning. A white
// marble arcade stands by still water; oil lamps along its steps are lit one
// after another, small lamps float out on the pool, and the light grows until
// the marble and the water are gold. No figure, and nothing sudden.
//
// All drawn in code; the scene is a function of the time t.
import * as THREE from "three";
const { TAU, clamp, mix, smooth, hash, GLSL, canvasTexture, softDot, rayTexture, points, swarm, rig, mirrorOf } = await import(new URL(`./kit.js${new URL(import.meta.url).search}`, import.meta.url).href);

export const T = { first: 0.7, title: 4.6, line: 5.3, actions: 6.2 };
export const LOOK = { a: "#fffbea", b: "#ffd97a", c: "#f0a23c", glow: "#ffc864", veil: "46, 18, 22", veil2: "38, 15, 20", shade: "40%" };

const GOLD = 0.78; // as far as the morning goes: beyond this the marble turns pale
export function build({ renderer, light, frameAbove }) {
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(35, 1, 0.1, 1600);
  const U = { uT: { value: 0 }, uGold: { value: 0 }, uLit: { value: 0 }, uPx: { value: 1 } };
  // lit(x): the lamps are lit from the middle outwards
  const DECL = `uniform float uT, uGold, uLit; ${GLSL} float lit(float x){ return smoothstep(0.0, 6.0, uLit - abs(x)); }
    vec3 dawn(vec3 d){ float y = max(d.y,0.0), a = length(vec2(atan(d.x,-d.z)*0.75, y - 0.10));
      vec3 lo = mix(vec3(0.42,0.205,0.120), vec3(1.20,0.50,0.095), uGold), hi = mix(vec3(0.105,0.080,0.150), vec3(0.46,0.185,0.125), uGold), top = mix(vec3(0.028,0.034,0.095), vec3(0.070,0.070,0.190), uGold);
      vec3 c = mix(lo, hi, smoothstep(0.0,0.30,y)); c = mix(c, top, smoothstep(0.16,0.62,y)); return c + vec3(1.0,0.50,0.12)*exp(-a*4.4)*(0.20 + 0.70*uGold); }`;

  // ---------- the sky ----------
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(900, 48, 32), new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, uniforms: U,
    vertexShader: "varying vec3 vD; void main(){ vD = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
    fragmentShader: `varying vec3 vD; ${DECL} void main(){ vec3 d = normalize(vD); vec3 c = dawn(d); vec2 p = d.xz/(max(d.y,0.0)+0.10)*vec2(0.30,1.0) + vec2(uT*0.006,0.0); float k = smoothstep(0.46,0.82,fbm(p + 0.4*fbm(p*1.2+2.0))); c = mix(c, c*0.62 + mix(vec3(0.16,0.07,0.05), vec3(0.90,0.36,0.12), uGold), k*0.70*smoothstep(0.02,0.12,d.y)*smoothstep(0.75,0.3,d.y)); gl_FragColor = vec4(c,1.0); }` })));
  const rays = new THREE.Sprite(new THREE.SpriteMaterial({ map: rayTexture(30), color: "#ffc874", blending: THREE.AdditiveBlending, transparent: true, depthWrite: false, opacity: 0 })); rays.position.set(0, 11, -60); scene.add(rays);
  // trees behind, soft in the haze
  for (const [z, h, seed, k] of [[-90, 17, 2.1, 0.72], [-52, 11, 5.3, 0.48]]) { const s = new THREE.Shape(), W = 240; s.moveTo(-W, -1); for (let x = -W; x <= W; x += 1.1) s.lineTo(x, h * (0.42 + 0.34 * Math.sin(x * 0.05 + seed) * Math.sin(x * 0.021 + seed)) + 2.4 * Math.pow(Math.abs(Math.sin(x * 0.21 + seed) * Math.sin(x * 0.33)), 0.4)); s.lineTo(W, -1);
    const m = new THREE.Mesh(new THREE.ShapeGeometry(s), new THREE.ShaderMaterial({ uniforms: { ...U, k: { value: k } }, vertexShader: "varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }", fragmentShader: `varying vec3 vP; uniform float k; ${DECL} void main(){ gl_FragColor = vec4(mix(mix(vec3(0.030,0.026,0.034), vec3(0.13,0.060,0.045), uGold), dawn(normalize(vec3(vP.x,2.0,-140.0))), k),1.0); }` })); m.position.z = z; scene.add(m); }

  // ---------- the marble ----------
  const marble = (tint, more = "") => new THREE.ShaderMaterial({ uniforms: { ...U, tint: { value: new THREE.Color(tint) } }, side: THREE.DoubleSide,
    vertexShader: "varying vec3 vP, vN; void main(){ vec4 w = modelMatrix*vec4(position,1.0); vP = w.xyz; vN = normalize(mat3(modelMatrix)*normal); gl_Position = projectionMatrix*viewMatrix*w; }",
    fragmentShader: `varying vec3 vP, vN; uniform vec3 tint; ${DECL} void main(){ vec3 n = normalize(vN); vec3 v = normalize(cameraPosition - vP); if(dot(n,v) < 0.0) n = -n; float g = 0.93 + 0.10*fbm(vP.xy*vec2(0.7,1.1) + vP.z);
      vec3 air = mix(mix(vec3(0.080,0.075,0.150), vec3(0.150,0.105,0.140), 0.5+0.5*n.y), mix(vec3(0.27,0.125,0.095), vec3(0.62,0.37,0.23), 0.5+0.5*n.y), uGold)*(0.72 + 0.28*max(0.0,dot(n,normalize(vec3(-0.5,0.4,0.8)))));
      float up = lit(vP.x)*(0.16 + 1.05*exp(-max(vP.y-0.9,0.0)*0.34))*(0.55 + 0.45*max(0.0,n.z) - 0.25*max(0.0,n.y)); vec3 c = tint*g*(air + vec3(1.20,0.50,0.12)*up*0.78*(0.95+0.05*sin(uT*3.0+vP.x)));
      vec3 h = normalize(vec3(0.0,0.5,-1.0)); c += tint*vec3(1.0,0.62,0.25)*pow(1.0-abs(dot(n,v)),3.0)*(0.10+0.30*uGold); ${more} gl_FragColor = vec4(c,1.0); }` });
  const white = marble("#fff4e6"), cream = marble("#f0d8b8"), gilt = marble("#ffbe46", "c = c*vec3(1.05,0.92,0.62) + vec3(1.6,0.95,0.32)*pow(max(0.0,dot(reflect(-v,n),normalize(vec3(-0.35,0.75,0.55)))),14.0)*(0.25+0.85*uGold);");
  const arcade = new THREE.Group(); scene.add(arcade);
  const add = (geo, mat, x, y, z) => { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); arcade.add(m); return m; };
  const FLOOR = 1.35, BAY = 5.2, SIDE = 16, H0 = 7.4;
  // a cusped arch: small round leaves along a pointed curve
  const arch = (path, cx, half, y0, spring, rise, lobes) => { path.moveTo(cx - half, y0); path.lineTo(cx - half, spring); const N = lobes * 10; for (let i = 0; i <= N; i++) { const u = i / N, a = Math.PI * (1 - u), px = Math.cos(a) * half, py = Math.pow(Math.sin(a), 0.86) * rise * (1 + 0.16 * Math.exp(-Math.pow((u - 0.5) * 9, 2))), k = 1 - 0.115 * (1 - Math.pow(Math.abs(Math.sin(u * lobes * Math.PI)), 0.55)); path.lineTo(cx + px * k, spring + py * k); } path.lineTo(cx + half, spring); path.lineTo(cx + half, y0); path.lineTo(cx - half, y0); };
  const wall = (x0, x1, top, holes, depth, z) => { const s = new THREE.Shape(); s.moveTo(x0, FLOOR); s.lineTo(x1, FLOOR); s.lineTo(x1, top); s.lineTo(x0, top); s.lineTo(x0, FLOOR); for (const h of holes) { const p = new THREE.Path(); arch(p, ...h); s.holes.push(p); } return add(new THREE.ExtrudeGeometry(s, { depth, bevelEnabled: false }), white, 0, 0, z); };
  const GATE = 4.6, bays = []; for (let i = 0; i < SIDE; i++) bays.push(GATE + BAY * (i + 0.5));
  for (const s of [-1, 1]) { const a = GATE, b = GATE + BAY * SIDE; wall(s < 0 ? -b : a, s < 0 ? -a : b, FLOOR + H0, bays.map((x) => [s * x, 1.92, FLOOR, FLOOR + 3.3, 2.35, 9]), 1.3, -0.65); }
  wall(-GATE, GATE, FLOOR + H0 + 3.0, [[0, 2.95, FLOOR, FLOOR + 5.0, 3.5, 11]], 2.4, -1.2);
  // the gallery behind, lit warm, and its far wall
  const glowWall = new THREE.Mesh(new THREE.PlaneGeometry(2 * (GATE + BAY * SIDE), H0), new THREE.ShaderMaterial({ uniforms: U, vertexShader: "varying vec3 vP; void main(){ vP = (modelMatrix*vec4(position,1.0)).xyz; gl_Position = projectionMatrix*viewMatrix*vec4(vP,1.0); }", fragmentShader: `varying vec3 vP; ${DECL} void main(){ float b = abs(fract((abs(vP.x)-${GATE.toFixed(1)})/${BAY.toFixed(1)})-0.5); float l = lit(vP.x)*exp(-sq((vP.y-4.6)/2.7))*(0.50+0.75*exp(-b*b*20.0)); if(abs(vP.x) < 5.1) discard; gl_FragColor = vec4(mix(vec3(0.050,0.036,0.060), vec3(0.20,0.085,0.050), uGold) + vec3(1.35,0.52,0.10)*l*0.66, 1.0); }` })); glowWall.position.set(0, FLOOR + H0 / 2, -4.6); arcade.add(glowWall);
  const L = 2 * (GATE + BAY * SIDE) + 3, box = (w, h, d, x, y, z, m = white) => add(new THREE.BoxGeometry(w, h, d), m, x, y + h / 2, z);
  for (const s of [-1, 1]) { const w = BAY * SIDE, x = s * (GATE + w / 2); box(w, 0.34, 1.9, x, FLOOR + H0 - 0.1, 0, cream); box(w, 0.2, 2.5, x, FLOOR + H0 + 0.24, 0); box(w, 0.75, 1.2, x, FLOOR + H0 + 0.44, 0); }
  box(GATE * 2 + 0.5, 0.36, 3.0, 0, FLOOR + H0 + 2.9, 0, cream); box(GATE * 2 + 1.1, 0.22, 3.6, 0, FLOOR + H0 + 3.26, 0); box(GATE * 2 - 0.4, 0.8, 2.4, 0, FLOOR + H0 + 3.48, 0);
  // pillars between the arches
  const shaft = new THREE.CylinderGeometry(0.25, 0.30, 3.0, 16), foot = new THREE.CylinderGeometry(0.42, 0.46, 0.4, 16), cap = new THREE.CylinderGeometry(0.50, 0.27, 0.46, 16);
  const pillar = (x, z, k = 1) => { for (const [g, y] of [[shaft, 1.75], [foot, 0.2], [cap, 3.4]]) { const m = add(g, g === shaft ? white : cream, x, FLOOR + y * k, z); m.scale.y = k; } };
  for (const s of [-1, 1]) for (let i = 0; i <= SIDE; i++) pillar(s * (GATE + BAY * i + (i ? 0 : 0.5)), 1.05); for (const s of [-1, 1]) pillar(s * 3.75, 1.65, 1.42);
  // gilded ribbed domes
  const RIB = 20, domeG = (() => { const PR = [[0.86, 0], [0.99, 0.10], [1.05, 0.28], [1.02, 0.50], [0.89, 0.74], [0.68, 0.94], [0.43, 1.09], [0.20, 1.20], [0.09, 1.30], [0.05, 1.42]], seg = RIB * 6, pos = [], idx = []; PR.forEach(([a, b], k) => { for (let i = 0; i <= seg; i++) { const g = (i / seg) * TAU, w = a * (1 - 0.055 * Math.pow(Math.abs(Math.sin(g * RIB / 2)), 0.6)); pos.push(Math.cos(g) * w, b, Math.sin(g) * w); if (k && i < seg) { const n = seg + 1, q = (k - 1) * n + i; idx.push(q, q + n, q + 1, q + 1, q + n, q + n + 1); } } }); const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals(); return g; })();
  const dome = (r, x, y, z) => { add(domeG, gilt, x, y, z).scale.setScalar(r); add(new THREE.CylinderGeometry(r * 1.02, r * 1.10, r * 0.24, 28), cream, x, y - r * 0.10, z); add(new THREE.SphereGeometry(r * 0.12, 14, 10), gilt, x, y + r * 1.46, z); add(new THREE.ConeGeometry(r * 0.05, r * 0.5, 10), gilt, x, y + r * 1.78, z); };
  const kiosk = (r, x, y, z) => { for (let i = 0; i < 6; i++) { const a = (i / 6) * TAU; add(new THREE.CylinderGeometry(r * 0.09, r * 0.10, r * 1.5, 8), white, x + Math.cos(a) * r * 0.86, y + r * 0.75, z + Math.sin(a) * r * 0.86); } add(new THREE.CylinderGeometry(r * 1.18, r * 1.24, r * 0.16, 24), white, x, y + r * 1.56, z); dome(r * 0.92, x, y + r * 1.82, z); };
  const ROOF = FLOOR + H0 + 1.19, GTOP = FLOOR + H0 + 4.28; dome(2.7, 0, GTOP + 0.5, 0); kiosk(0.78, -3.7, GTOP, 0); kiosk(0.78, 3.7, GTOP, 0); for (const s of [-1, 1]) for (const i of [2, 5, 8, 11, 14]) kiosk(0.92, s * (GATE + BAY * (i + 0)), ROOF, 0);
  const TOPY = GTOP + 0.5 + 2.7 * 2.05;
  // steps down to the water
  for (let i = 0; i < 4; i++) box(L, 0.36, 1.25, 0, FLOOR - 0.36 * (i + 1), 2.6 + i * 1.25, i % 2 ? cream : white); box(L, FLOOR, 8, 0, 0, -2, cream);

  // ---------- marigolds across each arch ----------
  { const p = [], c = []; const swag = (x0, x1, y, drop, z) => { const n = Math.round((x1 - x0) * 5.2); for (let i = 0; i <= n; i++) { const u = i / n; p.push(mix(x0, x1, u), y - drop * 4 * u * (1 - u), z); c.push(i % 7 === 3 ? 1 : 0); } };
    for (const s of [-1, 1]) for (const x of bays) swag(s * x - BAY / 2 + 0.2, s * x + BAY / 2 - 0.2, FLOOR + H0 - 0.05, 0.75, 1.0); swag(-GATE + 0.4, GATE - 0.4, FLOOR + H0 + 2.85, 1.0, 1.6);
    points(scene, [["position", p, 3], ["k", c, 1]], U, `attribute float k; uniform float uPx; varying float vK, vL; ${DECL} void main(){ vK = k; vL = lit(position.x); vec4 mv = modelViewMatrix*vec4(position,1.0); gl_PointSize = 0.40*uPx/-mv.z; gl_Position = projectionMatrix*mv; }`,
      `varying float vK, vL; ${DECL} void main(){ vec2 q = gl_PointCoord-0.5; float r = length(q)*2.0; if(r > 0.96) discard; float a = atan(q.y,q.x), pet = 0.72 + 0.28*sin(a*9.0 + r*14.0); vec3 c = mix(vec3(1.0,0.33,0.02), vec3(1.0,0.66,0.05), vK)*pet*(1.1-0.5*r)*(0.75 - q.y*0.7); gl_FragColor = vec4(c*(mix(0.13,0.72,uGold) + 0.26*vL),1.0); }`, THREE.NoBlending).material.depthWrite = true; }

  // ---------- the lamps ----------
  const flameMap = canvasTexture(64, 96, (g) => { const halo = g.createRadialGradient(32, 58, 1, 32, 58, 32); halo.addColorStop(0, "rgba(255,180,80,.62)"); halo.addColorStop(0.4, "rgba(255,140,50,.20)"); halo.addColorStop(1, "rgba(255,120,30,0)"); g.fillStyle = halo; g.fillRect(0, 0, 64, 96); const f = g.createLinearGradient(0, 32, 0, 76); f.addColorStop(0, "rgba(255,150,40,.85)"); f.addColorStop(0.55, "#ffe08a"); f.addColorStop(1, "#fff8dc"); g.fillStyle = f; g.beginPath(); g.moveTo(32, 26); g.bezierCurveTo(40, 46, 44, 58, 32, 74); g.bezierCurveTo(20, 58, 24, 46, 32, 26); g.fill(); });
  const LAMPS = [], cups = []; for (let i = -72; i <= 72; i++) { const x = i * 1.22; LAMPS.push([x, FLOOR + 0.12, 3.05, 1]); if (i % 2) LAMPS.push([x, FLOOR - 0.60, 5.55, 1]); }
  for (let i = 0; i < 46; i++) { const u = hash(i, 71), z = 10.5 + 25 * Math.pow(hash(i, 72), 1.2), x = (u - 0.5) * (30 + z * 1.4); LAMPS.push([x, 0.14, z, 2]); }
  const drift = (m) => (m === 2 ? "p.x += 0.35*sin(uT*0.16 + p.z*1.7); p.z += 0.25*cos(uT*0.13 + p.x); p.y += 0.02*sin(uT*1.1 + p.x*3.0);" : "");
  const inst = LAMPS.flat(), CUP = (() => { const p = [], n = 12, ring = (r0, y0, r1, y1) => { for (let i = 0; i < n; i++) { const a = (i / n) * TAU, b = ((i + 1) / n) * TAU, q = (r, y, t) => [Math.cos(t) * r, y, Math.sin(t) * r]; p.push(...q(r0, y0, a), ...q(r0, y0, b), ...q(r1, y1, b), ...q(r0, y0, a), ...q(r1, y1, b), ...q(r1, y1, a)); } }; ring(0.10, -0.10, 0.25, 0.05); ring(0.25, 0.05, 0.20, 0.03); ring(0.20, 0.03, 0.0, 0.0); return p; })();
  swarm(scene, [["position", CUP, 3]], LAMPS.length, [["at", inst, 4]], U, `attribute vec4 at; varying vec3 vP; varying float vX; ${DECL} void main(){ vec3 p = at.xyz; if(at.w > 1.5){ ${drift(2)} } vP = position; vX = p.x; gl_Position = projectionMatrix*modelViewMatrix*vec4(p + position*(at.w > 1.5 ? 1.35 : 1.0),1.0); }`, `varying vec3 vP; varying float vX; ${DECL} void main(){ vec3 c = vec3(0.62,0.27,0.12)*(mix(0.16,0.85,uGold)*(0.7+vP.y*2.0)) + vec3(1.3,0.55,0.14)*lit(vX)*smoothstep(0.24,0.02,length(vP.xz))*step(0.0,vP.y); gl_FragColor = vec4(c,1.0); }`);
  points(scene, [["position", LAMPS.flatMap((l) => l.slice(0, 3)), 3], ["m", LAMPS.map((l) => l[3]), 1]], { ...U, map: { value: flameMap } },
    `attribute float m; uniform float uPx; varying float vA; ${DECL} void main(){ vec3 p = position; if(m > 1.5){ ${drift(2)} } vA = lit(m > 1.5 ? p.x*0.9 + 9.0*sign(p.x) : p.x)*(0.88 + 0.12*sin(uT*6.0*(0.8 + 0.4*h21(position.xz)) + position.x*9.0)); p.y += 0.30; vec4 mv = modelViewMatrix*vec4(p,1.0); gl_PointSize = max((m > 1.5 ? 1.75 : 1.35)*uPx/-mv.z, 2.5); gl_Position = projectionMatrix*mv; }`,
    "uniform sampler2D map; varying float vA; void main(){ vec4 c = texture2D(map, vec2(gl_PointCoord.x, 1.0-gl_PointCoord.y)); gl_FragColor = vec4(c.rgb*c.a*vA*1.35,1.0); }");
  // gold dust in the morning air
  const dot = softDot(), ND = light ? 60 : 120, dp = []; for (let i = 0; i < ND; i++) dp.push((hash(i, 81) - 0.5) * 60, hash(i, 82) * 17, -2 + hash(i, 83) * 34);
  points(scene, [["position", dp, 3]], { ...U, map: { value: dot } }, `uniform float uPx; varying float vA; ${DECL} void main(){ vec3 p = position; p.y = mod(p.y + uT*0.22, 17.0); p.x += sin(uT*0.3 + p.z)*0.8; vA = (0.35+0.65*sq(sin(uT*0.9 + position.x*3.0)))*(0.12+0.55*uGold)*smoothstep(0.0,2.0,p.y)*smoothstep(17.0,12.0,p.y); vec4 mv = modelViewMatrix*vec4(p,1.0); gl_PointSize = max(0.22*uPx/-mv.z,1.4); gl_Position = projectionMatrix*mv; }`, "uniform sampler2D map; varying float vA; void main(){ gl_FragColor = vec4(vec3(1.0,0.72,0.32)*texture2D(map,gl_PointCoord).a*vA,1.0); }");

  // ---------- the pool ----------
  const water = new THREE.Mesh(new THREE.PlaneGeometry(700, 420).rotateX(-Math.PI / 2).translate(0, 0, -30), new THREE.ShaderMaterial({ uniforms: { ...U, map: { value: null } },
    vertexShader: "varying vec3 vP; varying vec4 vS; void main(){ vP = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); vS = gl_Position; }",
    fragmentShader: `varying vec3 vP; varying vec4 vS; uniform sampler2D map; ${DECL} float wave(vec2 p){ return vn(p*vec2(0.5,1.1) + vec2(uT*0.06,uT*0.20)) + 0.5*vn(p*vec2(1.2,2.7) - vec2(uT*0.10,uT*0.28)); }
      void main(){ vec3 v = cameraPosition - vP; float d = length(v); v /= d; vec2 p = vP.xz; float e = 0.06+d*0.004, h = wave(p); vec2 n = vec2(wave(p+vec2(e,0.0))-h, wave(p+vec2(0.0,e))-h)/e; n *= 0.10 + 0.22/(1.0+d*0.055);
        vec2 s = vS.xy/vS.w*0.5+0.5, uv = vec2(1.0-s.x, s.y) + vec2(-n.x*0.022, n.y*0.060); vec3 r = vec3(0.0); float w = 0.0; for(int i=0;i<5;i++){ float k = (float(i)-2.0)/2.0, g = exp(-k*k*1.4); vec2 q = abs(uv + vec2(0.0,k*0.012)); q = 1.0-abs(1.0-q); r += texture2D(map,q).rgb*g; w += g; } r /= w;
        float f = 0.40 + 0.60*pow(1.0-clamp(v.y+n.y*0.2,0.0,1.0),3.0); vec3 c = mix(mix(vec3(0.010,0.012,0.030), vec3(0.060,0.034,0.040), uGold), min(r,vec3(3.0)), f*0.90); gl_FragColor = vec4(c,1.0); }` }));
  scene.add(water);

  // ---------- the camera ----------
  const R = rig({ camera, frameAbove, top: [0, TOPY + 0.2, 0], foot: [0, 0.2, 7], aside: 0.2, highest: 0.15, tall: [0.0, 0.14], back: 1.15,
    KEYS: [[0, -9, 1.5, 24, -1.5, 3.6, 0, 0], [2.0, -5, 1.9, 26, -0.6, 5.0, 0, 0], [3.6, -2.0, 2.8, 36, -0.1, 7.2, 0, 0.35], [5.4, 0, 3.8, 48, 0, 8.4, 0, 1], [16, 0.5, 4.0, 50, 0, 8.4, 0, 1], [60, 1.0, 4.1, 51, 0, 8.4, 0, 1]] });
  const pool = mirrorOf({ renderer, scene, camera, water, look: R.look, light, uPx: U.uPx }); let stage = null;
  function update(t) {
    const s = stage ? 40 : t; U.uT.value = t; U.uGold.value = GOLD * (stage ? 1 : smooth(1.2, 5.6, s)); U.uLit.value = stage ? 90 : s < T.first ? 0 : (s - T.first) * 8 + Math.pow(Math.max(0, s - T.first), 2) * 2.2; U.uPx.value = R.px;
    R.place(t); rays.material.opacity = U.uGold.value * (0.24 + 0.03 * Math.sin(t * 0.7)); const z = mix(70, 120, U.uGold.value); rays.scale.set(z, z, 1); rays.material.rotation = t * 0.012; pool.draw();
  }
  return { scene, camera, update, resize: (w, h, pr) => { R.size(w, h, pr); pool.size(w, h, pr); }, busy: 4, bloom: { strength: 0.26, radius: 0.62, threshold: 1.0 }, exposure: 1.0, setView: (v) => { R.view = v?.at ? v : null; stage = v?.stage ?? null; }, project: () => R.project(LAMPS.filter((l) => l[3] === 1).map((l) => [l[0], l[1] + 0.3, l[2]])) };
}
