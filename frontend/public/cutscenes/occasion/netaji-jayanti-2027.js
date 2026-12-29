// Netaji Jayanti 2027 (23 January): a storm lantern on a rock, high above a
// dark valley. Its flame is lit, and down on the winding road other lamps
// answer, a few, then hundreds; the column climbs towards the pass and the
// first light opens behind the mountains. No map, no flag, no likeness.
//
// Stages: "eve" (22 January: the lantern and the first lamps) and "day".
// All drawn in code; the scene is a function of the time t.
import * as THREE from "three";
const { TAU, clamp, mix, smooth, hash, GLSL, softDot, rayTexture, points, swarm, rig } = await import(new URL(`./kit.js${new URL(import.meta.url).search}`, import.meta.url).href);

export const T = { lit: 0.9, title: 5.0, line: 5.7, actions: 6.6 };
export const LOOK = { a: "#fffaf0", b: "#ffd08a", c: "#ff9648", glow: "#ffb45e", veil: "8, 10, 34", veil2: "7, 9, 30", shade: "40%" };

export function build({ renderer, light, frameAbove }) {
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(35, 1, 0.05, 2600);
  const U = { uT: { value: 0 }, uDawn: { value: 0 }, uFlame: { value: 0 }, uGo: { value: -1 }, uFront: { value: 0 }, uPx: { value: 1 } };
  const DECL = `uniform float uT, uDawn, uFlame, uGo, uFront; ${GLSL}
    float flick(){ return 0.90 + 0.06*sin(uT*9.0) + 0.05*sin(uT*14.7+1.0); }
    vec3 air(vec3 d){ float y = max(d.y,0.0), az = atan(d.x,-d.z), s = exp(-sq((az-0.13)/0.55));
      vec3 lo = mix(vec3(0.050,0.052,0.125), mix(vec3(0.42,0.20,0.20), vec3(1.25,0.56,0.20), s), uDawn), mid = mix(vec3(0.020,0.028,0.090), mix(vec3(0.17,0.12,0.24), vec3(0.62,0.26,0.24), s), uDawn), top = mix(vec3(0.0045,0.0085,0.040), vec3(0.030,0.048,0.150), uDawn);
      vec3 c = mix(lo, mid, smoothstep(0.03,0.20,y)); c = mix(c, top, smoothstep(0.15,0.55,y)); return c + vec3(1.0,0.50,0.16)*exp(-length(vec2((az-0.13)*0.9,y-0.085))*7.0)*uDawn*0.85; }`;

  // ---------- the sky ----------
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(1400, 48, 32), new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, uniforms: U,
    vertexShader: "varying vec3 vD; void main(){ vD = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
    fragmentShader: `varying vec3 vD; ${DECL} void main(){ vec3 d = normalize(vD); vec3 c = air(d); float y = max(d.y,0.0), az = atan(d.x,-d.z);
      vec2 g = vec2(az*64.0, asin(clamp(d.y,-1.0,1.0))*64.0), id = floor(g); float r = h21(id); vec2 q = fract(g)-0.5-(vec2(h21(id+3.1),h21(id+7.7))-0.5)*0.6; float hide = smoothstep(0.06,0.30 + 0.25*uDawn,y); c += vec3(0.86,0.92,1.0)*smoothstep(0.875,1.0,r)*exp(-dot(q,q)*150.0)*(0.55+0.45*sin(uT*(1.0+4.0*h21(id+1.7))+r*40.0))*hide*(1.35 - 0.85*uDawn);
      float band = exp(-sq((y-0.40-0.42*az)/0.15)); c += vec3(0.060,0.066,0.130)*band*(0.3+1.1*fbm(vec2(az*5.0,y*11.0)+2.0))*(1.0-0.8*uDawn);
      vec2 p = d.xz/(y+0.10)*vec2(0.34,1.0) + vec2(uT*0.006,0.0); float k = smoothstep(0.50,0.82,fbm(p+0.4*fbm(p*1.3+3.0)))*smoothstep(0.03,0.11,y)*smoothstep(0.5,0.22,y); c = mix(c, mix(vec3(0.030,0.032,0.080), mix(vec3(0.30,0.14,0.20), vec3(1.35,0.52,0.24), exp(-sq((az-0.13)/0.5))), uDawn), k*0.62);
      gl_FragColor = vec4(c,1.0); }` })));
  const rays = new THREE.Sprite(new THREE.SpriteMaterial({ map: rayTexture(32), color: "#ff9c50", blending: THREE.AdditiveBlending, transparent: true, depthWrite: false, opacity: 0 })); rays.position.set(118, 62, -900); scene.add(rays);

  // ---------- the mountains ----------
  const nz = (x, s) => { const i = Math.floor(x), f = x - i, u = f * f * (3 - 2 * f); return mix(hash(i, s), hash(i + 1, s), u); };
  const ridge = (x, s, f) => { let a = 0, k = 0.5; for (let i = 0; i < 6; i++) { const n = 1 - Math.abs(2 * nz(x * f * Math.pow(2.03, i) + i * 17, s + i) - 1); a += k * n * (i ? 0.9 : 1); k *= 0.52; } return a; };
  const PASS = 60; // the pass the road climbs to, and where the light comes from
  const range = (z, base, h, s, f, tone, dip) => { const W = -z * 0.95 + 90, sh = new THREE.Shape(), step = W / (light ? 240 : 420); sh.moveTo(-W, -260); for (let x = -W; x <= W; x += step) { const d = 1 - dip * Math.exp(-Math.pow((x - PASS * (-z / 480)) / (-z * 0.16), 2)); sh.lineTo(x, base + h * ridge(x, s, f) * d); } sh.lineTo(W, -260);
    const m = new THREE.Mesh(new THREE.ShapeGeometry(sh), new THREE.ShaderMaterial({ uniforms: { ...U, tone: { value: tone } }, vertexShader: "varying vec3 vP; void main(){ vP = (modelMatrix*vec4(position,1.0)).xyz; gl_Position = projectionMatrix*viewMatrix*vec4(vP,1.0); }",
      fragmentShader: `varying vec3 vP; uniform float tone; ${DECL} void main(){ vec3 d = normalize(vP - cameraPosition); vec3 body = mix(vec3(0.012,0.016,0.044), vec3(0.052,0.034,0.070), uDawn)*(0.8+0.5*fbm(vP.xy*0.035)); vec3 a = air(vec3(d.x,0.035,d.z)); float mist = exp(-max(vP.y+34.0,0.0)/26.0); gl_FragColor = vec4(mix(body, a, clamp(tone + mist*0.55*(0.35+0.65*fbm(vec2(vP.x*0.012 + uT*0.02, vP.y*0.05)))*(0.5+0.5*uDawn),0.0,0.94)*mix(0.72,1.0,uDawn)),1.0); }` })); m.position.z = z; scene.add(m); };
  range(-880, -30, 150, 11, 0.0065, 0.62, 0.42); range(-640, -48, 122, 23, 0.0085, 0.42, 0.48); range(-430, -58, 92, 37, 0.0120, 0.24, 0.52);

  // ---------- the valley, and the road that winds up it ----------
  const RUN = []; for (let i = 0; i <= 240; i++) { const u = i / 240, z = mix(-26, -418, Math.pow(u, 1.12)), w = mix(17, 34, u) * Math.sin(u * 15.5 + 0.5) * (1 - 0.55 * u * u); RUN.push(new THREE.Vector3(7 + PASS * Math.pow(u, 1.5) * 0.84 + w, mix(-15.5, -13, u) + 33 * Math.pow(u, 2.4), z)); }
  const road = new THREE.CatmullRomCurve3(RUN), LEN = road.getLength();
  const roadAt = RUN.map((p) => p), floorAt = (x, z) => { let y = -16.5 + 34 * Math.pow(clamp((-z - 26) / 392), 2.4); return y; };
  const cut = (x, z) => { let best = 1e9, by = 0; for (const p of roadAt) { const d = Math.hypot(p.x - x, (p.z - z) * 1.0); if (d < best) { best = d; by = p.y; } } return [best, by]; };
  { const NX = light ? 90 : 150, NZ = light ? 80 : 130, g = new THREE.PlaneGeometry(1, 1, NX, NZ), p = g.attributes.position, rd = []; for (let i = 0; i < p.count; i++) { const u = p.getX(i) + 0.5, v = 0.5 - p.getY(i), z = mix(-6, -470, Math.pow(v, 1.35)), x = (u - 0.5) * (130 - z * 1.75) + 12, [d, ry] = cut(x, z); const side = Math.abs(x - 12 - PASS * 0.8 * Math.pow(clamp(-z / 420), 1.5)); const bumps = 5.5 * nz(x * 0.055 + 30, 5) * nz(z * 0.06 + 70, 6) + 1.6 * nz(x * 0.21 + 9, 7) * nz(z * 0.2 + 40, 8) + 0.0026 * Math.pow(clamp(side - 34, 0, 88), 1.75); const y = floorAt(x, z) + bumps, k = smooth(3.2, 12, d); p.setXYZ(i, x, mix(ry - 0.35, y, k), z); rd.push(d); }
    g.setAttribute("road", new THREE.Float32BufferAttribute(rd, 1)); g.computeVertexNormals();
    scene.add(new THREE.Mesh(g, new THREE.ShaderMaterial({ uniforms: U, side: THREE.DoubleSide, vertexShader: "attribute float road; varying vec3 vP, vN; varying float vR; void main(){ vP = position; vN = normal; vR = road; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
      fragmentShader: `varying vec3 vP, vN; varying float vR; ${DECL} void main(){ vec3 n = normalize(vN); if(n.y < 0.0) n = -n; float d = length(cameraPosition - vP), g = fbm(vP.xz*0.30); vec3 base = mix(vec3(0.020,0.028,0.052), vec3(0.074,0.052,0.066), uDawn)*(0.55+0.8*g)*(0.7+0.5*n.y); base += vec3(0.95,0.42,0.16)*max(0.0,dot(n,normalize(vec3(0.15,0.30,-1.0))))*uDawn*0.11; float dirt = smoothstep(3.0,1.4,vR); base = mix(base, base*1.7 + vec3(0.012,0.008,0.006), dirt);
        float reach = smoothstep(0.0,30.0,uFront - (-vP.z)); base += vec3(1.0,0.45,0.13)*exp(-vR*0.42)*reach*step(0.0,uGo)*0.20*(0.75+0.5*g);
        vec3 a = air(vec3(normalize(vP-cameraPosition).x,0.03,-1.0)); float mist = (1.0-exp(-max(d-60.0,0.0)/330.0))*0.85; gl_FragColor = vec4(mix(base,a,mist*mix(0.55,0.80,uDawn)),1.0); }` }))); }
  // pines on the slopes
  { const NT = light ? 260 : 560, at = []; for (let i = 0, k = 0; k < NT && i < 6000; i++) { const z = -34 - 330 * Math.pow(hash(i, 91), 1.3), x = 12 + (hash(i, 92) - 0.5) * (110 - z * 1.3), [d, ry] = cut(x, z); if (d < 6.5) continue; const side = Math.abs(x - 12 - PASS * 0.8 * Math.pow(clamp(-z / 420), 1.5)); if (side > 84 || hash(i, 95) > 0.25 + side / 90) continue; const y = floorAt(x, z) + 5.5 * nz(x * 0.055 + 30, 5) * nz(z * 0.06 + 70, 6) + 1.6 * nz(x * 0.21 + 9, 7) * nz(z * 0.2 + 40, 8) + 0.0026 * Math.pow(clamp(side - 34, 0, 88), 1.75); at.push(x, mix(ry, y, smooth(3.2, 12, d)) - 0.6, z, 0.7 + 0.8 * hash(i, 93)); k++; }
    const p = [], n = 7; for (const [r, y0, y1] of [[1.5, 0.6, 3.6], [1.15, 2.2, 5.0], [0.75, 3.8, 6.4]]) for (let i = 0; i < n; i++) { const a = (i / n) * TAU, b = ((i + 1) / n) * TAU; p.push(Math.cos(a) * r, y0, Math.sin(a) * r, Math.cos(b) * r, y0, Math.sin(b) * r, 0, y1, 0); }
    swarm(scene, [["position", p, 3]], at.length / 4, [["at", at, 4]], U, "attribute vec4 at; varying vec3 vP; varying float vY; void main(){ vP = at.xyz + position*at.w; vY = position.y; gl_Position = projectionMatrix*modelViewMatrix*vec4(vP,1.0); }", `varying vec3 vP; varying float vY; ${DECL} void main(){ float d = length(cameraPosition-vP); vec3 c = mix(vec3(0.007,0.011,0.024), vec3(0.030,0.022,0.036), uDawn)*(0.7+0.12*vY); vec3 a = air(vec3(normalize(vP-cameraPosition).x,0.03,-1.0)); gl_FragColor = vec4(mix(c,a,(1.0-exp(-max(d-60.0,0.0)/330.0))*mix(0.45,0.70,uDawn)),1.0); }`); }

  // ---------- the march ----------
  // the road written into a picture, so each lamp can walk along it
  const N = 256, data = new Float32Array(N * 4), v = new THREE.Vector3(); for (let i = 0; i < N; i++) { road.getPointAt(i / (N - 1), v); data.set([v.x, v.y, v.z, 1], i * 4); }
  const path = new THREE.DataTexture(data, N, 1, THREE.RGBAFormat, THREE.FloatType); path.minFilter = path.magFilter = THREE.NearestFilter; path.needsUpdate = true;
  const WALK = `uniform sampler2D path; vec3 road(float u){ float x = clamp(u,0.0,1.0)*${(N - 1).toFixed(1)}; float i = floor(x); vec3 a = texture2D(path, vec2((i+0.5)/${N.toFixed(1)},0.5)).xyz, b = texture2D(path, vec2((min(i+1.0,${(N - 1).toFixed(1)})+0.5)/${N.toFixed(1)},0.5)).xyz; return mix(a,b,x-i); }
    vec3 walker(vec3 s){ float u = fract(s.x + uT*${(1.5 / LEN).toFixed(6)}); vec3 p = road(u), q = road(min(u+0.004,1.0)); vec2 f = normalize(q.xz-p.xz + vec2(1e-4)); p.xz += vec2(-f.y,f.x)*s.y; return p; }`;
  const NL = light ? 380 : 720, ls = []; for (let i = 0; i < NL; i++) ls.push((i + hash(i, 101) * 0.8) / NL, (hash(i, 102) - 0.5) * 3.0, hash(i, 103));
  const dot = softDot(), UP = { ...U, map: { value: dot }, path: { value: path } };
  // the people, dark shapes with a lamp in the hand
  const body = (() => { const p = [], q = (x0, y0, x1, y1, w0, w1) => p.push(x0 - w0, y0, 0, x0 + w0, y0, 0, x1 + w1, y1, 0, x0 - w0, y0, 0, x1 + w1, y1, 0, x1 - w1, y1, 0); q(-0.10, 0, -0.07, 0.86, 0.07, 0.11); q(0.13, 0, 0.07, 0.86, 0.07, 0.11); q(0, 0.80, 0, 1.45, 0.20, 0.25); q(0, 1.42, 0, 1.50, 0.10, 0.10); for (let i = 0; i < 8; i++) { const a = (i / 8) * TAU, b = ((i + 1) / 8) * TAU; p.push(0, 1.63, 0, Math.cos(a) * 0.135, 1.63 + Math.sin(a) * 0.16, 0, Math.cos(b) * 0.135, 1.63 + Math.sin(b) * 0.16, 0); } q(0.22, 1.36, 0.42, 1.02, 0.05, 0.045); return p; })();
  swarm(scene, [["position", body, 3]], NL, [["s", ls, 3]], UP, `attribute vec3 s; varying float vD; ${DECL} ${WALK} void main(){ vec3 p = walker(s); p.y += 0.05*abs(sin(uT*4.6 + s.z*40.0)); vec3 v = position*1.25; v.x += 0.05*sin(uT*4.6 + s.z*40.0)*step(position.y,0.5); vec3 r = normalize(vec3(viewMatrix[0][0],viewMatrix[1][0],viewMatrix[2][0])); vec4 mv = viewMatrix*vec4(p + r*v.x + vec3(0.0,v.y,0.0),1.0); vD = -mv.z; gl_Position = projectionMatrix*mv; }`,
    `varying float vD; ${DECL} void main(){ gl_FragColor = vec4(mix(mix(vec3(0.010,0.009,0.018), vec3(0.030,0.018,0.030), uDawn), air(vec3(0.1,0.03,-1.0)), (1.0-exp(-max(vD-60.0,0.0)/330.0))*mix(0.45,0.70,uDawn)),1.0); }`);
  points(scene, [["position", ls, 3]], UP, `uniform float uPx; varying float vA; ${DECL} ${WALK} void main(){ vec3 s = position, p = walker(s); p.y += 1.35; float on = smoothstep(0.0, 6.0, uFront - (-p.z) - 12.0*s.z)*step(0.0,uGo); vA = on*(0.80+0.20*sin(uT*5.0*(0.7+s.z)+s.z*60.0)); vec4 mv = viewMatrix*vec4(p,1.0); float size = 2.7*uPx/-mv.z; vA *= clamp(size/3.2, 0.45, 1.0); gl_PointSize = max(size, 3.2); gl_Position = projectionMatrix*mv; }`,
    "uniform sampler2D map; varying float vA; void main(){ float r = length(gl_PointCoord-0.5)*2.0; gl_FragColor = vec4((vec3(1.0,0.50,0.15)*texture2D(map,gl_PointCoord).a*0.95 + vec3(1.35,0.72,0.24)*smoothstep(0.24,0.06,r))*vA,1.0); }");

  // ---------- the lantern on its rock ----------
  const near = new THREE.Group(); scene.add(near);
  const n3 = (x, y, z) => 0.5 + 0.25 * (Math.sin(x * 2.1 + y) * Math.cos(z * 1.7 + x) + Math.sin(y * 3.3 + z * 2.4) * 0.6 + Math.sin(x * 6.1 + z * 5.3 + y * 4.0) * 0.35);
  const stone = new THREE.MeshStandardMaterial({ color: "#5d5566", roughness: 0.95, flatShading: true }), rock = (x, y, z, rx, ry, rz, s) => { const g = new THREE.IcosahedronGeometry(1, 6), p = g.attributes.position, q = new THREE.Vector3(); for (let i = 0; i < p.count; i++) { q.fromBufferAttribute(p, i); const k = 0.72 + 0.5 * n3(q.x * 1.7 + s, q.y * 1.7, q.z * 1.7 + s); p.setXYZ(i, q.x * k * rx, Math.min(q.y * k, 0.80 + 0.03 * n3(q.x * 5, s, q.z * 5)) * ry, q.z * k * rz); } g.computeVertexNormals(); const m = new THREE.Mesh(g, stone); m.position.set(x, y, z); near.add(m); };
  rock(0, -0.80, 0, 1.55, 1.0, 1.15, 3); rock(1.75, -1.35, 0.3, 1.3, 1.0, 1.0, 9); rock(-1.8, -1.55, -0.1, 1.35, 1.0, 1.0, 15); rock(3.6, -2.0, -0.4, 1.7, 1.2, 1.3, 21); rock(-3.9, -2.3, -0.4, 1.8, 1.2, 1.3, 27);
  const metal = new THREE.MeshStandardMaterial({ color: "#8a8f9c", roughness: 0.38, metalness: 0.85 }), brass = new THREE.MeshStandardMaterial({ color: "#c98f3e", roughness: 0.32, metalness: 0.9 });
  const pm = new THREE.PMREMGenerator(renderer), es = new THREE.Scene(); es.background = new THREE.Color("#0c1236"); for (const [x, y, z, c, s] of [[4, 2, -8, "#ff9a50", 2.6], [-7, 4, 4, "#5a78d8", 2.2], [0, 7, 0, "#33407a", 2.6], [3, 0, 6, "#ffb060", 1.0]]) { const m = new THREE.Mesh(new THREE.SphereGeometry(s, 16, 12), new THREE.MeshBasicMaterial({ color: new THREE.Color(c).multiplyScalar(2.4) })); m.position.set(x, y, z); es.add(m); } scene.environment = pm.fromScene(es, 0.03).texture; pm.dispose(); scene.environmentIntensity = 0.55;
  const L = new THREE.Group(); near.add(L); const put = (g, m, y, x = 0, z = 0) => { const o = new THREE.Mesh(g, m); o.position.set(x, y, z); L.add(o); return o; }, lathe = (pts, n = 40) => new THREE.LatheGeometry(pts.map(([x, y]) => new THREE.Vector2(x, y)), n);
  put(lathe([[0, 0], [0.33, 0], [0.36, 0.03], [0.36, 0.17], [0.32, 0.23], [0.20, 0.27], [0.12, 0.29]]), metal, 0); put(new THREE.CylinderGeometry(0.045, 0.045, 0.05, 12), brass, 0.25, 0.23, 0); put(lathe([[0.10, 0], [0.15, 0.02], [0.155, 0.10], [0.11, 0.13], [0.05, 0.15]]), brass, 0.28);
  put(lathe([[0.21, 0], [0.23, 0.015], [0.23, 0.045], [0.19, 0.05]]), brass, 0.40); put(lathe([[0.17, 0], [0.22, 0.02], [0.21, 0.08], [0.13, 0.15], [0.13, 0.23], [0.21, 0.26], [0.22, 0.30], [0.12, 0.36], [0.04, 0.40]]), metal, 1.02);
  const glass = put(lathe([[0.155, 0], [0.225, 0.12], [0.245, 0.26], [0.215, 0.42], [0.15, 0.57]], 48), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, side: THREE.DoubleSide, uniforms: U, vertexShader: "varying vec3 vN, vV; varying float vY; void main(){ vec4 mv = modelViewMatrix*vec4(position,1.0); vN = normalize(normalMatrix*normal); vV = normalize(-mv.xyz); vY = position.y; gl_Position = projectionMatrix*mv; }", fragmentShader: `varying vec3 vN, vV; varying float vY; ${DECL} void main(){ float e = 1.0-abs(dot(normalize(vN),normalize(vV))); float s = smoothstep(0.90,0.97,dot(reflect(-normalize(vV),normalize(vN)),normalize(vec3(-0.75,0.45,0.45)))); vec3 c = vec3(0.34,0.42,0.66)*pow(e,2.2)*0.55 + vec3(0.50,0.60,0.95)*s*0.16 + vec3(1.0,0.48,0.14)*uFlame*flick()*(0.13+0.38*pow(e,1.5)); gl_FragColor = vec4(c, clamp(0.06 + 0.45*pow(e,2.0) + s*0.12,0.0,1.0)); }` }), 0.45); glass.renderOrder = 4;
  // its frame: two bent tubes up the sides, a wire cage and the bail
  for (const s of [-1, 1]) put(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([[0.26 * s, 0.20, 0], [0.42 * s, 0.34, 0], [0.45 * s, 0.70, 0], [0.43 * s, 1.02, 0], [0.30 * s, 1.20, 0], [0.16 * s, 1.24, 0]].map((p) => new THREE.Vector3(...p))), 40, 0.034, 10), metal, 0);
  for (const y of [0.62, 0.80]) { const w = put(new THREE.TorusGeometry(0.262, 0.0075, 8, 60), metal, y); w.rotation.x = Math.PI / 2; }
  put(new THREE.TubeGeometry(new THREE.CatmullRomCurve3([[-0.43, 0.98, 0], [-0.46, 1.22, 0.05], [-0.27, 1.60, 0.10], [0, 1.72, 0.12], [0.27, 1.60, 0.10], [0.46, 1.22, 0.05], [0.43, 0.98, 0]].map((p) => new THREE.Vector3(...p))), 60, 0.013, 8), metal, 0);
  const fl = new THREE.Mesh(new THREE.PlaneGeometry(0.30, 0.46).translate(0, 0.21, 0), new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: U, vertexShader: "varying vec2 vU; void main(){ vU = uv; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }", fragmentShader: `varying vec2 vU; ${DECL} void main(){ float y = vU.y/max(0.25,uFlame), x = (vU.x-0.5)*2.0; x += 0.10*sin(uT*5.0 + y*5.0)*y + 0.05*sin(uT*13.0+y*9.0)*y; float w = 0.50*sqrt(max(0.0,sin(3.1416*pow(clamp(y,0.0,1.0),0.62))))*(1.0-0.35*y); float b = 1.0 - smoothstep(w*0.45, w+0.02, abs(x)); vec3 c = mix(vec3(1.5,0.60,0.12), vec3(2.3,1.65,0.80), smoothstep(0.85,0.1,y)*b); c = mix(c, vec3(0.30,0.42,1.2), smoothstep(0.13,0.0,y)*0.7); gl_FragColor = vec4(c*b*step(y,1.0)*smoothstep(0.0,0.12,uFlame),1.0); }` })); fl.position.set(0, 0.44, 0); fl.renderOrder = 5; L.add(fl);
  const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: dot, color: "#ff9a44", blending: THREE.AdditiveBlending, transparent: true, depthWrite: false, opacity: 0 })); halo.position.set(0, 0.68, 0.05); halo.renderOrder = 6; L.add(halo);
  const lamp = new THREE.PointLight("#ff9440", 0, 14, 1.7); lamp.position.set(0, 0.72, 0.30); L.add(lamp);
  const rim = new THREE.DirectionalLight("#ff9c60", 0), cool = new THREE.DirectionalLight("#7f98ff", 0.35), hemi = new THREE.HemisphereLight("#5a6cc0", "#161022", 0.35); rim.position.set(6, 7, -20); cool.position.set(-6, 8, 9); scene.add(rim, cool, hemi);

  // ---------- the camera ----------
  const R = rig({ camera, frameAbove, top: [0, 1.85, 0], foot: [0, -0.25, 1.1], aside: 0.2, highest: 0.24, tall: [0.0, 0.10], back: 1.16,
    KEYS: [[0, -0.45, 0.72, 3.3, 0, 0.72, 0, 0], [T.lit, -0.30, 0.76, 3.0, 0, 0.74, 0, 0], [2.1, 0.15, 1.00, 3.5, 0.05, 0.82, 0, 0], [3.7, 0.30, 1.65, 6.2, 0.05, 1.02, 0, 0.5], [5.6, 0.1, 2.15, 8.6, 0, 1.22, 0, 1], [16, -0.05, 2.2, 8.8, 0, 1.22, 0, 1], [60, -0.15, 2.25, 8.9, 0, 1.22, 0, 1]] });
  let stage = null;
  function update(t) {
    const s = stage ? 30 : t - T.lit, go = stage === "eve" ? 60 : stage ? 900 : s < 0.8 ? -1 : 14 + (s - 0.8) * 42 + Math.pow(s - 0.8, 2.3) * 16, f = stage ? 1 : smooth(0, 0.55, s) * (1 + 0.35 * Math.exp(-Math.max(0, s - 0.3) * 3));
    U.uT.value = t; U.uFlame.value = f; U.uGo.value = go; U.uFront.value = Math.max(0, go); U.uDawn.value = stage === "eve" ? 0.10 : stage ? 0.84 : mix(0.02, 0.84, smooth(2.0, 6.4, t)); U.uPx.value = R.px;
    R.place(t); const D = U.uDawn.value, k = 0.90 + 0.06 * Math.sin(t * 9) + 0.05 * Math.sin(t * 14.7 + 1);
    lamp.intensity = 7.5 * f * k; halo.material.opacity = 0.50 * f * k; const z = 2.5 + 0.8 * (f - 1); halo.scale.set(z, z, 1); fl.rotation.y = Math.atan2(camera.position.x, camera.position.z); rim.intensity = 2.6 * D; cool.intensity = mix(0.45, 0.30, D); hemi.intensity = mix(0.30, 0.75, D); hemi.color.set("#5a6cc0").lerp(new THREE.Color("#e0a0a0"), D * 0.6);
    rays.material.opacity = 0.20 * D * (0.9 + 0.1 * Math.sin(t * 0.7)); rays.scale.setScalar(mix(300, 620, D)); rays.material.rotation = t * 0.014;
  }
  return { scene, camera, update, resize: (w, h, pr) => R.size(w, h, pr), busy: 4.5, bloom: { strength: 0.32, radius: 0.64, threshold: 0.95 }, exposure: 1.06, setView: (v) => { R.view = v?.at ? v : null; stage = v?.stage ?? null; near.visible = !v?.noLantern; }, project: () => R.project(RUN.map((p) => [p.x, p.y + 1.4, p.z])) };
}
