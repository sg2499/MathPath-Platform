// Youth Day 2027 (12 January, Swami Vivekananda's birthday): land's end before
// dawn. A rock in the sea with a hall and its dome, lamps still burning; the
// sun breaks out of the water, a road of light runs over the waves, and the
// birds sleeping on the rock rise all at once. "Arise, awake."
//
// Stages: "eve" (the day before: stars, the first line of light) and "day".
// All drawn in code; the scene is a function of the time t.
import * as THREE from "three";
const { TAU, clamp, mix, smooth, hash, GLSL, softDot, rayTexture, points, swarm, BIRD, FLAP, rig } = await import(new URL(`./kit.js${new URL(import.meta.url).search}`, import.meta.url).href);

export const T = { break: 2.7, title: 4.7, line: 5.4, actions: 6.3 };
export const LOOK = { a: "#fffaf0", b: "#ffd48a", c: "#ff8f5a", glow: "#ffb070", veil: "58, 22, 58", shade: "40%" };

export function build({ renderer, light, frameAbove }) {
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(35, 1, 0.1, 3000);
  const sun = new THREE.Vector3(0, 0, -1), AZ = 0.108;
  const U = { uT: { value: 0 }, uDawn: { value: 0 }, uSun: { value: sun }, uUp: { value: 0 }, uPx: { value: 1 }, uFly: { value: -1 }, uLamp: { value: 1 } };
  const DECL = `uniform float uT, uDawn, uUp, uFly, uLamp; uniform vec3 uSun; ${GLSL}`;
  // the sky, used by the sky itself, by the sea and by the haze: one light for everything
  const SKY = `
  vec3 air(vec3 d){ float y = max(d.y, 0.0), s = clamp(dot(normalize(d), uSun), -1.0, 1.0); float side = 0.5 + 0.5*dot(normalize(vec3(d.x,0.0,d.z)+vec3(0.0,0.0,1e-4)), normalize(vec3(uSun.x,0.0,uSun.z)));
    vec3 nH = vec3(0.115,0.050,0.075), nM = vec3(0.020,0.030,0.095), nZ = vec3(0.0035,0.0075,0.034);
    vec3 dH = vec3(1.10,0.47,0.17), dM = vec3(0.62,0.27,0.29), dZ = vec3(0.075,0.125,0.300);
    vec3 H = mix(nH, dH, uDawn)*(0.30 + 0.80*side*side), M = mix(nM, dM, uDawn)*(0.55 + 0.50*side), Z = mix(nZ, dZ, uDawn);
    vec3 c = mix(H, M, smoothstep(0.0, mix(0.10,0.17,uDawn), y)); c = mix(c, mix(M,Z,0.72), smoothstep(0.10,0.30,y)); c = mix(c, Z, smoothstep(0.24,0.62,y));
    float a = acos(s); c += vec3(1.0,0.42,0.12)*exp(-a*5.2)*(0.10 + 0.62*uDawn) + vec3(1.0,0.62,0.28)*exp(-a*17.0)*(0.05 + 0.66*uDawn);
    return c; }`;
  const CLOUD = `
  vec2 cloud(vec3 d){ float y = max(d.y, 0.0); vec2 p = d.xz/(y + 0.075); p = p*vec2(0.42,1.15) + vec2(uT*0.006, 0.0); float n = fbm(p + 0.35*fbm(p*0.7 + 4.0)); float w = smoothstep(0.50, 0.80, n + 0.05*sin(p.y*0.8)); float lit = smoothstep(0.03,-0.10, fbm(p + vec2(uSun.x*0.6,-0.30)) - n); return vec2(w*smoothstep(0.015,0.075,y)*smoothstep(0.62,0.30,y), lit); }`;

  // ---------- the sky ----------
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(1500, 48, 32), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, uniforms: U,
    vertexShader: "varying vec3 vD; void main(){ vD = position; vec4 p = projectionMatrix * modelViewMatrix * vec4(position,1.0); gl_Position = p; }",
    fragmentShader: `varying vec3 vD; ${DECL} ${SKY} ${CLOUD}
      void main(){ vec3 d = normalize(vD); vec3 c = air(d); vec2 k = cloud(d); float s = clamp(dot(d,uSun),0.0,1.0), near = exp(-acos(s)*2.3);
        float az = atan(d.x,-d.z); vec2 g = vec2(az*62.0, asin(clamp(d.y,-1.0,1.0))*62.0); vec2 id = floor(g); float r = h21(id); vec2 q = fract(g) - 0.5 - (vec2(h21(id+3.1), h21(id+7.7)) - 0.5)*0.6;
        c += vec3(0.86,0.92,1.0)*smoothstep(0.915,1.0,r)*exp(-dot(q,q)*150.0)*(0.55+0.45*sin(uT*(1.0+4.0*h21(id+1.7))+r*40.0))*smoothstep(0.07,0.30,d.y)*1.2*(1.0-smoothstep(0.10,0.55,uDawn))*(1.0-k.x);
        vec3 body = mix(vec3(0.030,0.026,0.066), mix(vec3(0.36,0.20,0.33), vec3(0.80,0.34,0.26), near), uDawn), gold = mix(vec3(0.20,0.075,0.080), mix(vec3(0.98,0.42,0.30), vec3(1.55,0.80,0.36), near), uDawn);
        c = mix(c, mix(body, gold, k.y), k.x*(0.50 + 0.35*uDawn));
        // the sun: it comes up out of the sea
        float disc = smoothstep(0.99955, 0.99966, dot(d,uSun))*step(0.0,d.y); c = mix(c, vec3(4.4,2.5,1.05), disc);
        gl_FragColor = vec4(c,1.0); }`,
  })));
  const rays = new THREE.Sprite(new THREE.SpriteMaterial({ map: rayTexture(34), color: new THREE.Color("#ff9f56"), blending: THREE.AdditiveBlending, transparent: true, depthWrite: false, depthTest: true, opacity: 0 })); scene.add(rays);

  // ---------- the rock ----------
  const n3 = (x, y, z) => { const f = Math.floor, u = (v) => { v -= f(v); return v * v * (3 - 2 * v); }, H = (a, b, c) => hash(a * 1.7 + b * 57.3 + c * 113.1, 2), X = f(x), Y = f(y), Z = f(z), fx = u(x), fy = u(y), fz = u(z); const L = (c) => mix(mix(H(X, Y, c), H(X + 1, Y, c), fx), mix(H(X, Y + 1, c), H(X + 1, Y + 1, c), fx), fy); return mix(L(Z), L(Z + 1), fz); };
  const sunLit = new THREE.DirectionalLight("#ffb277", 0), front = new THREE.DirectionalLight("#8fa4e8", 0.5), hemi = new THREE.HemisphereLight("#7f8fd8", "#1c1420", 0.5); front.position.set(-30, 40, 90); scene.add(sunLit, front, hemi);
  const stone = new THREE.MeshStandardMaterial({ color: "#5d4a4a", roughness: 0.95, flatShading: true });
  const rock = (x, z, rx, ry, rz, s, top = 1) => {
    const g = new THREE.IcosahedronGeometry(1, light ? 12 : 22), p = g.attributes.position, v = new THREE.Vector3();
    for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i); const n = 0.62 * n3(v.x * 2.1 + s, v.y * 2.1, v.z * 2.1) + 0.30 * n3(v.x * 5 + s, v.y * 5, v.z * 5) + 0.14 * n3(v.x * 12 + s, v.y * 12, v.z * 12); const k = 0.62 + 0.62 * n; p.setXYZ(i, v.x * k * rx, Math.min(v.y * k, top * (0.62 + 0.03 * n)) * ry, v.z * k * rz); }
    g.computeVertexNormals(); const m = new THREE.Mesh(g, stone); m.position.set(x, 0, z); scene.add(m); return m;
  };
  rock(0, 0, 19, 8.2, 13, 3); rock(-32, -14, 9.5, 6.2, 7, 11, 2); rock(-22.5, 5, 3.6, 2.6, 3, 21, 2); rock(-39, -4, 2.8, 2.0, 2.4, 51, 2);
  const BASE = 5.0;

  // ---------- the hall and its dome ----------
  const wall = new THREE.MeshStandardMaterial({ color: "#c98f72", roughness: 0.78 }), dark = new THREE.MeshStandardMaterial({ color: "#8a5a52", roughness: 0.85 }), gilt = new THREE.MeshStandardMaterial({ color: "#ffc872", roughness: 0.3, metalness: 0.6, emissive: "#ff9a3a", emissiveIntensity: 0.25 });
  const hall = new THREE.Group(); hall.position.y = BASE; scene.add(hall);
  const box = (w, h, d, x, y, z, m = wall) => { const b = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m); b.position.set(x, y + h / 2, z); hall.add(b); return b; };
  // a temple tower: it curves in as it rises, ribbed all round, under a ridged stone ring and a gold pot
  const RIB = 24, tower = (r, h, x, y, z) => {
    const PR = [[1, 0], [1.03, 0.10], [1.02, 0.24], [0.97, 0.40], [0.88, 0.56], [0.75, 0.71], [0.59, 0.84], [0.43, 0.94], [0.36, 1]], seg = RIB * 6, pos = [], idx = [];
    PR.forEach(([a, b], k) => { for (let i = 0; i <= seg; i++) { const g = (i / seg) * TAU, w = r * a * (1 - 0.085 * Math.pow(Math.abs(Math.sin(g * RIB / 2)), 0.7) * (0.55 + 0.45 * a)) * (k % 2 ? 1.012 : 1); pos.push(Math.cos(g) * w, b * h, Math.sin(g) * w); if (k && i < seg) { const n = seg + 1, q = (k - 1) * n + i; idx.push(q, q + n, q + 1, q + 1, q + n, q + n + 1); } } });
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals(); const m = new THREE.Mesh(g, wall); m.position.set(x, y, z); hall.add(m);
    const add = (geo, mat, up) => { const o = new THREE.Mesh(geo, mat); o.position.set(x, y + up, z); hall.add(o); return o; };
    add(new THREE.CylinderGeometry(r * 0.30, r * 0.34, h * 0.05, 20), dark, h * 1.02); const ring = add(new THREE.SphereGeometry(r * 0.52, 30, 12), wall, h * 1.10); ring.scale.y = 0.30;
    add(new THREE.SphereGeometry(r * 0.20, 16, 12), gilt, h * 1.10 + r * 0.30); add(new THREE.CylinderGeometry(r * 0.13, r * 0.07, r * 0.12, 14), gilt, h * 1.10 + r * 0.52); add(new THREE.SphereGeometry(r * 0.09, 12, 10), gilt, h * 1.10 + r * 0.64); add(new THREE.ConeGeometry(r * 0.055, r * 0.42, 10), gilt, h * 1.10 + r * 0.90);
  };
  box(20, 0.55, 13, 0, 0, 0, dark); box(18.4, 0.5, 11.6, 0, 0.55, 0, dark); box(17, 0.4, 10.4, 0, 1.05, 0, dark);
  const F = 1.45;
  box(12.4, 3.5, 6.2, 0, F, -0.6, dark);                               // the room itself, in shade behind its pillars
  for (let i = 0; i < 9; i++) { const x = -6.8 + i * 1.7; for (const z of [3.3, -4.5]) { const c = new THREE.Mesh(new THREE.CylinderGeometry(0.21, 0.26, 3.1, 12), wall); c.position.set(x, F + 1.55, z); hall.add(c); box(0.66, 0.28, 0.66, x, F + 3.05, z); box(0.62, 0.22, 0.62, x, F, z); } }
  box(15.2, 0.42, 9.4, 0, F + 3.33, -0.6); box(15.9, 0.22, 10.1, 0, F + 3.75, -0.6, dark); box(14.2, 0.6, 8.4, 0, F + 3.97, -0.6);
  for (let i = 0; i < 21; i++) box(0.30, 0.46, 0.16, -6.8 + i * 0.68, F + 4.57, 3.5);
  for (const [x, z] of [[-6.2, 2.7], [6.2, 2.7], [-6.2, -3.8], [6.2, -3.8]]) { for (const [a, b] of [[-0.55, -0.55], [0.55, -0.55], [-0.55, 0.55], [0.55, 0.55]]) box(0.17, 1.2, 0.17, x + a, F + 4.57, z + b); box(1.7, 0.18, 1.7, x, F + 5.77, z, dark); tower(0.70, 1.75, x, F + 5.95, z); }
  { const d = new THREE.Mesh(new THREE.CylinderGeometry(2.95, 3.15, 1.7, 8), wall); d.position.set(0, F + 5.4, -0.6); hall.add(d); const e = new THREE.Mesh(new THREE.CylinderGeometry(3.3, 3.3, 0.26, 24), dark); e.position.set(0, F + 6.35, -0.6); hall.add(e); }
  tower(2.85, 6.3, 0, F + 6.45, -0.6);
  const TOPY = BASE + F + 6.45 + 6.3 * 1.1 + 3.2;

  // ---------- the sea ----------
  const sea = new THREE.Mesh(new THREE.PlaneGeometry(3000, 1700, 1, 1).rotateX(-Math.PI / 2).translate(0, 0, -600), new THREE.ShaderMaterial({ uniforms: U,
    vertexShader: "varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }",
    fragmentShader: `varying vec3 vP; ${DECL} ${SKY}
      float w(vec2 p){ return vn(p*vec2(0.22,0.50) + vec2(uT*0.10,uT*0.42)) + 0.55*vn(p*vec2(0.55,1.2) - vec2(uT*0.20,uT*0.62)) + 0.28*vn(p*vec2(1.5,3.1) + vec2(uT*0.35,-uT*0.9)) + 0.13*vn(p*vec2(3.9,7.5) - vec2(uT*0.6,uT*1.3)); }
      float sil(float x){ float r = 4.9*(1.0 - smoothstep(12.0,17.5,abs(x))) + 3.0*(1.0-smoothstep(4.0,8.5,abs(x+32.0))); r = max(r, 11.0*(1.0 - smoothstep(7.4,7.9,abs(x)))); r = max(r, (12.9 + 7.4*(1.0-sq(x/3.0)))*(1.0-smoothstep(2.8,3.0,abs(x)))); return r; }
      void main(){ vec3 V = cameraPosition - vP; float d = length(V); V /= d; vec2 p = vP.xz; float e = 0.05 + d*0.0035, h = w(p); vec2 g = vec2(w(p+vec2(e,0.0)) - h, w(p+vec2(0.0,e)) - h)/e; float far = smoothstep(20.0,320.0,d); g *= mix(0.23,0.035,far);
        vec3 N = normalize(vec3(-g.x,1.0,-g.y)), R = reflect(-V,N); R.y = abs(R.y) + 0.004; float f = 0.03 + 0.97*pow(1.0 - clamp(dot(V,N),0.0,1.0), 4.6);
        vec3 sky = air(R); float s = clamp(dot(R,uSun),0.0,1.0);
        // the road of light, from the sun to the shore
        vec3 flat_ = normalize(vec3(R.x*0.42 + uSun.x*0.58, R.y*0.55, R.z)); float gl = pow(clamp(dot(flat_, normalize(vec3(uSun.x,max(uSun.y,0.0)*0.55,uSun.z))),0.0,1.0), 420.0); sky += vec3(1.9,0.92,0.34)*gl*uUp*(0.45 + 1.5*smoothstep(1.05,1.45,h));
        // the rock and the hall stand upside down in it
        if(vP.z > 2.0 && R.z < 0.0){ float k = vP.z/-R.z, X = vP.x + R.x*k, Y = R.y*k; float o = 1.0 - smoothstep(sil(X)*0.88, sil(X)*1.04 + 0.1, Y); sky = mix(sky, mix(vec3(0.014,0.012,0.026), vec3(0.125,0.052,0.055), uDawn), o*0.90); }
        vec3 deep = mix(vec3(0.0025,0.007,0.020), vec3(0.018,0.050,0.085), uDawn); vec3 c = mix(deep, sky, f) + vec3(0.04,0.03,0.05)*uDawn*smoothstep(1.2,1.6,h)*0.5;
        // white water where it meets the stone
        float a = length((p - vec2(0.0,0.5))/vec2(16.9,11.6)), b = length((p - vec2(-32.0,-14.0))/vec2(8.6,6.4)); float edge = min(abs(a - 1.0 - 0.05*sin(uT*0.9 + h*3.0))*13.0, abs(b - 1.0 - 0.06*sin(uT*1.1 + h*3.0))*8.0); float foam = exp(-edge*0.9)*smoothstep(0.42,0.72,vn(p*1.7 + uT*0.25) + 0.25*h); c += foam*mix(vec3(0.05,0.055,0.09), vec3(0.62,0.44,0.40), uDawn)*0.75;
        c = mix(c, air(vec3(normalize(-V.xz).x, 0.004, normalize(-V.xz).y)), smoothstep(260.0,1250.0,d)*0.85);
        gl_FragColor = vec4(c,1.0); }` }));
  scene.add(sea);

  // ---------- lamps on the rock ----------
  const dot = softDot(), LAMPS = []; for (let i = 0; i < 8; i++) LAMPS.push([-5.95 + i * 1.7, BASE + F + 1.5, 2.6]); LAMPS.push([-9.4, BASE + 0.9, 5.7], [9.4, BASE + 0.9, 5.7]);
  points(scene, [["position", LAMPS.flat(), 3], ["s", LAMPS.map((_, i) => hash(i, 9)), 1]], { ...U, map: { value: dot } },
    "attribute float s; uniform float uPx, uT, uLamp; varying float vA; void main(){ vA = uLamp*(0.82 + 0.18*sin(uT*5.0*(0.7+s) + s*60.0)); vec4 mv = modelViewMatrix*vec4(position,1.0); gl_PointSize = max(2.5*uPx/-mv.z, 2.0); gl_Position = projectionMatrix*mv; }",
    "uniform sampler2D map; varying float vA; void main(){ float r = length(gl_PointCoord-0.5)*2.0; gl_FragColor = vec4(vec3(1.0,0.56,0.20)*(texture2D(map,gl_PointCoord).a*0.8 + smoothstep(0.24,0.08,r)*1.6)*vA, 1.0); }");
  const inner = new THREE.PointLight("#ff9c48", 0, 26, 1.7); inner.position.set(0, BASE + F + 2, 4.6); scene.add(inner);

  // ---------- fishing boats ----------
  const hull = (() => { const s = new THREE.Shape(); s.moveTo(-3.4, 1.0); s.quadraticCurveTo(-2.4, 0.1, 0, 0); s.quadraticCurveTo(2.6, 0.05, 3.8, 1.35); s.quadraticCurveTo(2.4, 0.62, 0, 0.6); s.quadraticCurveTo(-2.2, 0.62, -3.4, 1.0); return new THREE.ExtrudeGeometry(s, { depth: 1.1, bevelEnabled: false, curveSegments: 10 }).translate(0, -0.1, -0.55); })();
  const sail = (() => { const s = new THREE.Shape(); s.moveTo(-2.5, 1.0); s.quadraticCurveTo(-1.2, 4.2, 1.5, 7.6); s.quadraticCurveTo(2.3, 4.0, 2.2, 1.3); s.quadraticCurveTo(0, 0.8, -2.5, 1.0); return new THREE.ShapeGeometry(s, 12); })();
  const wood = new THREE.MeshBasicMaterial({ color: "#000" }), cloth = new THREE.MeshBasicMaterial({ color: "#000", side: THREE.DoubleSide }), boats = [];
  for (const [x, z, s, v] of [[34, -40, 1.1, -0.16], [-46, -52, 1.15, 0.2], [-62, -70, 1.3, 0.2], [52, -120, 1.5, -0.22]]) { const g = new THREE.Group(), m = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, 7.4, 6), wood); m.position.set(0.7, 4.1, 0); g.add(new THREE.Mesh(hull, wood), new THREE.Mesh(sail, cloth), m); g.scale.set(v > 0 ? s : -s, s, s); g.userData = { x, z, v }; scene.add(g); boats.push(g); }

  // ---------- the birds ----------
  const NB = light ? 90 : 170, per = []; for (let i = 0; i < NB; i++) per.push(hash(i, 21), hash(i, 22), hash(i, 23), hash(i, 24));
  swarm(scene, BIRD, NB, [["s", per, 4]], U,
    `attribute vec4 s; varying float vL; uniform float uT, uFly; ${FLAP}
      vec3 at(float a){ float w = (0.30 + 0.16*s.y)*(s.x > 0.5 ? 1.0 : -1.0), R = mix(4.0, 11.0 + 17.0*s.z, 1.0-exp(-a*0.42)), k = w*a*(1.0+0.9*exp(-a*0.5)) + s.w*6.2832; return vec3(cos(k)*R*1.25 + (s.y-0.5)*10.0 + 5.0*(1.0-exp(-a*0.3)), mix(5.6, 17.0 + 11.0*s.w*s.w + 4.0*s.x, 1.0-exp(-a*0.62)) + sin(a*0.7 + s.x*9.0)*1.1, sin(k)*R*0.62 - 2.0); }
      void main(){ float a = max(uFly - s.z*0.9, 0.0); vec3 c = at(a), v = at(a+0.05) - c; float go = step(0.001,a); vec3 p = flap(position, uT*(9.0+4.0*s.y) + s.x*40.0, mix(0.35 + 0.65*smoothstep(-0.4,0.5,sin(uT*0.9 + s.w*20.0)), 1.0, exp(-a*0.8)));
        vec3 q = c + turned(p*(0.78 + 0.35*s.y)*smoothstep(0.0,0.25,a), normalize(v + vec3(1e-4))); vL = s.x; gl_Position = go > 0.0 ? projectionMatrix*modelViewMatrix*vec4(q,1.0) : vec4(2.0,2.0,2.0,1.0); }`,
    `varying float vL; uniform float uDawn; void main(){ gl_FragColor = vec4(mix(vec3(0.02,0.015,0.03), mix(vec3(0.115,0.045,0.050), vec3(0.30,0.14,0.11), vL*vL), uDawn), 1.0); }`);

  // ---------- the camera ----------
  const R = rig({ camera, frameAbove, top: [0, TOPY + 0.6, 0], foot: [0, 0.3, 8], aside: 0.2, highest: 0.15, tall: [0.0, 0.14], back: 1.22,
    KEYS: [[0, 34, 1.7, 74, 6, 8.0, -20, 0], [1.6, 28, 2.0, 66, 9, 8.2, -14, 0], [T.break, 22, 2.5, 61, 11.5, 8.4, -8, 0], [3.6, 17, 3.4, 64, 9, 8.9, -4, 0.1], [5.9, 1.0, 5.6, 82, 0.6, 11.2, 0, 1], [16, 2.2, 6.0, 85, 0.6, 11.2, 0, 1], [60, 3.6, 6.2, 86, 0.6, 11.2, 0, 1]] });
  let stage = null; const c1 = new THREE.Color(), DAWN = new THREE.Color("#ff9a5c"), DUSK = new THREE.Color("#5b6cc0");

  function update(t) {
    const since = stage ? (stage === "day" ? 26 : -9) : t - T.break;
    const dawn = stage ? (stage === "day" ? 1 : 0.13) : t < T.break ? mix(0.16, 0.52, smooth(0.2, T.break, t)) : mix(0.52, 1, smooth(0, 3.2, since));
    const el = stage ? (stage === "day" ? 0.092 : -0.075) : since < 0 ? mix(-0.055, -0.018, clamp(t / T.break)) : -0.018 + 0.110 * (1 - Math.exp(-since * 0.52)) ;
    sun.set(Math.sin(AZ) * Math.cos(el), Math.sin(el), -Math.cos(AZ) * Math.cos(el));
    U.uT.value = t; U.uDawn.value = dawn; U.uUp.value = smooth(-0.012, 0.03, el); U.uFly.value = since > 0.12 ? since - 0.12 : -1; U.uLamp.value = 1 - 0.75 * smooth(0.55, 1, dawn); U.uPx.value = R.px;
    R.place(t);
    sunLit.position.copy(sun).multiplyScalar(200); sunLit.position.y = Math.max(sunLit.position.y, 6) + 30; sunLit.position.x += 60; sunLit.intensity = 3.4 * smooth(0.3, 1, dawn);
    front.intensity = mix(0.55, 0.95, dawn); front.color.copy(c1.copy(DUSK).lerp(DAWN, dawn)); hemi.intensity = mix(0.40, 1.15, dawn); hemi.color.copy(c1.set("#5a68b8").lerp(new THREE.Color("#ffb79a"), dawn)); hemi.groundColor.set("#120e1c").lerp(c1.set("#6a3a3c"), dawn);
    inner.intensity = 34 * U.uLamp.value;
    wood.color.setRGB(mix(0.012, 0.07, dawn), mix(0.012, 0.030, dawn), mix(0.026, 0.034, dawn)); cloth.color.setRGB(mix(0.018, 0.34, dawn), mix(0.018, 0.125, dawn), mix(0.040, 0.095, dawn));
    rays.position.copy(camera.position).addScaledVector(sun, 420); const burst = since > 0 ? Math.exp(-since * 1.1) : 0; rays.material.opacity = U.uUp.value * (0.17 + 0.42 * burst + 0.02 * Math.sin(t * 0.8)); const z = 330 + 120 * smooth(0, 2.5, since); rays.scale.set(z, z, 1); rays.material.rotation = t * 0.018;
    for (const g of boats) { g.position.set(g.userData.x + g.userData.v * t, 0.12 * Math.sin(t * 1.0 + g.userData.x), g.userData.z); g.rotation.z = 0.025 * Math.sin(t * 0.85 + g.userData.z); }
  }
  return { scene, camera, update, resize: (w, h, pr) => R.size(w, h, pr), busy: T.break + 1.6, bloom: { strength: 0.30, radius: 0.66, threshold: 0.95 }, exposure: 1.04, setView: (v) => { R.view = v?.at ? v : null; stage = v?.stage ?? null; }, project: () => R.project(LAMPS) };
}
