// Makar Sankranti 2027 (14 January; Lohri the night before): a winter field at
// night round a bonfire. Its sparks climb, and one after another they open
// into kites; the night turns over into a bright morning full of them, above
// mustard in flower.
//
// Stages: "eve" (13 January, Lohri, the bonfire) and "day" (the kites).
// All drawn in code; the scene is a function of the time t.
import * as THREE from "three";
const { TAU, clamp, mix, smooth, hash, GLSL, canvasTexture, softDot, points, swarm, rig } = await import(new URL(`./kit.js${new URL(import.meta.url).search}`, import.meta.url).href);

export const T = { turn: 2.5, title: 4.9, line: 5.6, actions: 6.5 };
export const LOOK = { a: "#c2185b", b: "#e4570c", c: "#8e1a7a", glow: "#ffffff", veil: "255, 240, 212", veil2: "255, 240, 208", ink: "#33164f", ink2: "#8a2f10", shade: "44%" };

export function build({ light, frameAbove }) {
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(35, 1, 0.1, 1600);
  const U = { uT: { value: 0 }, uDay: { value: 0 }, uFire: { value: 1 }, uGo: { value: -1 }, uPx: { value: 1 }, uAll: { value: 0 }, uLeft: { value: -9 } };
  const DECL = `uniform float uT, uDay, uFire, uGo; ${GLSL}
    float flick(){ return 0.86 + 0.10*sin(uT*11.0) + 0.07*sin(uT*17.3 + 1.0) + 0.05*sin(uT*29.0); }
    vec3 far(float az){ return mix(vec3(0.030,0.034,0.082), mix(vec3(0.60,0.44,0.33), vec3(0.95,0.60,0.28), exp(-sq((az-0.35)/0.5))), uDay); }
    vec3 fogged(vec3 c, float d, float az){ return mix(c, far(az), 1.0 - exp(-max(d-30.0,0.0)/mix(190.0,210.0,uDay))); }`;

  // ---------- the sky: a clear winter night, and the morning after it ----------
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(900, 48, 32), new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, uniforms: U,
    vertexShader: "varying vec3 vD; void main(){ vD = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
    fragmentShader: `varying vec3 vD; ${DECL} void main(){ vec3 d = normalize(vD); float y = max(d.y,0.0), az = atan(d.x,-d.z);
      vec3 n = mix(vec3(0.030,0.034,0.082), vec3(0.006,0.010,0.040), smoothstep(0.0,0.45,y)); n += vec3(0.20,0.075,0.02)*exp(-y*7.0)*exp(-sq(az/0.7))*uFire*0.32*flick();
      vec2 g = vec2(az*56.0, asin(clamp(d.y,-1.0,1.0))*56.0), id = floor(g); float r = h21(id); vec2 q = fract(g)-0.5-(vec2(h21(id+3.1),h21(id+7.7))-0.5)*0.6; n += vec3(0.88,0.93,1.0)*smoothstep(0.89,1.0,r)*exp(-dot(q,q)*150.0)*(0.55+0.45*sin(uT*(1.0+4.0*h21(id+1.7))+r*40.0))*smoothstep(0.03,0.2,y)*1.25*(1.0-smoothstep(0.0,0.35,uDay));
      float band = exp(-sq((y - 0.42 - 0.35*az)/0.16)); n += vec3(0.050,0.055,0.110)*band*fbm(vec2(az*4.0,y*9.0)+2.0);
      vec3 m = mix(far(az), vec3(0.34,0.50,0.62), smoothstep(0.02,0.19,y)); m = mix(m, vec3(0.085,0.29,0.60), smoothstep(0.12,0.42,y)); m = mix(m, vec3(0.020,0.13,0.42), smoothstep(0.34,0.85,y));
      m += vec3(0.62,0.30,0.08)*exp(-length(vec2((az-0.42)*0.8, y-0.07))*4.2);
      vec2 p = d.xz/(d.y+0.12)*vec2(0.55,1.1) + vec2(uT*0.010,0.0); float c = smoothstep(0.52,0.84,fbm(p + 0.4*fbm(p*1.3+3.0))); m = mix(m, mix(vec3(0.74,0.70,0.70), vec3(0.98,0.62,0.42), exp(-y*5.0)), c*0.70*smoothstep(0.03,0.12,y)*smoothstep(0.85,0.4,y));
      gl_FragColor = vec4(mix(n, m, smoothstep(0.0,1.0,clamp(uDay*1.25 - 0.25*y,0.0,1.0))),1.0); }` })));

  // ---------- the land ----------
  const rise = (x, z) => 0.55 * Math.sin(x * 0.045 + 1.0) * Math.cos(z * 0.05) + 0.25 * Math.sin(x * 0.11 + z * 0.07);
  const hill = (x, z) => rise(x, z) * smooth(7, 24, Math.hypot(x, z));
  const landG = new THREE.PlaneGeometry(520, 420, 130, 110).rotateX(-Math.PI / 2).translate(0, 0, -150); { const p = landG.attributes.position; for (let i = 0; i < p.count; i++) p.setY(i, hill(p.getX(i), p.getZ(i))); landG.computeVertexNormals(); }
  scene.add(new THREE.Mesh(landG, new THREE.ShaderMaterial({ uniforms: U, vertexShader: "varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
    fragmentShader: `varying vec3 vP; ${DECL} void main(){ float d = length(cameraPosition - vP), r = length(vP.xz), az = atan(vP.x-cameraPosition.x, cameraPosition.z-vP.z); float n = fbm(vP.xz*0.9), m = vn(vP.xz*4.0);
      float earth = smoothstep(9.5,6.0,r + 2.2*(n-0.5)); vec3 day = mix(mix(vec3(0.115,0.175,0.030), vec3(0.24,0.30,0.050), n), vec3(0.70,0.52,0.035), smoothstep(14.0,70.0,d)*(0.55+0.35*m)); day = mix(day, vec3(0.34,0.215,0.115)*(0.75+0.4*m), earth);
      vec3 base = mix(vec3(0.16,0.17,0.055)*(0.5+0.6*n), vec3(0.42,0.26,0.13)*(0.65+0.5*m), earth); vec3 night = base*vec3(0.030,0.038,0.090) + base*vec3(2.5,1.02,0.27)*uFire*flick()*(5.0/(8.0 + r*r*0.42))*(0.7+0.5*m);
      float ash = smoothstep(2.9,1.7,r); vec3 c = mix(night, day*vec3(1.05,0.96,0.82), uDay); c = mix(c, vec3(0.035,0.028,0.026) + vec3(1.0,0.22,0.03)*smoothstep(0.55,0.75,vn(vP.xz*5.0 + uT*0.1))*(1.0-0.75*uDay)*0.9, ash*0.9);
      gl_FragColor = vec4(fogged(c,d,az),1.0); }` })));
  // trees and a village far off, in three rows of mist
  const row = (z, h, seed, tone) => { const s = new THREE.Shape(), W = 260 - z * 0.4; s.moveTo(-W, -2); for (let x = -W; x <= W; x += 1.6) { const a = Math.max(0, Math.sin(x * 0.045 + seed) * 0.5 + Math.sin(x * 0.13 + seed * 2) * 0.25 + 0.45), crown = 0.55 + 0.45 * Math.pow(Math.abs(Math.sin(x * 0.17 + seed) * Math.sin(x * 0.29 + seed * 3)), 0.35) + 0.16 * hash(Math.round(x), seed); s.lineTo(x, h * a * crown + 0.4); } s.lineTo(W, -2);
    const m = new THREE.Mesh(new THREE.ShapeGeometry(s), new THREE.ShaderMaterial({ uniforms: { ...U, tone: { value: tone } }, vertexShader: "varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }", fragmentShader: `varying vec3 vP; uniform float tone; ${DECL} void main(){ float az = atan(vP.x, 200.0); vec3 c = mix(vec3(0.010,0.014,0.034), vec3(0.085,0.155,0.075)*(0.8+0.5*vn(vP.xy*0.8)), uDay); gl_FragColor = vec4(mix(c, far(az), tone*mix(0.35,1.0,uDay)),1.0); }` })); m.position.set(0, 0, z); scene.add(m); };
  row(-190, 15, 4.2, 0.78); row(-140, 10.5, 1.3, 0.58); row(-100, 7.5, 7.7, 0.34);
  const hut = new THREE.ShaderMaterial({ uniforms: U, side: THREE.DoubleSide, vertexShader: "attribute float part; varying float vK; varying vec3 vP; void main(){ vK = part; vP = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }", fragmentShader: `varying float vK; varying vec3 vP; ${DECL} void main(){ vec3 c = vK < 0.5 ? mix(vec3(0.018,0.014,0.026), vec3(0.62,0.40,0.25), uDay) : vK < 1.5 ? mix(vec3(0.014,0.012,0.022), vec3(0.42,0.28,0.12)*(0.8+0.4*vn(vP.xy*vec2(6.0,1.0))), uDay) : mix(vec3(1.5,0.72,0.22), vec3(0.16,0.09,0.06), uDay); gl_FragColor = vec4(mix(c, far(0.0), 0.20*uDay + 0.04), 1.0); }` });
  { const p = [], k = [], quad = (a, b, c, d, part) => { p.push(...a, ...b, ...c, ...a, ...c, ...d); for (let i = 0; i < 6; i++) k.push(part); };
    for (const [x, z, s] of [[-34, -74, 1.2], [-25, -80, 1.0], [27, -72, 1.25], [37, -82, 1.1], [16, -86, 0.9], [-52, -88, 1.2]]) { const w = 3.0 * s, h = 3.4 * s, r = 1.9 * s, o = 0.55 * s; quad([x - w, 0, z], [x + w, 0, z], [x + w, h, z], [x - w, h, z], 0); quad([x - w - o, h - 0.35 * s, z + 0.1], [x + w + o, h - 0.35 * s, z + 0.1], [x + w * 0.62, h + r, z + 0.1], [x - w * 0.62, h + r, z + 0.1], 1); quad([x - 0.55 * s, 0, z + 0.2], [x + 0.55 * s, 0, z + 0.2], [x + 0.55 * s, 1.75 * s, z + 0.2], [x - 0.55 * s, 1.75 * s, z + 0.2], 2); quad([x + 1.4 * s, 1.0 * s, z + 0.2], [x + 2.2 * s, 1.0 * s, z + 0.2], [x + 2.2 * s, 1.75 * s, z + 0.2], [x + 1.4 * s, 1.75 * s, z + 0.2], 2); }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(p, 3)); g.setAttribute("part", new THREE.Float32BufferAttribute(k, 1)); scene.add(new THREE.Mesh(g, hut)); }

  // ---------- mustard in flower ----------
  const plant = canvasTexture(128, 128, (g) => { g.lineCap = "round"; for (let i = 0; i < 9; i++) { const x = 64 + (i - 4) * 7, top = 22 + 26 * hash(i, 3), tx = x + (hash(i, 4) - 0.5) * 22; g.strokeStyle = i % 2 ? "#5d8a24" : "#456f1c"; g.lineWidth = 3; g.beginPath(); g.moveTo(64 + (i - 4) * 3, 128); g.quadraticCurveTo(x, 84, tx, top); g.stroke(); for (let k = 0; k < 9; k++) { const a = hash(i * 9 + k, 5) * TAU, r = 9 * Math.sqrt(hash(i * 9 + k, 6)); g.fillStyle = k % 3 ? "#ffd21a" : "#ffe95c"; g.beginPath(); g.arc(tx + Math.cos(a) * r, top + 4 + Math.sin(a) * r * 1.2, 3.6, 0, TAU); g.fill(); } } });
  const NP = light ? 2600 : 5600, pp = [], ps = []; for (let i = 0, k = 0; k < NP; i++) { const z = 22 - 92 * Math.pow(hash(i, 31), 1.25), x = (hash(i, 32) - 0.5) * (26 + (30 - z) * 1.5); if (Math.hypot(x, z) < 8.2 + hash(i, 34) * 1.5 || (z > 6 && Math.abs(x - 1.5) < 2.2 + (z - 6) * 0.42)) continue; pp.push(x, hill(x, z), z); ps.push(0.75 + 0.55 * hash(i, 33), hash(i, 35)); k++; }
  { const order = [...Array(NP).keys()].sort((a, b) => pp[a * 3 + 2] - pp[b * 3 + 2]), P = order.flatMap((i) => pp.slice(i * 3, i * 3 + 3)), S = order.flatMap((i) => ps.slice(i * 2, i * 2 + 2));
    points(scene, [["position", P, 3], ["s", S, 2]], { ...U, map: { value: plant } },
      `attribute vec2 s; uniform float uPx; varying vec3 vL; varying float vD, vA; ${DECL} void main(){ vec3 p = position; p.y += 0.62*s.x; p.x += 0.05*sin(uT*1.3 + position.x*0.4 + position.z*0.3); float r = length(position.xz); vL = mix(vec3(0.030,0.040,0.100) + vec3(2.3,0.95,0.24)*uFire*flick()*(5.0/(8.0+r*r*0.42)), vec3(0.86,0.76,0.60)*(0.80+0.25*s.y), uDay); vec4 mv = modelViewMatrix*vec4(p,1.0); vD = -mv.z; vA = atan(mv.x,-mv.z); gl_PointSize = 1.55*s.x*uPx/-mv.z; gl_Position = projectionMatrix*mv; }`,
      `uniform sampler2D map; varying vec3 vL; varying float vD, vA; ${DECL} void main(){ vec4 c = texture2D(map, vec2(gl_PointCoord.x, 1.0-gl_PointCoord.y)); if(c.a < 0.42) discard; float shade = mix(1.0, 0.45, smoothstep(0.35,1.0,gl_PointCoord.y)); gl_FragColor = vec4(fogged(c.rgb*vL*shade, vD, vA),1.0); }`, THREE.NoBlending).material.depthWrite = true; }

  // ---------- the bonfire ----------
  const logs = new THREE.Group(); scene.add(logs); const bark = new THREE.MeshStandardMaterial({ color: "#5a3a26", roughness: 1, emissive: "#ff4a10", emissiveIntensity: 0.25 }), logG = new THREE.CylinderGeometry(0.17, 0.23, 3.7, 9);
  for (let i = 0; i < 11; i++) { const a = (i / 11) * TAU, l = new THREE.Mesh(logG, bark), s = 0.8 + 0.35 * hash(i, 41); l.scale.set(1, s, 1); l.position.set(Math.cos(a) * 0.86, 1.32 * s, Math.sin(a) * 0.86); l.rotation.set(Math.sin(a) * -0.52, 0, Math.cos(a) * 0.52); logs.add(l); }
  for (let i = 0; i < 15; i++) { const a = (i / 15) * TAU, b = new THREE.Mesh(new THREE.DodecahedronGeometry(0.30 + 0.12 * hash(i, 43)), new THREE.MeshStandardMaterial({ color: "#6d6260", roughness: 1 })); b.position.set(Math.cos(a) * 2.35, 0.12, Math.sin(a) * 2.35); logs.add(b); }
  const lamp = new THREE.PointLight("#ff8a34", 60, 60, 1.6); lamp.position.set(0, 2.6, 1.2); const hemi = new THREE.HemisphereLight("#a8c8ff", "#5a4020", 0.1), sunL = new THREE.DirectionalLight("#ffe0b0", 0); sunL.position.set(30, 26, 20); scene.add(lamp, hemi, sunL);
  const flame = (w, h, y, z, seed) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h).translate(0, h / 2, 0), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { ...U, seed: { value: seed } }, vertexShader: "varying vec2 vU; void main(){ vU = uv; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
    fragmentShader: `varying vec2 vU; uniform float seed; ${DECL} void main(){ vec2 u = vU; float x = (u.x-0.5)*2.0, y = u.y; vec2 p = vec2(x*2.3 + seed*7.0, y*2.4 - uT*1.9); float n = fbm(p + vec2(0.0,seed)), n2 = fbm(p*2.1 - vec2(0.0,uT*1.4)); x += (n-0.5)*0.95*y + 0.10*sin(uT*3.0 + seed*5.0 + y*4.0)*y; float wd = 0.60*(1.0-pow(y,1.25))*smoothstep(-0.04,0.13,y) + 0.02; float body = 1.0 - smoothstep(wd*0.25, wd, abs(x)); float heat = clamp(body*(1.25 - y*0.95) + (n2-0.52)*1.15*(0.35+y), 0.0, 1.0); heat *= smoothstep(1.0,0.72,y)*smoothstep(0.92,0.55,abs(vU.x-0.5)*2.0 + 0.25*y);
      vec3 c = mix(vec3(0.85,0.10,0.01), vec3(1.5,0.50,0.07), smoothstep(0.18,0.55,heat)); c = mix(c, vec3(1.55,1.0,0.36), smoothstep(0.60,1.0,heat)); gl_FragColor = vec4(c*smoothstep(0.10,0.48,heat)*uFire,1.0); }` })); m.position.set(0, y, z); m.renderOrder = 3; scene.add(m); return m; };
  const flames = [flame(5.0, 6.6, 0.35, 0, 1), flame(3.7, 5.0, 0.30, 0.35, 2.4), flame(2.7, 3.4, 0.25, 0.6, 4.1)];
  const dot = softDot(), glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: dot, color: "#ff7a26", blending: THREE.AdditiveBlending, transparent: true, depthWrite: false })); glow.position.set(0, 3, 0.4); scene.add(glow);
  // sparks that only climb and go out
  const NS = light ? 130 : 260, sp = []; for (let i = 0; i < NS; i++) sp.push(hash(i, 51), hash(i, 52), hash(i, 53), hash(i, 54));
  points(scene, [["position", new Array(NS * 3).fill(0), 3], ["s", sp, 4]], { ...U, map: { value: dot } },
    `attribute vec4 s; uniform float uPx; varying float vA; ${DECL} void main(){ float L = 2.6 + 2.4*s.x, a = mod(uT + s.y*9.0, L), k = a/L, turn = s.z*6.283 + a*(1.2+s.w*1.6); float rad = 0.35 + 0.9*s.w + a*(0.35 + 0.5*s.x); vec3 p = vec3(cos(turn)*rad + a*0.35, 1.6 + a*(2.5+1.8*s.z), sin(turn)*rad*0.8); vA = uFire*smoothstep(0.0,0.08,k)*pow(1.0-k,1.2)*(0.7+0.3*sin(uT*30.0+s.y*90.0)); vec4 mv = modelViewMatrix*vec4(p,1.0); gl_PointSize = max((0.13+0.12*s.w)*uPx/-mv.z,1.5); gl_Position = projectionMatrix*mv; }`,
    "uniform sampler2D map; varying float vA; void main(){ float r = length(gl_PointCoord-0.5)*2.0; gl_FragColor = vec4(vec3(1.7,0.72,0.20)*(texture2D(map,gl_PointCoord).a + smoothstep(0.4,0.1,r))*vA,1.0); }");

  // ---------- the kites ----------
  // the kite of these rooftops and fields: a diamond, a bowed spar, a little fan for a tail
  const NK = light ? 44 : 74, HERO = [0.4, 13.4, 5, 3.15], st = [], look = [], born = [], anchor = [];
  const TONES = [["#e5173f", "#ffd23c"], ["#1565d8", "#ffffff"], ["#ff7a12", "#7b1fa2"], ["#0f9d58", "#ffe14a"], ["#d81b72", "#ffb63c"], ["#5a2bc2", "#ff8fb4"], ["#ffc414", "#d9262e"], ["#0aa3b8", "#fff2c2"]].map((p) => p.map((c) => new THREE.Color(c)));
  for (let i = 0; i < NK; i++) {
    const hero = i === 0, ring = i / NK, z = hero ? HERO[2] : mix(-6, -95, Math.pow(hash(i, 61), 0.85)), wide = 0.62 * (34 - z), spot = (k) => [(hash(i + k * 97, 62) - 0.5) * 2 * wide, (0.10 + 0.42 * hash(i + k * 97, 63)) * (34 - z) + 2.0];
    // on a wide screen the wish stands on the left: no kite takes a place behind its words
    const behind = ([a, b]) => { const f = 1 / ((33.5 - z) * 0.3153), u = (a * f / 1.778 + 1.4) / 2, v = (1 - (b - 9 * (33.5 - z) / 33 - 2.4 * (1 - (33.5 - z) / 33)) * f) / 2; return u < 0.56 && v > 0.22; };
    let k = 0, [x, y] = hero ? HERO : spot(0); while (!hero && k < 9 && behind([x, y])) [x, y] = spot(++k);
    st.push(x, y, z, hero ? HERO[3] : 0.95 + 0.55 * hash(i, 64)); born.push(hero ? 0.05 : 0.05 + 1.5 * ring + 0.35 * hash(i, 65), hash(i, 66), i % 6, hero ? 1 : 0);
    const [a, b] = TONES[i % TONES.length]; look.push(a.r, a.g, a.b, b.r, b.g, b.b); anchor.push(x * 0.45 + (hash(i, 67) - 0.5) * 22, 1.0, Math.min(8, z + 26 + 10 * hash(i, 68)));
  }
  const PLACE = `vec4 place(vec4 st, vec4 b){ float a = max(uGo - b.x, 0.0), k = 1.0 - exp(-a*mix(1.35,1.15,b.w)); k = mix(k, 1.0, uAll); float w = b.y*6.2832; vec3 from = vec3(sin(w*3.0)*0.7, 3.2 + 1.6*b.y, 0.6), to = st.xyz;
      vec3 p = mix(from, to, k); float swirl = 4.0*k*(1.0-k); p += vec3(cos(w + a*2.6), 0.5, sin(w + a*2.6))*swirl*(2.6 + 2.4*b.y)*(1.0-0.55*b.w);
      float q = k*mix(1.0, 0.42, b.w); p += vec3(sin(uT*0.55 + w)*1.35 + 0.5*sin(uT*1.3 + w*2.0), 0.75*sin(uT*0.8 + w*1.7), 0.0)*q*(0.5 + st.w*0.4); return vec4(p, max(k, uAll)); }`;
  const kite = [], uvw = [], tri = (...v) => { for (const [x, y, f] of v) { kite.push(x, y, -0.16 * x * x); uvw.push(x, y, f); } };
  tri([0, 1, 0], [-0.92, 0.12, 0], [0, 0.12, 0]); tri([0, 1, 0], [0, 0.12, 0], [0.92, 0.12, 0]); tri([-0.92, 0.12, 0], [0, -1, 0], [0, 0.12, 0]); tri([0, 0.12, 0], [0, -1, 0], [0.92, 0.12, 0]); tri([0, -0.92, 1], [-0.24, -1.30, 1], [0.24, -1.30, 1]);
  const kites = swarm(scene, [["position", kite, 3], ["shape", uvw, 3]], NK, [["st", st, 4], ["b", born, 4], ["cA", look.filter((_, i) => i % 6 < 3), 3], ["cB", look.filter((_, i) => i % 6 > 2), 3]], U,
    `attribute vec4 st, b; attribute vec3 cA, cB, shape; varying vec3 vS, vA, vB, vN; varying float vK, vKind, vD, vAz; uniform float uAll, uLeft; ${DECL} ${PLACE}
      void main(){ vec4 c = place(st,b); vec4 mid = projectionMatrix*modelViewMatrix*vec4(c.xyz,1.0); float w = b.y*6.2832, open = mix(smoothstep(0.10,0.55,c.w), 1.0, uAll); float roll = 0.32*sin(uT*0.9 + w)*(1.0-0.45*b.w) + (1.0-open)*8.0*(b.y+0.3) + 0.12*sin(uT*2.1+w), yaw = 0.35*sin(uT*0.6 + w*2.0)*(1.0-0.5*b.w), pit = -0.25 + 0.18*sin(uT*0.7 + w);
        vec3 p = position*vec3(0.96,1.0,1.0); p.z += 0.02*sin(uT*9.0 + shape.y*5.0 + w)*shape.z; vec3 n = normalize(vec3(0.32*position.x,0.0,1.0)); mat2 R = mat2(cos(roll),sin(roll),-sin(roll),cos(roll)); p.xy = R*p.xy; n.xy = R*n.xy; mat2 Y = mat2(cos(yaw),sin(yaw),-sin(yaw),cos(yaw)); p.xz = Y*p.xz; n.xz = Y*n.xz; mat2 X = mat2(cos(pit),sin(pit),-sin(pit),cos(pit)); p.yz = X*p.yz; n.yz = X*n.yz;
        vS = shape; vA = cA; vB = cB; vN = n; vK = open; vKind = b.z; vec4 mv = modelViewMatrix*vec4(c.xyz + p*st.w*mix(0.05,1.0,open),1.0); vD = -mv.z; vAz = atan(mv.x,-mv.z); gl_Position = (uGo > b.x || uAll > 0.5) && mid.x > uLeft*mid.w ? projectionMatrix*mv : vec4(2.0,2.0,2.0,1.0); }`,
    `varying vec3 vS, vA, vB, vN; varying float vK, vKind, vD, vAz; ${DECL} void main(){ vec2 p = vS.xy; float m = abs(p.x)/0.92, e = fwidth(p.x)+0.004, k = 0.0, f = vKind;
        if(f < 0.5) k = smoothstep(-e,e,p.x); else if(f < 1.5) k = smoothstep(0.36+e,0.36-e,length(p-vec2(0.0,0.10))); else if(f < 2.5) k = smoothstep(-e,e,p.y-0.12); else if(f < 3.5) k = smoothstep(-e,e,sin((abs(p.x)+p.y)*9.0)*0.1); else if(f < 4.5) k = smoothstep(-e,e,p.x*(p.y-0.12)); else { float a = atan(p.x,p.y-0.10); k = smoothstep(-0.06,0.06,sin(a*8.0)); k = mix(k, 0.0, smoothstep(0.24+e,0.24-e,length(p-vec2(0.0,0.10)))); }
        vec3 c = mix(vA, vB, k); if(vS.z > 0.5) c = mix(vB, vA, step(0.5,fract(p.y*9.0))); float spar = smoothstep(0.020+e,0.020-e,abs(p.x))*step(-1.0,p.y); float bow = smoothstep(0.018+e,0.018-e,abs(p.y - 0.12 - 0.42*(1.0-m*m) + 0.0)); c = mix(c, vec3(0.42,0.24,0.10), max(spar,bow*step(m,1.0))*0.75*step(vS.z,0.5));
        // paper lets the morning through
        float lit = 0.72 + 0.42*max(0.0, dot(vN, normalize(vec3(0.5,0.45,0.75)))); vec3 day = c*lit + c*c*0.14; vec3 ember = vec3(2.6,1.05,0.28); c = mix(ember, mix(c*0.35 + ember*0.10, day, uDay), smoothstep(0.25,1.0,vK)); gl_FragColor = vec4(fogged(c, vD*0.36, vAz),1.0); }`);
  // each kite is still a spark as it climbs
  points(scene, [["position", new Array(NK * 3).fill(0), 3], ["st", st, 4], ["b", born, 4]], { ...U, map: { value: dot } },
    `attribute vec4 st, b; uniform float uPx, uAll; varying float vA; ${DECL} ${PLACE} void main(){ vec4 c = place(st,b); vA = step(b.x,uGo)*(1.0-uAll)*(1.0 - smoothstep(0.30,0.92,c.w)); vec4 mv = modelViewMatrix*vec4(c.xyz,1.0); gl_PointSize = (1.3 + 2.2*b.w)*uPx/-mv.z; gl_Position = projectionMatrix*mv; }`,
    "uniform sampler2D map; varying float vA; void main(){ gl_FragColor = vec4(vec3(1.7,0.66,0.17)*texture2D(map,gl_PointCoord).a*vA,1.0); }");
  // and its string, down to somebody in the field
  { const SEG = 14, pos = [], S2 = [], B2 = [], A2 = []; for (let i = 0; i < NK; i++) for (let j = 0; j < SEG; j++) for (const e of [j, j + 1]) { pos.push(e / SEG, 0, 0); S2.push(...st.slice(i * 4, i * 4 + 4)); B2.push(...born.slice(i * 4, i * 4 + 4)); A2.push(...anchor.slice(i * 3, i * 3 + 3)); }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("st", new THREE.Float32BufferAttribute(S2, 4)); g.setAttribute("b", new THREE.Float32BufferAttribute(B2, 4)); g.setAttribute("an", new THREE.Float32BufferAttribute(A2, 3));
    const l = new THREE.LineSegments(g, new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: U, vertexShader: `attribute vec4 st, b; attribute vec3 an; uniform float uAll, uLeft; varying float vA; ${DECL} ${PLACE} void main(){ vec4 c = place(st,b); vec4 mid = projectionMatrix*modelViewMatrix*vec4(c.xyz,1.0); float k = position.x; vec3 p = mix(c.xyz, an, k); p.y -= sin(k*3.1416)*0.13*distance(c.xyz,an); vA = smoothstep(0.75,1.0,c.w)*smoothstep(0.86,0.25,k)*step(uLeft*mid.w,mid.x); gl_Position = projectionMatrix*modelViewMatrix*vec4(p,1.0); }`, fragmentShader: "varying float vA; void main(){ gl_FragColor = vec4(1.0,0.98,0.94,0.42*vA); }" })); l.frustumCulled = false; scene.add(l); }

  // ---------- the camera ----------
  const R = rig({ camera, frameAbove, top: [0.4, 17.3, 5], foot: [0.4, 8.6, 5], aside: 0.2, highest: 0.13, tall: [0.0, 0.10], back: 1.18,
    KEYS: [[0, 5.5, 1.9, 19, 0, 3.0, 0, 0], [1.4, 3.4, 1.75, 15.6, 0, 3.4, 0, 0], [T.turn, 2.0, 1.7, 14.2, 0, 4.2, 0, 0], [3.7, 0.8, 1.9, 22, 0.1, 8.2, 0, 0.25], [5.4, 0, 2.3, 33, 0.2, 9.0, 0, 1], [16, -0.6, 2.4, 34, 0.2, 9.0, 0, 1], [60, -1.2, 2.5, 34.6, 0.2, 9.0, 0, 1]] });
  let stage = null;
  function update(t) {
    const since = stage ? (stage === "day" ? 30 : -9) : t - T.turn, day = stage ? (stage === "day" ? 1 : 0) : smooth(0.15, 2.3, since), roar = stage ? 0 : Math.exp(-Math.abs(since) * 2.4);
    U.uT.value = t; U.uDay.value = day; U.uFire.value = (1 + 0.22 * roar) * (1 - smooth(0.35, 1.7, since)); U.uGo.value = since; U.uAll.value = stage === "day" ? 1 : 0; U.uPx.value = R.px;
    R.place(t);
    const fl = 0.86 + 0.1 * Math.sin(t * 11) + 0.07 * Math.sin(t * 17.3 + 1), F = U.uFire.value; lamp.intensity = 95 * F * fl; hemi.intensity = mix(0.12, 1.9, day); sunL.intensity = 2.0 * day; bark.emissiveIntensity = 0.35 * F; logs.scale.y = 1 - 0.72 * day;
    glow.material.opacity = 0.34 * F * fl; glow.scale.set(17 + 3 * roar, 14 + 3 * roar, 1); for (const f of flames) { f.visible = F > 0.01; f.rotation.y = Math.atan2(camera.position.x, camera.position.z); f.scale.y = 0.9 + 0.12 * Math.sin(t * 7 + f.position.z * 9) + 0.35 * roar; }
  }
  return { scene, camera, update, resize: (w, h, pr) => R.size(w, h, pr), busy: T.turn + 1.4, bloom: { strength: 0.26, radius: 0.6, threshold: 1.0 }, exposure: 1.02, setView: (v) => { R.view = v?.at ? v : null; stage = v?.stage ?? null; U.uLeft.value = v?.left ?? -9; }, project: () => [] };
}
