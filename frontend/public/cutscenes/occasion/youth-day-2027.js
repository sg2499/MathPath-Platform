// Youth Day 2027 (12 January, Swami Vivekananda's birthday): "Arise, awake."
// A short film in three shots, cut on the bars of its music (72 beats a minute):
//   the lamp      a flame burning on the wall before dawn, the temple still asleep
//   the corridor  between carved pillars towards the one arch where the light is coming
//   the sun       it breaks out of the sea on the full orchestra, and every bird goes up
// Stages for the still pictures: "eve" (the day before) and "day".
// All drawn in code; the scene is a function of the time t.
import * as THREE from "three";
const { TAU, clamp, mix, smooth, hash, GLSL, softDot, canvasTexture, points, swarm, FLAP, rig, mirrorOf, careful } = await import(new URL(`./kit.js${new URL(import.meta.url).search}`, import.meta.url).href);

const BAR = 10 / 3, CUT = BAR, SUN = 2 * BAR;
export const T = { break: SUN, title: SUN + BAR / 2, line: SUN + BAR / 2 + 0.9, actions: SUN + BAR };
export const LOOK = { a: "#fffaf0", b: "#ffd48a", c: "#ff8f5a", glow: "#ffb070", veil: "46, 16, 44", shade: "36%", film: true, fv: "34, 12, 42", fk: "0.88", fh: "52%", fy: "47%" };

export function build({ renderer, light: lean, frameAbove }) {
  const light = careful(renderer, lean);
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(35, 1, 0.08, 3000);
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const sun = new THREE.Vector3(0, 0, -1), AZ = 0.108;
  const U = { uT: { value: 0 }, uDawn: { value: 0 }, uSun: { value: sun }, uUp: { value: 0 }, uPx: { value: 1 }, uFly: { value: -1 }, uDash: { value: -1 }, uLamp: { value: 1 }, tCloud: { value: null }, tDense: { value: null }, uSharp: { value: 1 } };

  // ---------- the clouds: painted once, thick and thin, and how much of them lies between each part and the sun ----------
  const CW = light ? 1024 : 2048, CH = CW / 4, DW = Math.min(renderer.capabilities.maxTextureSize, light ? 3072 : 8192), DH = light ? 512 : 1280;
  const CLOUD_UV = "vec2 cloudUv(vec3 d){ return vec2(atan(d.x, -d.z)/3.6 + 0.5, clamp(d.y, 0.0, 0.82)/0.82); }";
  const clouds = new THREE.WebGLRenderTarget(CW, CH, { type: THREE.HalfFloatType, wrapS: THREE.MirroredRepeatWrapping, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false }), dense = new THREE.WebGLRenderTarget(DW, DH, { wrapS: THREE.MirroredRepeatWrapping, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter, depthBuffer: false });
  {
    const s = new THREE.Scene(), cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1), uFine = { value: 0 };
    s.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ depthTest: false, depthWrite: false, uniforms: { uFine }, vertexShader: "varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }",
      fragmentShader: `varying vec2 vUv; ${GLSL}
        float fb(vec2 p){ float a = 0.5, s = 0.0; for(int i = 0; i < 10; i++){ s += a*vn(p); p = mat2(1.6,1.2,-1.2,1.6)*p + 17.1; a *= 0.53; } return s; }
        vec2 plane(vec2 uv){ float az = (uv.x - 0.5)*3.6, y = uv.y*0.82, c = sqrt(max(1.0 - y*y, 0.0)); return vec2(sin(az), cos(az))*c/(y + 0.085); }
        float puff(vec2 p){ vec2 q = p*vec2(0.62, 0.92); vec2 w = vec2(fb(q*0.9 + 3.1), fb(q*0.9 + 9.4)); float n = fb(q*1.15 + 1.35*w); float cover = 0.44 + 0.10*sin(p.y*0.55 + 0.6) - 0.05*sin(p.x*0.8 + 1.0); return smoothstep(cover, cover + 0.23, n); }
        float veil(vec2 p){ vec2 w = vec2(fb(p*0.7 + 2.0), fb(p*0.7 + 8.0)); float mask = smoothstep(0.42, 0.66, fb(p*0.42 + 1.2*w)); float n = fb(p*vec2(2.6,3.4) + 1.6*w); return mask*smoothstep(0.44, 0.66, n)*0.80; }
        uniform float uFine; void main(){ vec2 p = plane(vUv); float d = puff(p), v = veil(p + 30.0); if(uFine > 0.5){ gl_FragColor = vec4(d, v, 0.0, 1.0); return; } vec2 L = normalize(vec2(0.108, 1.0)); float o = 0.0; for(int i = 1; i < 11; i++) o += puff(p + L*float(i)*0.075*(0.6 + 0.08*float(i))); gl_FragColor = vec4(d, exp(-o*0.42), v, 1.0); }` })));
    const was = renderer.getRenderTarget(); renderer.setRenderTarget(clouds); renderer.render(s, cam); uFine.value = 1; renderer.setRenderTarget(dense); renderer.render(s, cam); renderer.setRenderTarget(was); U.tCloud.value = clouds.texture; U.tDense.value = dense.texture;
  }

  const DECL = `uniform float uT, uDawn, uUp, uFly, uLamp; uniform vec3 uSun; uniform sampler2D tCloud, tDense; ${GLSL} ${CLOUD_UV}`;
  // the air: one light for the sky, the sea, the haze and the stone
  const AIR = `
  vec3 air(vec3 d){ float y = max(d.y, 0.0); float side = 0.5 + 0.5*dot(normalize(vec3(d.x, 0.0, d.z) + vec3(0.0,0.0,1e-4)), normalize(vec3(uSun.x, 0.0, uSun.z))); float a = acos(clamp(dot(normalize(d), uSun), -1.0, 1.0));
    vec3 nH = vec3(0.150,0.070,0.085), nM = vec3(0.022,0.036,0.115), nZ = vec3(0.0030,0.0075,0.036);
    vec3 dH = vec3(1.02,0.46,0.17), dM = vec3(0.33,0.25,0.40), dZ = vec3(0.026,0.105,0.345);
    vec3 H = mix(nH, dH, uDawn)*(0.16 + 0.95*side*side*side), M = mix(nM, dM, uDawn)*(0.42 + 0.62*side), Z = mix(nZ, dZ, uDawn);
    vec3 c = mix(H, M, smoothstep(0.0, mix(0.085,0.105,uDawn), y)); c = mix(c, mix(M,Z,0.78), smoothstep(0.07,0.21,y)); c = mix(c, Z, smoothstep(0.16,0.44,y));
    c += vec3(1.0,0.36,0.09)*exp(-a*6.5)*(0.10 + 0.16*uDawn) + vec3(1.0,0.58,0.22)*exp(-a*30.0)*(0.05 + 0.50*uDawn);
    return c; }`;
  const SKY = `
  vec3 heaven(vec3 d, float near){ vec3 c = air(d); vec2 cu = cloudUv(d) + vec2(uT*0.00045, 0.0); vec4 k = texture2D(tCloud, cu); k.rb = texture2D(tDense, cu).rg; float a = acos(clamp(dot(d, uSun), -1.0, 1.0)), low = smoothstep(0.004, 0.055, d.y), hot = exp(-a*1.55), rim = exp(-a*5.0);
    vec3 shade = mix(vec3(0.020,0.022,0.060), mix(vec3(0.190,0.170,0.330), vec3(0.42,0.17,0.21), hot), uDawn), gold = mix(vec3(0.17,0.075,0.105), mix(vec3(1.05,0.52,0.42), vec3(2.30,1.10,0.42), hot), uDawn);
    float lit = pow(k.g, 1.25)*(0.30 + 0.85*hot + 0.5*uDawn*(1.0 - k.r*0.5)); vec3 body = mix(shade, gold, clamp(lit, 0.0, 1.0)); body += gold*rim*(1.0 - k.r)*k.r*4.0*(0.25 + uDawn);
    c = mix(c, mix(gold, c, 0.45)*mix(0.7, 1.05, uDawn), k.b*low*(0.35 + 0.45*uDawn)*(1.0 - k.r)); c = mix(c, body, k.r*low*mix(0.80, 0.93, uDawn)); return c; }`;

  // ---------- the sky ----------
  const dome = new THREE.Mesh(new THREE.SphereGeometry(1500, 64, 40), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, uniforms: U, vertexShader: "varying vec3 vD; void main(){ vD = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }",
    fragmentShader: `varying vec3 vD; ${DECL} ${AIR} ${SKY}
      void main(){ vec3 d = normalize(vD); vec3 c = heaven(d, 0.0); float k = texture2D(tDense, cloudUv(d) + vec2(uT*0.00045, 0.0)).r;
        vec2 g = vec2(atan(d.x,-d.z), asin(clamp(d.y,-1.0,1.0)))*78.0, id = floor(g); float r = h21(id); vec2 q = fract(g) - 0.5 - (vec2(h21(id+3.1), h21(id+7.7)) - 0.5)*0.6;
        c += vec3(0.80,0.88,1.0)*smoothstep(0.90,1.0,r)*exp(-dot(q,q)*190.0)*(0.6+0.4*sin(uT*(1.0+3.0*h21(id+1.7))+r*40.0))*smoothstep(0.06,0.30,d.y)*1.7*(1.0-smoothstep(0.08,0.50,uDawn))*(1.0-k);
        float s = dot(d,uSun), disc = smoothstep(0.999545, 0.99962, s)*step(0.0005,d.y); c = mix(c, vec3(6.5,3.7,1.5), disc*(1.0 - k*0.35));
        gl_FragColor = vec4(c,1.0); }` })); scene.add(dome);

  // ---------- the stone: noise in the grain, courses of blocks, stains, damp, lamplight, and the sky's own light ----------
  const LAMPS = [], uLampAt = { value: [] }, uLampOn = { value: 1 }, amb = { up: { value: new THREE.Color() }, side: { value: new THREE.Color() }, down: { value: new THREE.Color() }, back: { value: new THREE.Color() } };
  const stone = (color, { rough = 0.86, course = 0, bump = 0.03, scale = 1, wet = 0, polish = 0, metal = 0, stain = 0.5, dir = 0, motif = 0, tile = 0, mottle = 0.62 } = {}) => {
    const m = new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal, side: dir === 2 ? THREE.DoubleSide : THREE.FrontSide });
    m.onBeforeCompile = (s) => {
      Object.assign(s.uniforms, { uLampAt, uLampOn, uAmbUp: amb.up, uAmbSide: amb.side, uAmbDown: amb.down, uAmbBack: amb.back, uT: U.uT });
      s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nattribute float ao; varying float vAo; varying vec3 vW, vWN;").replace("#include <begin_vertex>", `#include <begin_vertex>
        vAo = ao; { vec4 w4 = vec4(position, 1.0); vec3 wn = objectNormal;
        #ifdef USE_INSTANCING
          w4 = instanceMatrix*w4; wn = mat3(instanceMatrix)*wn;
        #endif
          vW = (modelMatrix*w4).xyz; vWN = normalize(mat3(modelMatrix)*wn); }`);
      s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
        varying float vAo; varying vec3 vW, vWN; uniform vec3 uLampAt[10]; uniform float uLampOn, uT; uniform vec3 uAmbUp, uAmbSide, uAmbDown, uAmbBack;
        float gFine = 0.0; float sq(float x){ return x*x; }
        float h31(vec3 p){ p = fract(p*vec3(0.1031,0.1030,0.0973)); p += dot(p, p.yxz + 33.33); return fract((p.x + p.y)*p.z); }
        float n3(vec3 p){ vec3 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f); return mix(mix(mix(h31(i),h31(i+vec3(1,0,0)),f.x),mix(h31(i+vec3(0,1,0)),h31(i+vec3(1,1,0)),f.x),f.y), mix(mix(h31(i+vec3(0,0,1)),h31(i+vec3(1,0,1)),f.x),mix(h31(i+vec3(0,1,1)),h31(i+vec3(1,1,1)),f.x),f.y), f.z); }
        float grain(vec3 p){ return 0.5*n3(p*3.1) + 0.27*n3(p*7.3 + 4.0) + 0.15*n3(p*17.0 + 9.0) + 0.08*n3(p*41.0) + (gFine > 0.0 ? gFine*(0.07*(n3(p*103.0) - 0.5) + 0.05*(n3(p*237.0) - 0.5)) : 0.0); }
        float carve(vec3 p, vec3 n){ float P = ${(motif || 1).toFixed(3)}; float u = (abs(n.x) > abs(n.z) ? p.z : p.x)/P, v = p.y/P; float px = max(fwidth(u), fwidth(v)); float row = floor(v); vec2 q = vec2(fract(u + 0.5*mod(row,2.0)) - 0.5, fract(v) - 0.5); float petal = smoothstep(0.46, 0.30, abs(q.x)*1.15 + abs(q.y)*0.95), eye = smoothstep(0.17,0.10,length(q)); float line = smoothstep(0.40,0.46,abs(q.y)); return (petal*0.8 - eye*0.9 + line*0.5)*smoothstep(0.42, 0.14, px)*step(abs(n.y), 0.72); }
        // the floor: square slabs, each with a lotus cut into it and a border line
        float tile(vec3 p, vec3 n){ float T = ${(tile || 1).toFixed(3)}; vec2 q = p.xz/T; float px = max(fwidth(q.x), fwidth(q.y)); q = fract(q) - 0.5; vec2 a = abs(q); float m = max(a.x, a.y), aa = 0.006 + px; float gap = smoothstep(0.488 - aa, 0.492, m), line = smoothstep(0.015 + aa, 0.006, abs(m - 0.425)); float r = length(q), an = atan(q.y, q.x); float pet = 0.17 + 0.15*pow(abs(cos(an*4.0)), 0.7), pet2 = 0.08 + 0.07*pow(abs(sin(an*4.0)), 0.7); float flower = smoothstep(0.013 + aa, 0.004, abs(r - pet)) + smoothstep(0.013 + aa, 0.004, abs(r - pet2)) + smoothstep(0.036 + aa, 0.028, r); return clamp(gap + 0.75*line + 0.75*flower, 0.0, 1.0)*smoothstep(0.16, 0.05, px)*step(0.6, n.y); }
        float joint(vec3 p, vec3 n){ ${tile ? "if(n.y > 0.6) return tile(p, n);" : ""} float C = ${course.toFixed(3)}; if(C <= 0.0) return 0.0; float r = floor(p.y/C), y = abs(fract(p.y/C) - 0.5), x = (abs(n.x) > abs(n.z) ? p.z : p.x)/(C*2.3) + r*0.5; float wob = 0.02*n3(p*5.0); return max(smoothstep(0.455 - wob, 0.492, y), smoothstep(0.480 - wob*0.5, 0.496, abs(fract(x) - 0.5)))*step(abs(n.y), 0.6); }`)
        .replace("#include <color_fragment>", `#include <color_fragment>
          vec3 sp = vW*${scale.toFixed(2)}; { vec3 fw = fwidth(sp); gFine = ${light ? "0.0" : "smoothstep(0.0060, 0.0016, max(fw.x, max(fw.y, fw.z)))"}; } float gr = grain(sp), big = n3(vW*0.35 + 2.0), jn = joint(vW, vWN); float streak = n3(vec3(vW.x*2.6, vW.y*0.22, vW.z*2.6))*n3(vec3(vW.x*7.0, vW.y*0.5, vW.z*7.0));
          diffuseColor.rgb *= (${(1 - mottle * 0.61).toFixed(3)} + ${mottle.toFixed(3)}*gr)*(0.93 + 0.14*big)*(1.0 - 0.55*jn); float cv = ${motif ? "carve(vW, vWN)" : "0.0"}; diffuseColor.rgb *= 1.0 + 0.30*cv; diffuseColor.rgb = mix(diffuseColor.rgb, diffuseColor.rgb*vec3(0.42,0.38,0.40), clamp((streak*2.4 - 0.35)*${stain.toFixed(2)}, 0.0, 0.75)*step(abs(vWN.y), 0.75));
          float damp = ${wet > 0 ? `smoothstep(${wet.toFixed(2)}, 0.2, vW.y + 0.7*n3(vW*0.8))` : "0.0"}; diffuseColor.rgb *= 1.0 - 0.62*damp;`)
        .replace("#include <roughnessmap_fragment>", `#include <roughnessmap_fragment>
          roughnessFactor = clamp(roughnessFactor*(0.80 + 0.42*gr) - 0.55*damp ${polish > 0 ? `- ${polish.toFixed(2)}*smoothstep(0.75, 0.35, n3(vW*vec3(1.1,1.0,0.8)))` : ""}, 0.08, 1.0);`)
        .replace("#include <normal_fragment_maps>", `#include <normal_fragment_maps>
          { float E = 0.006 + length(vViewPosition)*0.0006; vec3 n0 = normalize(vWN)*(gl_FrontFacing ? 1.0 : -1.0); float h0 = gr - 0.56*jn; vec3 gd = vec3(grain(sp + vec3(E,0,0)) - 0.56*joint(vW + vec3(E,0,0), vWN), grain(sp + vec3(0,E,0)) - 0.56*joint(vW + vec3(0,E,0), vWN), grain(sp + vec3(0,0,E)) - 0.56*joint(vW + vec3(0,0,E), vWN)) - h0; gd *= ${bump.toFixed(4)}/E*${light ? "0.7" : "1.0"};
            ${motif ? "gd += (vec3(carve(vW + vec3(E,0,0), vWN), carve(vW + vec3(0,E,0), vWN), carve(vW + vec3(0,0,E), vWN)) - cv)*0.030/E;" : ""} gd -= n0*dot(gd, n0); float L = length(gd); gd *= min(1.0, 1.1/max(L, 1e-4)); normal = normalize((viewMatrix*vec4(normalize(n0 - gd), 0.0)).xyz); }`)
        .replace("#include <lights_fragment_end>", `#include <lights_fragment_end>
          { vec3 wn = inverseTransformDirection(normal, viewMatrix); float up = wn.y; vec3 a = mix(uAmbSide, uAmbUp, clamp(up,0.0,1.0)); a = mix(a, uAmbDown, clamp(-up,0.0,1.0)); a += uAmbBack*sq(clamp(-wn.z*0.8 + 0.2, 0.0, 1.0)); float o = vAo*mix(0.72, 1.0, gr);
            reflectedLight.indirectDiffuse += a*o*diffuseColor.rgb;
            float vFoot = 1.0; vec3 lamp = vec3(0.0), bounce = vec3(0.0); vec3 V = normalize(cameraPosition - vW); for(int i = 0; i < 10; i++){ vec3 L = uLampAt[i] - vW; float d2 = dot(L,L); L *= inversesqrt(d2); float f = 0.86 + 0.14*sin(uT*(7.0 + float(i)*0.7) + float(i)*2.4); float k = f*max(dot(wn, L)*0.8 + 0.2, 0.0)/(0.16 + d2); if(i > 7){ float r = length(L.xz*sqrt(d2) - vec2(0.0, 0.10)), under = smoothstep(0.075, 0.110, uLampAt[i].y - vW.y); k *= 1.0 - under*(1.0 - smoothstep(0.10, 0.40, r))*0.97; if(vWN.y > 0.6) vFoot *= 1.0 - 0.80*under*(1.0 - smoothstep(0.045, 0.150, r)); bounce += vec3(1.0,0.50,0.22)*f*0.55*smoothstep(0.30, 0.10, r)*step(0.0, 0.40 - r)*clamp(0.42 - 0.62*wn.y, 0.0, 1.0)*step(vW.y, uLampAt[i].y - 0.06); } lamp += vec3(1.0,0.56,0.26)*k; reflectedLight.directSpecular += vec3(1.0,0.60,0.30)*f*uLampOn*0.35*pow(max(dot(wn, normalize(L + V)), 0.0), mix(90.0, 8.0, roughnessFactor))*(1.05 - roughnessFactor)/(0.4 + d2)*1.4; }
            reflectedLight.directDiffuse += bounce*uLampOn*diffuseColor.rgb; reflectedLight.directDiffuse += lamp*uLampOn*0.46*diffuseColor.rgb*mix(0.55,1.0,vAo); reflectedLight.indirectDiffuse *= vFoot; reflectedLight.directDiffuse *= vFoot; reflectedLight.directSpecular *= vFoot; }`);
    };
    m.customProgramCacheKey = () => `youth:${course}:${bump}:${scale}:${wet}:${polish}:${stain}:${motif}:${tile}:${dir}:${mottle}`;
    return m;
  };
  const SAND = stone("#c98a62", { course: 0.52, bump: 0.006, mottle: 0.42, stain: 0.30 }), CARVED = stone("#d9ab86", { mottle: 0.24, bump: 0.008, stain: 0.12, scale: 1.7 }), LACE = stone("#d9ab86", { mottle: 0.24, bump: 0.008, stain: 0.12, scale: 1.7, motif: 0.155 }), TOWER = stone("#d49c72", { bump: 0.018, stain: 0.36, scale: 1.3, motif: 0.36 }), DARK = stone("#7d4f42", { course: 0.42, bump: 0.022 }), FLOOR = stone("#a87a62", { rough: 0.52, polish: 0.12, bump: 0.005, stain: 0, tile: 0.80 }), LEDGE = stone("#cf9068", { rough: 0.62, bump: 0.008, stain: 0.2, tile: 0.45, motif: 0.15 }), ROCK = stone("#75604f", { bump: 0.085, scale: 1.5, wet: 2.2, stain: 0.35, rough: 0.92 }), BRASS = stone("#e0a04a", { rough: 0.34, metal: 0.85, bump: 0.006, stain: 0.15, scale: 3 }), CLAY = stone("#c96a40", { rough: 0.58, bump: 0.0010, stain: 0.05, scale: 9, dir: 2 });

  const temple = new THREE.Group(); scene.add(temple);
  const ready = (g, ao = 1) => { if (!g.attributes.ao) { const n = g.attributes.position.count, a = new Float32Array(n); for (let i = 0; i < n; i++) a[i] = typeof ao === "function" ? ao(g.attributes.position.getX(i), g.attributes.position.getY(i), g.attributes.position.getZ(i)) : ao; g.setAttribute("ao", new THREE.BufferAttribute(a, 1)); } return g; };
  const put = (g, m, x = 0, y = 0, z = 0, { ao = 1, cast = true, ry = 0, s = 1 } = {}) => { const o = new THREE.Mesh(ready(g, ao), m); o.position.set(x, y, z); o.rotation.y = ry; if (s !== 1) o.scale.setScalar(s); o.castShadow = cast; o.receiveShadow = true; temple.add(o); return o; };
  const many = (g, m, at, { ao = 1, cast = true } = {}) => { const o = new THREE.InstancedMesh(ready(g, ao), m, at.length), M = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), S = new THREE.Vector3(); at.forEach(([x, y, z, ry = 0, s = 1, sy = s], i) => o.setMatrixAt(i, M.compose(new THREE.Vector3(x, y, z), q.setFromEuler(e.set(0, ry, 0)), S.set(s, sy, s)))); o.castShadow = cast; o.receiveShadow = true; o.frustumCulled = false; temple.add(o); return o; };
  const box = (w, h, d) => new THREE.BoxGeometry(w, h, d).translate(0, h / 2, 0);
  const crease = (g0, deg = 38) => { const g = g0.index ? g0.toNonIndexed() : g0, p = g.attributes.position, n = p.count, fn = new Float32Array(n), key = new Map(), N = new Float32Array(n * 3), A = new THREE.Vector3(), Q = new THREE.Vector3(), C = new THREE.Vector3(), lim = Math.cos(deg * Math.PI / 180), F = []; for (let i = 0; i < n; i += 3) { A.fromBufferAttribute(p, i); Q.fromBufferAttribute(p, i + 1).sub(A); C.fromBufferAttribute(p, i + 2).sub(A); const f = Q.clone().cross(C), a = f.length(); f.divideScalar(a || 1); F.push([f.x, f.y, f.z, a]); for (let j = 0; j < 3; j++) { const k = `${Math.round(p.getX(i + j) * 2e4)},${Math.round(p.getY(i + j) * 2e4)},${Math.round(p.getZ(i + j) * 2e4)}`; if (!key.has(k)) key.set(k, []); key.get(k).push(i + j); } } void fn;
    for (const at of key.values()) for (const v of at) { const f = F[(v / 3) | 0]; let x = 0, y = 0, z = 0; for (const w of at) { const o = F[(w / 3) | 0]; if (o[0] * f[0] + o[1] * f[1] + o[2] * f[2] >= lim) { x += o[0] * o[3]; y += o[1] * o[3]; z += o[2] * o[3]; } } const l = Math.hypot(x, y, z) || 1; N[v * 3] = x / l; N[v * 3 + 1] = y / l; N[v * 3 + 2] = z / l; } g.setAttribute("normal", new THREE.BufferAttribute(N, 3)); return g; };
  // a third number on a point rounds the way to it: out by that much in the middle
  const rounded = (P, n = light ? 4 : 9) => P.flatMap(([r, y, b], i) => { if (!b || !i) return [[r, y]]; const [r0, y0] = P[i - 1]; return Array.from({ length: n }, (_, j) => { const k = (j + 1) / n, h = 4 * k * (1 - k) * b, dr = r - r0, dy = y - y0, l = Math.hypot(dr, dy) || 1; return [mix(r0, r, k) + (dy / l) * h, mix(y0, y, k) - (dr / l) * h]; }); });
  const turnedShape = (P0, seg, flute, sharp = 38) => { const P = rounded(P0); const g = new THREE.LatheGeometry(P.map(([r, y]) => new THREE.Vector2(r, y)), seg); if (flute) { const p = g.attributes.position; for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), k = flute(Math.atan2(z, x), y); p.setX(i, x * k); p.setZ(i, z * k); } } return crease(g, sharp); };

  // ---------- the rock ----------
  const B = 5.0, noise = (x, y, z) => { const f = Math.floor, u = (v) => { v -= f(v); return v * v * (3 - 2 * v); }, H = (a, b, c) => hash(a * 1.7 + b * 57.3 + c * 113.1, 2), X = f(x), Y = f(y), Z = f(z), fx = u(x), fy = u(y), fz = u(z); const L = (c) => mix(mix(H(X, Y, c), H(X + 1, Y, c), fx), mix(H(X, Y + 1, c), H(X + 1, Y + 1, c), fx), fy); return mix(L(Z), L(Z + 1), fz); };
  const ridge = (x, y, z) => 1 - Math.abs(2 * noise(x, y, z) - 1);
  const rock = (x, z, rx, ry, rz, s, top = 1) => {
    const big = rx > 8, g = new THREE.SphereGeometry(1, (light ? 90 : 300) >> (big ? 0 : 1), (light ? 50 : 150) >> (big ? 0 : 1)), p = g.attributes.position, v = new THREE.Vector3(), a = new Float32Array(p.count);
    for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i); const X = v.x * rx / 5 + s, Y = v.y * ry / 5, Z = v.z * rz / 5, l1 = noise(X * 0.9, Y * 0.7, Z * 0.9), l2 = noise(X * 2.1 + 7, Y * 1.7, Z * 2.1), l3 = noise(X * 4.9 + 3, Y * 4.4, Z * 4.9), l4 = noise(X * 11, Y * 13, Z * 11), crack = Math.pow(ridge(X * 1.35 + 0.6 * l2 + 31, Y * 0.8, Z * 1.35), 9), k = 0.80 + 0.20 * l1 + 0.13 * l2 + 0.055 * l3 + 0.016 * l4 - 0.085 * crack, h = Math.min(v.y * k, top * (0.62 + 0.03 * l2 + 0.012 * l3)); p.setXYZ(i, v.x * k * rx, h * ry, v.z * k * rz); a[i] = clamp((0.45 + 0.35 * l2 + 0.35 * l3) * (1 - 0.6 * crack), 0.36, 1); }
    g.setAttribute("ao", new THREE.BufferAttribute(a, 1)); g.computeVertexNormals(); const m = new THREE.Mesh(g, ROCK); m.position.set(x, 0, z); m.castShadow = m.receiveShadow = true; scene.add(m); return m;
  };
  rock(0, -1, 23, 8.1, 17, 3); rock(-37, -16, 10.5, 7.0, 8, 11, 2); rock(-26.5, 6, 4.2, 2.9, 3.4, 21, 2); rock(-45, -5, 3.0, 2.2, 2.6, 51, 2); rock(27.5, 5, 4.4, 2.6, 3.4, 71, 2);

  // ---------- the temple ----------
  const F = B + 1.5, PH = 3.5, ROOF = F + PH + 1.05;                    // floor of the hall, height of a pillar, top of the roof slab
  // plinth: three mouldings, a frieze of small niches, steps in front
  put(box(23.4, 0.45, 18.4), DARK, 0, B - 0.05, -1.2, { ao: 0.9 }); put(box(22.6, 0.30, 17.6), SAND, 0, B + 0.40, -1.2); put(box(21.8, 0.55, 16.8), DARK, 0, B + 0.70, -1.2, { ao: 0.75 }); put(box(22.4, 0.25, 17.4), SAND, 0, B + 1.25, -1.2); put(new THREE.BoxGeometry(22.0, 0.06, 17.0).translate(0, 0, 0), FLOOR, 0, F + 0.0, -1.2, { cast: false });
  { const at = []; for (let i = 0; i < 27; i++) at.push([-10.4 + i * 0.8, B + 0.72, 7.24]); many(new THREE.BoxGeometry(0.42, 0.40, 0.12).translate(0, 0.26, 0), CARVED, at); }
  for (let i = 0; i < 5; i++) put(box(5.2, 0.30, 0.50), SAND, 0, B - 0.05 + i * 0.30, 9.6 - i * 0.48, { ao: 0.95 });
  // pillars: a square foot, rings, a fluted shaft, a pot, a wide bracket
  const PIL = [[0.40, 0.42], [0.43, 0.44], [0.43, 0.56, 0.035], [0.35, 0.60], [0.35, 0.63], [0.39, 0.64], [0.39, 0.74, 0.028], [0.31, 0.77], [0.31, 0.82], [0.29, 0.86], [0.285, 1.10], [0.275, 1.90], [0.30, 1.91], [0.30, 1.95], [0.325, 1.96], [0.325, 2.05, 0.022], [0.29, 2.07], [0.29, 2.11], [0.265, 2.13], [0.26, 2.50], [0.29, 2.51], [0.29, 2.55], [0.315, 2.56], [0.315, 2.64, 0.02], [0.26, 2.67], [0.26, 2.72], [0.27, 3.08, 0.115], [0.27, 3.12], [0.30, 3.13], [0.43, 3.25, -0.03], [0.43, 3.29], [0, 3.29]];
  const shaft = turnedShape(PIL, light ? 48 : 128, (a, y) => (y > 0.87 && y < 1.895) || (y > 2.135 && y < 2.495) ? 1 - 0.085 * (1 - Math.pow(Math.abs(Math.cos(a * 8)), 0.55)) : y > 2.74 && y < 3.07 ? 1 - 0.085 * (1 - Math.pow(Math.abs(Math.cos(a * 12)), 0.6)) : 1, 30);
  const P = [], XO = 9.6, XI = 7.0, ZF = 6.0, ZB = -8.4, NZ = 7, NX = 8;
  for (let i = 0; i <= NZ; i++) { const z = mix(ZF, ZB, i / NZ); P.push([XO, F, z], [-XO, F, z]); if (i) P.push([XI, F, z], [-XI, F, z]); }
  for (let i = 1; i < NX; i++) { const x = mix(-XO, XO, i / NX); P.push([x, F, ZF], [x, F, ZB]); }
  many(shaft, CARVED, P, { ao: (x, y) => 0.55 + 0.45 * smooth(0, 0.9, y) * smooth(3.3, 2.5, y) + 0.1 }); many(box(0.86, 0.42, 0.86), LACE, P); many(box(1.02, 0.12, 1.02), DARK, P); many(new THREE.BoxGeometry(0.98, 0.20, 0.98).translate(0, 3.36, 0), CARVED, P);
  // cusped arches between them
  const cusp = (w, h) => { const s = new THREE.Shape(), R = w / 2 - 0.36, C = 7, H = h - 0.26, pt = (k) => { const a = Math.PI * k; return [Math.cos(a) * R, Math.sin(a) * H * (1 + 0.16 * Math.pow(Math.sin(a), 8))]; }; s.moveTo(-w / 2, 0); s.lineTo(-w / 2, h); s.lineTo(w / 2, h); s.lineTo(w / 2, 0); s.lineTo(R, 0); let [px, py] = pt(0); for (let i = 1; i <= C; i++) { const [x, y] = i === C ? [-R, 0] : pt(i / C), mx = (px + x) / 2, my = (py + y) / 2, l = Math.hypot(mx, my + 0.2) || 1; s.quadraticCurveTo(mx + (mx / l) * 0.19, my + ((my + 0.2) / l) * 0.19, x, y); [px, py] = [x, y]; } s.closePath(); const g = new THREE.ExtrudeGeometry(s, { depth: 0.34, bevelEnabled: true, bevelSize: 0.035, bevelThickness: 0.04, bevelSegments: 2, curveSegments: 8 }); g.translate(0, 0, -0.17); return g; };
  const dz = (ZF - ZB) / NZ, dx = (2 * XO) / NX, AH = 1.5, AY = F + PH - AH + 0.02;
  { const side = [], front = [], cross = []; for (let i = 0; i < NZ; i++) { const z = ZF - (i + 0.5) * dz; side.push([XO, AY, z, Math.PI / 2], [-XO, AY, z, Math.PI / 2]); if (i) side.push([XI, AY, z, Math.PI / 2], [-XI, AY, z, Math.PI / 2]); } for (let i = 0; i < NX; i++) { const x = -XO + (i + 0.5) * dx; front.push([x, AY, ZF], [x, AY, ZB]); }
    many(cusp(dz, AH), LACE, side, { ao: 0.8 }); many(cusp(dx, AH), LACE, front, { ao: 0.8 }); void cross; }
  // the hall inside, shut and dark, with its doors; the ceiling over the corridors
  put(box(12.2, PH, 11.0), SAND, 0, F, -1.6, { ao: (x, y) => 0.42 + 0.3 * smooth(3.4, 1.4, y) }); put(box(20.2, 0.30, 15.4), DARK, 0, F + PH + 0.0, -1.2, { ao: 0.42 });
  { const at = []; for (let i = 0; i < NZ * 2; i++) at.push([(XO + XI) / 2, F + PH - 0.16, ZF - 0.5 - i * dz / 2]); many(new THREE.BoxGeometry(2.4, 0.18, 0.24), DARK, at, { ao: 0.5, cast: false }); }
  // eaves, cornice, a row of small leaves, the parapet with its little shrines
  put(new THREE.CylinderGeometry(1, 1.085, 0.30, 4, 1).rotateY(Math.PI / 4).scale(15.6, 1, 12.0), SAND, 0, F + PH + 0.42, -1.2, { ao: 0.9 }); put(box(21.2, 0.24, 16.2), DARK, 0, F + PH + 0.56, -1.2, { ao: 0.8 }); put(box(20.4, 0.30, 15.4), SAND, 0, F + PH + 0.78, -1.2);
  { const leaf = new THREE.Shape(); leaf.moveTo(-0.17, 0); leaf.quadraticCurveTo(-0.22, 0.24, 0, 0.44); leaf.quadraticCurveTo(0.22, 0.24, 0.17, 0); const g = new THREE.ExtrudeGeometry(leaf, { depth: 0.12, bevelEnabled: true, bevelSize: 0.02, bevelThickness: 0.02, bevelSegments: 1, curveSegments: 5 }).translate(0, 0, -0.06), at = []; for (let i = 0; i < 51; i++) { const x = -10.0 + i * 0.4; at.push([x, ROOF, 6.4], [x, ROOF, -8.8]); } for (let i = 0; i < 38; i++) { const z = -8.6 + i * 0.4; at.push([10.0, ROOF, z, Math.PI / 2], [-10.0, ROOF, z, Math.PI / 2]); } many(g, CARVED, at, { ao: (x, y) => 0.65 + 0.35 * smooth(0, 0.35, y) }); }

  // the towers. Square in plan with stepped faces, curving in as they rise, laid in course upon course, small arched niches on every face
  const spire = (r, h, courses) => {
    const plan = [], N = light ? 10 : 16; for (let f = 0; f < 4; f++) for (let i = 0; i < N * 2; i++) { const k = i / (N * 2) * 2 - 1, a = Math.abs(k), step = a < 0.26 ? 1.16 : a < 0.52 ? 1.09 : a < 0.78 ? 1.0 : 0.91, w = f * Math.PI / 2, x = k * 0.92, y = step; plan.push([Math.cos(w) * y - Math.sin(w) * x, Math.sin(w) * y + Math.cos(w) * x, a]); }
    const L = plan.length, sub = light ? 4 : 6, rows = courses * sub, pos = [], ao = [], idx = [];
    for (let j = 0; j <= rows; j++) { const v = j / rows, c = v * courses, u = c - Math.floor(c), cr = Math.floor(c), body = Math.pow(1 - Math.pow(v, 2.35), 0.62) * 0.70 + 0.30 * (1 - v * 0.55), lip = u < 0.12 ? 0.955 : u < 0.70 ? 1.0 + 0.035 * Math.sin((u - 0.12) / 0.58 * Math.PI) : u < 0.84 ? 1.055 : 0.975;
      for (let i = 0; i <= L; i++) { const [x, z, a] = plan[i % L]; const niche = a < 0.24 ? 0.05 * smooth(0.24, 0.10, a) * Math.sin(clamp((u - 0.1) / 0.6) * Math.PI) * (cr % 2 ? 1 : 0.35) : a > 0.8 ? 0.03 * Math.sin(u * TAU) : 0, k = r * body * (lip + niche); pos.push(x * k, v * h, z * k); ao.push(clamp((u < 0.12 || u > 0.86 ? 0.42 : 0.92) * (a > 0.24 && a < 0.30 || a > 0.50 && a < 0.56 || a > 0.76 && a < 0.82 ? 0.58 : 1), 0.3, 1)); if (j && i < L) { const n = L + 1, q = (j - 1) * n + i; idx.push(q, q + n, q + 1, q + 1, q + n, q + n + 1); } } }
    const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute("ao", new THREE.Float32BufferAttribute(ao, 1)); g.setIndex(idx); const flat = g.toNonIndexed(); flat.computeVertexNormals(); g.computeVertexNormals(); { const a = g.attributes.normal, b = new Float32Array(flat.attributes.position.count * 3), fl = flat.attributes.normal; for (let i = 0; i < b.length / 3; i++) { const q = idx[i]; const nx = fl.getX(i) * 0.65 + a.getX(q) * 0.35, ny = fl.getY(i) * 0.65 + a.getY(q) * 0.35, nz = fl.getZ(i) * 0.65 + a.getZ(q) * 0.35, l = Math.hypot(nx, ny, nz) || 1; b[i * 3] = nx / l; b[i * 3 + 1] = ny / l; b[i * 3 + 2] = nz / l; } flat.setAttribute("normal", new THREE.BufferAttribute(b, 3)); }
    return flat;
  };
  const crown = (r) => turnedShape([[0.30, 0], [0.30, 0.14], [0.44, 0.17], [0.62, 0.27], [0.66, 0.37], [0.60, 0.47], [0.42, 0.56], [0.28, 0.58], [0.30, 0.64], [0.38, 0.69], [0.34, 0.75], [0.16, 0.79], [0, 0.80]].map(([a, b]) => [a * r, b * r]), light ? 64 : 128, (a, y) => y > 0.16 * r && y < 0.57 * r ? 1 - 0.13 * Math.pow(Math.abs(Math.sin(a * 16)), 1.4) : 1);
  const pot = (r) => turnedShape([[0.02, 0], [0.13, 0.02], [0.10, 0.07], [0.20, 0.14], [0.24, 0.24], [0.20, 0.34], [0.08, 0.40], [0.13, 0.45], [0.10, 0.49], [0.05, 0.53], [0.075, 0.60], [0.03, 0.70], [0.012, 0.95], [0, 0.96]].map(([a, b]) => [a * r, b * r]), 28);
  const TB = ROOF + 0.9, tower = (x, z, r, h, c, y = TB) => { put(spire(r, h, c), TOWER, x, y, z); put(crown(r), CARVED, x, y + h - 0.03 * r, z, { ao: 0.9 }); put(pot(r * 1.25), BRASS, x, y + h + 0.74 * r, z); return y + h + 1.9 * r; };
  put(box(9.6, 0.5, 9.6), DARK, 0, ROOF - 0.05, -1.6, { ao: 0.8 }); put(box(9.0, 0.5, 9.0), SAND, 0, ROOF + 0.42, -1.6);
  const TOPY = tower(0, -1.6, 2.75, 10.2, 22);
  for (const [a, b] of [[0, 1], [0, -1], [1, 0], [-1, 0]]) { tower(a * 2.55, -1.6 + b * 2.55, 1.72, 6.3, 16); tower(a * 3.75, -1.6 + b * 3.75, 1.05, 3.6, 11); }
  for (const [a, b] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) { tower(a * 2.75, -1.6 + b * 2.75, 1.12, 4.3, 12); tower(a * 8.7, b > 0 ? 5.1 : -7.5, 0.86, 2.5, 9, ROOF + 0.1); }
  const pennant = new THREE.Mesh(new THREE.PlaneGeometry(2.6, 0.95, 22, 4).translate(1.3, 0, 0), new THREE.ShaderMaterial({ side: THREE.DoubleSide, uniforms: U, vertexShader: "uniform float uT; varying float vS, vX; void main(){ vec3 p = position; float x = p.x/2.6; p.y *= 1.0 - x*0.92; float w = sin(p.x*3.1 - uT*6.2)*0.20*x + sin(p.x*6.3 - uT*9.7)*0.06*x; p.z += w; p.y -= 0.18*x*x; vS = cos(p.x*3.1 - uT*6.2); vX = x; gl_Position = projectionMatrix*modelViewMatrix*vec4(p,1.0); }", fragmentShader: "uniform float uDawn; varying float vS, vX; void main(){ gl_FragColor = vec4(mix(vec3(0.05,0.018,0.012), vec3(1.05,0.33,0.05), uDawn)*(0.72 + 0.34*vS), 1.0); }" })); pennant.position.set(0.05, TOPY + 0.75, -1.6); scene.add(pennant);
  put(new THREE.CylinderGeometry(0.035, 0.05, 2.2, 6), BRASS, 0, TOPY + 0.2, -1.6);

  // ---------- lamps: brass ones on chains in the arches, a clay one on the wall ----------
  const XC = (XO + XI) / 2, hang = []; for (let i = 0; i < 4; i++) hang.push([XC, F + 2.42, ZF - dz * (0.5 + i * 2)]); for (const i of [0, 2, 5, 7]) hang.push([-XO + (i + 0.5) * dx, F + 2.25, ZF - 0.15]);
  many(turnedShape([[0, 0], [0.05, 0.02], [0.17, 0.10], [0.21, 0.19], [0.19, 0.20], [0.06, 0.15], [0.026, 0.20], [0.020, 0.225], [0, 0.23]], 24), BRASS, hang.map(([x, y, z]) => [x, y - 0.2, z])); many(new THREE.CylinderGeometry(0.010, 0.010, 1.15, 5).translate(0, 0.72, 0), BRASS, hang, { cast: false });
  const WALLX = 10.55, DZ = 7.05, DIYA = [[WALLX - 0.10, F + 0.30, DZ - 0.25], [WALLX - 0.62, F + 0.30, DZ - 1.55], [WALLX - 0.20, F + 0.30, DZ - 2.75], [WALLX - 0.5, F + 0.30, DZ - 4.3]];
  put(box(1.35, 0.30, 15.2), LEDGE, WALLX - 0.35, F, -0.35);
  many(turnedShape([[0, 0], [0.052, 0], [0.056, 0.006, 0.002], [0.120, 0.066, 0.017], [0.124, 0.070], [0.126, 0.078, 0.003], [0.122, 0.085, 0.002], [0.114, 0.083, 0.001], [0.060, 0.030, -0.014], [0, 0.026]], light ? 72 : 200, (a, y) => 1 + 0.17 * Math.pow(Math.max(0, Math.cos(a - Math.PI / 2)), 7) * smooth(0.02, 0.08, y) + 0.022 * smooth(0.026, 0.034, y) * smooth(0.058, 0.050, y) * Math.abs(Math.sin(a * 16)), 50), CLAY, DIYA.map(([x, y, z]) => [x, y, z])); many(new THREE.CircleGeometry(0.103, 40).rotateX(-Math.PI / 2).translate(0, 0.062, 0), stone("#5a2f10", { rough: 0.12, bump: 0, stain: 0 }), DIYA, { cast: false });
  const WICK = DIYA.map(([x, y, z]) => [x, y + 0.088, z + 0.100]); many(new THREE.CylinderGeometry(0.008, 0.010, 0.05, 6), new THREE.MeshBasicMaterial({ color: "#2a1206" }), WICK.map(([x, y, z]) => [x, y - 0.01, z]), { cast: false });
  { const pet = new THREE.SphereGeometry(1, 7, 5).scale(0.21, 0.11, 0.40).translate(0, 0, 0.44), at = [], M = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler(), blooms = []; for (let i = 0; i < 26; i++) { const d = DIYA[i % 4], a = hash(i, 91) * TAU, k = 0.26 + 0.34 * hash(i, 92); let x = d[0] + Math.cos(a) * k, z = d[2] + Math.sin(a) * k * 1.5 - 0.12; x = clamp(x, WALLX - 0.92, WALLX + 0.22); if (i % 4 === 0 && z > d[2] + 0.1) z = d[2] - 0.2 - 0.3 * hash(i, 93); blooms.push([x, d[1] + 0.028, z, 0.050 + 0.026 * hash(i, 94), hash(i, 95) * TAU]); }
    for (const [x, y, z, s, r0] of blooms) for (let ring = 0; ring < 5; ring++) { const n = 17 - ring * 3; for (let j = 0; j < n; j++) { q.setFromEuler(e.set(-0.12 - ring * 0.30, (j / n) * TAU + ring * 0.7 + r0, 0, "YXZ")); at.push(M.compose(new THREE.Vector3(x, y + s * 0.12 * ring, z), q, new THREE.Vector3(s, s, s).multiplyScalar(1 - ring * 0.13)).clone()); } }
    const o = new THREE.InstancedMesh(ready(pet, (x, y, z) => 0.55 + 0.6 * z), stone("#f58a12", { rough: 0.62, bump: 0.0005, stain: 0, scale: 14 }), at.length); at.forEach((m, i) => o.setMatrixAt(i, m)); o.receiveShadow = true; o.frustumCulled = false; temple.add(o); }
  LAMPS.push(...hang.map(([x, y, z]) => [x, y + 0.02, z]), [WICK[0][0], WICK[0][1] + 0.09, WICK[0][2]], [WICK[1][0], WICK[1][1] + 0.09, WICK[1][2]]); uLampAt.value = LAMPS.map((p) => new THREE.Vector3(...p));
  // a flame: a drop of light that leans and licks
  const FL = [...hang.map(([x, y, z]) => [x, y + 0.02, z, 0.24]), ...WICK.map(([x, y, z]) => [x, y + 0.012, z, 0.17])];
  swarm(scene, [["position", [-0.5, 0, 0, 0.5, 0, 0, 0.5, 1, 0, -0.5, 0, 0, 0.5, 1, 0, -0.5, 1, 0], 3]], FL.length, [["at", FL.flat(), 4], ["s", FL.map((_, i) => hash(i, 31)), 1]], { ...U },
    "attribute vec4 at; attribute float s; varying vec2 vP; varying float vS; uniform float uT; void main(){ vP = position.xy; vS = s; vec3 c = (viewMatrix*vec4(at.xyz,1.0)).xyz; float h = at.w*(1.0 + 0.09*sin(uT*11.0 + s*40.0) + 0.06*sin(uT*17.3 + s*9.0)); c += vec3(position.x*at.w*1.0, position.y*h*1.25 - h*0.08, 0.02); gl_Position = projectionMatrix*vec4(c,1.0); }",
    `varying vec2 vP; varying float vS; uniform float uT, uLamp; ${GLSL} void main(){ vec2 p = vP; float lean = (vn(vec2(p.y*2.2 - uT*2.6, vS*30.0 + uT*0.7)) - 0.5)*0.34*p.y*p.y; float x = (p.x - lean)*2.0, y = p.y; float w = 0.66*pow(y + 0.012, 0.62)*pow(max(1.0 - y, 0.0), 1.18); float d = abs(x)/max(w, 0.001), pxw = fwidth(x)/max(w, 0.02); float body = (1.0 - smoothstep(1.0 - 0.10 - pxw*1.5, 1.0, d))*smoothstep(0.0,0.03,y);
      float inner = 1.0 - smoothstep(0.10, 0.95, d*(0.72 + 0.55*y)), dark = exp(-sq((y - 0.10)/0.085))*(1.0 - smoothstep(0.0, 0.75, d));
      vec3 c = mix(vec3(1.35,0.30,0.030), vec3(1.55,0.70,0.150), inner); c = mix(c, vec3(1.75,1.18,0.52), smoothstep(0.35, 0.95, inner)*smoothstep(0.98, 0.55, y)); c = mix(c, vec3(0.62,0.20,0.05), dark*0.72); c = mix(c, vec3(0.10,0.24,1.10), smoothstep(0.13, 0.02, y)*0.80); gl_FragColor = vec4(c*body*mix(0.55,1.0,uLamp), body); }`, { transparent: true, depthWrite: false });
  const dot = softDot();
  points(scene, [["position", FL.map(([x, y, z]) => [x, y + 0.09, z]).flat(), 3], ["s", FL.map((f, i) => (f[3] > 0.2 ? 1 : 0.55) + i * 1e-3), 1]], { ...U, map: { value: dot } },
    "attribute float s; uniform float uPx, uT, uLamp; varying float vA; void main(){ vA = uLamp*(0.90 + 0.10*sin(uT*9.0 + s*600.0)); vec4 mv = modelViewMatrix*vec4(position,1.0); gl_PointSize = max(2.6*s*uPx/-mv.z, 2.0); gl_Position = projectionMatrix*mv; }",
    "uniform sampler2D map; varying float vA; void main(){ gl_FragColor = vec4(vec3(1.0,0.48,0.15)*texture2D(map,gl_PointCoord).a*0.17*vA, 1.0); }");

  // ---------- the sea: long swells and small ones, the sky and the temple upside down in it, white water at the stone ----------
  const water = new THREE.Mesh(new THREE.PlaneGeometry(3000, 1700, 1, 1).rotateX(-Math.PI / 2).translate(0, 0, -600), new THREE.ShaderMaterial({ uniforms: { ...U, map: { value: null } },
    vertexShader: "varying vec3 vP; varying vec4 vS; void main(){ vP = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); vS = gl_Position; }",
    fragmentShader: `varying vec3 vP; varying vec4 vS; uniform sampler2D map; ${DECL} ${AIR} ${SKY}
      const mat2 R1 = mat2(0.80,0.60,-0.60,0.80);
      float crest(vec2 p){ float n = vn(p); return 1.0 - abs(2.0*n - 1.0); }
      float swell(vec2 p){ return sin(p.y*0.30 + p.x*0.05 + uT*0.95) + 0.6*sin(p.y*0.52 - p.x*0.13 + uT*1.25 + 1.3); }
      float w(vec2 p){ float h = 0.30*swell(p); vec2 q = p*vec2(0.26,0.52); float a = 0.62; for(int i = 0; i < 5; i++){ h += a*(vn(q + vec2(uT*0.22, uT*(0.55 + 0.22*float(i)))) + 0.55*pow(crest(q*1.3 - vec2(uT*0.18, uT*(0.30 + 0.2*float(i)))), 2.0)); q = R1*q*2.03 + 5.7; a *= 0.47; } return h; }
      void main(){ vec3 V = cameraPosition - vP; float d = length(V); V /= d; vec2 p = vP.xz; float e = 0.035 + d*0.0030, h = w(p); vec2 g = vec2(w(p+vec2(e,0.0)) - h, w(p+vec2(0.0,e)) - h)/e; float far = smoothstep(14.0,300.0,d); g *= mix(0.215,0.030,far);
        vec3 N = normalize(vec3(-g.x,1.0,-g.y)), R = reflect(-V,N); R.y = abs(R.y) + 0.004; float cs = clamp(dot(V,N),0.0,1.0), f = 0.022 + 0.978*pow(1.0 - cs, 4.8);
        vec3 sky = mix(air(R), heaven(normalize(R), 0.0), 0.75);
        // what stands above the water, from the mirror
        vec2 s = vS.xy/vS.w*0.5 + 0.5, m = vec2(1.0 - s.x, s.y) + vec2(-g.x, g.y*1.5)*(0.10 + 0.9/(1.0 + d*0.05))*vec2(0.55,1.0)*0.32; vec4 up = texture2D(map, clamp(m, 0.002, 0.998)); sky = mix(sky, min(up.rgb, vec3(2.0)), 0.90*clamp(up.a, 0.0, 1.0)*(1.0 - 0.35*far));
        // the road of light
        vec3 flat_ = normalize(vec3(R.x*0.40 + uSun.x*0.60, R.y*0.50, R.z)); float gl = pow(clamp(dot(flat_, normalize(vec3(uSun.x,max(uSun.y,0.0)*0.50,uSun.z))),0.0,1.0), 520.0), sp = pow(clamp(dot(R, normalize(vec3(uSun.x,max(uSun.y,0.012),uSun.z))),0.0,1.0), 900.0); sky += (vec3(1.9,0.86,0.30)*gl*(0.30 + 1.9*smoothstep(1.0,1.55,h)) + vec3(5.5,3.2,1.4)*sp*(1.0 - 0.6*far))*uUp;
        vec3 deep = mix(vec3(0.0018,0.0065,0.020), vec3(0.010,0.040,0.070), uDawn), thin = mix(vec3(0.004,0.013,0.028), vec3(0.075,0.115,0.110), uDawn); vec3 c = mix(mix(deep, thin, smoothstep(1.05,1.75,h)*0.8*(1.0 - far)), sky, f);
        float a = length((p - vec2(0.0,-1.0))/vec2(20.6,15.2)), b = length((p - vec2(-37.0,-16.0))/vec2(9.6,7.3)), r2 = min(length((p - vec2(-26.5,6.0))/vec2(3.6,2.9)), length((p - vec2(27.5,5.0))/vec2(3.8,2.9))); float wash = 0.05*sin(uT*0.95 + p.x*0.16), edge = min(min(abs(a - 1.0 - wash)*15.0, abs(b - 1.0 - wash)*8.5), abs(r2 - 1.02 - wash)*3.6);
        float lace = smoothstep(0.42,0.80, 0.55*crest(p*1.5 + uT*0.22) + 0.45*crest(p*3.7 - uT*0.3)), foam = exp(-edge*0.75)*lace + 0.75*exp(-edge*0.28)*pow(lace, 3.0); foam += smoothstep(1.72,2.05,h)*0.30*(1.0 - far)*lace; c = mix(c, mix(vec3(0.05,0.062,0.105), vec3(0.92,0.58,0.48), uDawn), clamp(foam,0.0,1.0)*0.85);
        c = mix(c, air(vec3(normalize(-V.xz).x, 0.004, normalize(-V.xz).y)), smoothstep(380.0,1300.0,d)*0.985); gl_FragColor = vec4(c,1.0); }` }));
  scene.add(water);
  const look = new THREE.Vector3(), mirror = mirrorOf({ renderer, scene, camera, water, look, light, uPx: U.uPx, sharp: light ? 0.45 : 0.8, clip: true, hide: [dome] });
  // ---------- fishing boats ----------
  const hull = (() => { const s = new THREE.Shape(); s.moveTo(-3.4, 1.0); s.quadraticCurveTo(-2.4, 0.1, 0, 0); s.quadraticCurveTo(2.6, 0.05, 3.8, 1.35); s.quadraticCurveTo(2.4, 0.62, 0, 0.6); s.quadraticCurveTo(-2.2, 0.62, -3.4, 1.0); return new THREE.ExtrudeGeometry(s, { depth: 1.1, bevelEnabled: false, curveSegments: 14 }).translate(0, -0.1, -0.55); })();
  const sail = (() => { const s = new THREE.Shape(); s.moveTo(-2.5, 1.0); s.quadraticCurveTo(-1.2, 4.2, 1.5, 7.6); s.quadraticCurveTo(2.3, 4.0, 2.2, 1.3); s.quadraticCurveTo(0, 0.8, -2.5, 1.0); const g = new THREE.ShapeGeometry(s, 20), p = g.attributes.position; for (let i = 0; i < p.count; i++) p.setZ(i, 0.5 * Math.sin((p.getX(i) + 2.5) / 5 * Math.PI) * smooth(7.6, 2, p.getY(i))); return g; })();
  const wood = new THREE.MeshBasicMaterial({ color: "#000" }), cloth = new THREE.ShaderMaterial({ side: THREE.DoubleSide, uniforms: { color: { value: new THREE.Color() } }, vertexShader: "varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }", fragmentShader: "uniform vec3 color; varying vec3 vP; void main(){ float s = vP.y*1.25 + vP.x*0.42, px = fwidth(s); float seam = smoothstep(0.035 + px, 0.012, abs(fract(s) - 0.5))*smoothstep(0.5, 0.1, px), belly = 0.74 + 0.34*sin((vP.x + 2.4)*0.62) + 0.03*sin(vP.y*7.0 + vP.x*3.0); gl_FragColor = vec4(color*belly*(1.0 - 0.34*seam), 1.0); }" }), boats = [];
  for (const [x, z, s, v] of [[39, -46, 1.1, -0.16], [58, -130, 1.5, -0.22], [112, -210, 1.6, -0.2]]) { const g = new THREE.Group(), m = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, 3.0, 6), wood); m.position.set(0.9, 1.9, 0); g.add(new THREE.Mesh(hull, wood), new THREE.Mesh(sail, cloth), m); g.scale.set(v > 0 ? s : -s, s, s); g.userData = { x, z, v }; scene.add(g); boats.push(g); }

  // ---------- the birds: a few burst through the arch, then the whole flock goes up ----------
  const DOVE = (() => { const p = [], t = (...v) => p.push(...v.flat()), W = [[0.04, -0.26, 0.24], [0.34, -0.36, 0.26], [0.70, -0.34, 0.30], [1.05, -0.16, 0.34], [1.34, 0.16, 0.36]]; for (const s of [1, -1]) for (let i = 0; i < 4; i++) { const [a, b, c] = W[i], [d, e, f] = W[i + 1]; t([a * s, 0, b], [d * s, 0, e], [a * s, 0, c]); t([d * s, 0, e], [d * s, 0, f], [a * s, 0, c]); } for (let i = 0; i < 8; i++) { const a = (i / 8) * TAU, b = ((i + 1) / 8) * TAU, R = [[0, -0.62], [0.085, -0.42], [0.13, -0.12], [0.09, 0.28], [0.03, 0.5]]; for (let j = 0; j < 4; j++) { const P = (k, g) => [Math.cos(g) * R[k][0], Math.sin(g) * R[k][0] - 0.02, R[k][1]]; t(P(j, a), P(j + 1, a), P(j, b)); t(P(j + 1, a), P(j + 1, b), P(j, b)); } } t([0, 0, 0.36], [0.17, 0, 0.92], [-0.17, 0, 0.92]); return [["position", p, 3]]; })();
  const birdFrag = `varying float vL; varying vec3 vQ; uniform float uDawn; void main(){ vec3 n = normalize(cross(dFdx(vQ), dFdy(vQ))); float k = 0.5 + 0.5*dot(n*(gl_FrontFacing ? 1.0 : 1.0), normalize(vec3(0.72,0.55,0.42))); k = smoothstep(0.15, 0.95, abs(dot(n, normalize(vec3(0.72,0.55,0.42))))*0.55 + k*0.45); vec3 c = mix(vec3(0.30,0.27,0.46), vec3(1.25,1.02,0.82), k)*mix(0.86, 1.0, max(vL, 0.0)); if(vL < 0.0) c = mix(vec3(0.20,0.13,0.24), vec3(0.98,0.62,0.42), k*k); gl_FragColor = vec4(mix(vec3(0.03,0.03,0.05), c, uDawn), 1.0); }`;
  const NB = light ? 70 : 120, per = []; for (let i = 0; i < NB; i++) per.push(hash(i, 21), hash(i, 22), hash(i, 23), hash(i, 24));
  swarm(scene, DOVE, NB, [["s", per, 4]], U,
    `attribute vec4 s; varying float vL; varying vec3 vQ; uniform float uT, uFly; ${FLAP}
      vec3 at(float a){ float w = (0.26 + 0.16*s.y)*(s.x > 0.42 ? 1.0 : -1.0), R = mix(5.0, 13.0 + 24.0*s.z, 1.0-exp(-a*0.42)), k = w*a*(1.0+0.9*exp(-a*0.5)) + s.w*6.2832; return vec3(cos(k)*R*1.3 + (s.y-0.5)*12.0 + 5.0*(1.0-exp(-a*0.3)), mix(10.5, 20.0 + 15.0*s.w*s.w + 5.0*s.x, 1.0-exp(-a*0.62)) + sin(a*0.7 + s.x*9.0)*1.2, sin(k)*R*0.62 - 2.0); }
      void main(){ float a = max(uFly - s.z*1.0, 0.0); vec3 c = at(a), v = at(a+0.05) - c; float go = step(0.001,a); vec3 p = flap(position, uT*(8.0+4.0*s.y) + s.x*40.0, mix(0.30 + 0.70*smoothstep(-0.4,0.5,sin(uT*0.9 + s.w*20.0)), 1.0, exp(-a*0.8)));
        vec3 q = c + turned(p*(0.66 + 0.32*s.y)*smoothstep(0.0,0.25,a), normalize(v + vec3(1e-4))); vL = s.x; vQ = q; gl_Position = go > 0.0 ? projectionMatrix*modelViewMatrix*vec4(q,1.0) : vec4(2.0,2.0,2.0,1.0); }`, birdFrag);
  const ND = 22, dash = []; for (let i = 0; i < ND; i++) dash.push(hash(i, 41), hash(i, 42), hash(i, 43), hash(i, 44));
  swarm(scene, DOVE, ND, [["s", dash, 4]], U,
    `attribute vec4 s; varying float vL; varying vec3 vQ; uniform float uT, uDash; ${FLAP}
      vec3 at(float a){ float x = 8.3 + (s.x - 0.5)*1.7*exp(-a*0.6) + (s.x - 0.45)*a*a*3.2; return vec3(x, 5.6 + (1.7 + 1.5*s.y)*(1.0 - exp(-a*2.6)) + (0.9 + 1.5*s.w)*a*a, -9.1 - 2.8*s.z - (0.6 + 2.6*s.w)*a - 2.0*a*a); }
      void main(){ float a = max(uDash - s.z*0.42 - s.y*0.12, 0.0); vec3 c = at(a), v = at(a+0.04) - c; vec3 p = flap(position, uT*(21.0 + 6.0*s.y) + s.x*40.0, 0.95); vec3 q = c + turned(p*0.36, normalize(v + vec3(0.0,0.001,-0.002))); vL = -1.0; vQ = q; gl_Position = uDash >= 0.0 && a < 2.6 ? projectionMatrix*modelViewMatrix*vec4(q,1.0) : vec4(2.0,2.0,2.0,1.0); }`, birdFrag);

  // ---------- light ----------
  const beam = new THREE.DirectionalLight("#ff9f5c", 0); beam.castShadow = true; beam.shadow.mapSize.set(light ? 1024 : 4096, light ? 1024 : 4096); Object.assign(beam.shadow.camera, { left: -27, right: 27, top: 25, bottom: -8, near: 40, far: 260 }); beam.shadow.bias = -0.0006; beam.shadow.normalBias = 0.05; beam.shadow.radius = 1.4; scene.add(beam, beam.target); const KEY = new THREE.Vector3(118, 62, 74); beam.target.position.set(0, 7, 0);
  const fill = new THREE.DirectionalLight("#7f96ea", 0); fill.position.set(-60, 55, 90); scene.add(fill);

  // ---------- the camera: two shots of its own, then the wide one beside the wish ----------
  const R = rig({ camera, frameAbove, top: [0, TOPY + 1.2, 0], foot: [0, 0.3, 8], aside: 0.2, highest: 0.13, tall: [0.0, 0.14], back: 1.30,
    KEYS: [[0, 23, 2.4, 66, 4, 9.0, -20, 0], [SUN, 23, 2.4, 66, 4, 9.0, -20, 0], [SUN + 1.2, 16, 4.4, 74, 3, 10.6, -10, 0.25], [SUN + 3.2, 7.6, 7.4, 68, 0.8, 12.4, 0, 1], [SUN + 14, 6.4, 8.2, 71, 0.6, 12.4, 0, 1], [SUN + 60, 7.2, 8.6, 73, 0.6, 12.4, 0, 1]] });
  const a3 = (a, b, k) => a.map((v, i) => mix(v, b[i], k)), ease = (k) => k * k * (3 - 2 * k), W0 = WICK[0];
  const SHOTS = [
    { from: 0, to: CUT, at: [[W0[0] - 0.28, W0[1] + 0.12, W0[2] + 1.02], [W0[0] - 0.46, W0[1] + 0.24, W0[2] + 1.44]], look: [[W0[0] + 0.22, W0[1] + 0.14, W0[2] - 0.5], [W0[0] + 0.30, W0[1] + 0.26, W0[2] - 0.7]], fov: [33, 33], focus: [1.02, 1.46], range: 0.20, amount: 1.0 },
    { from: CUT, to: SUN, at: [[XC - 0.40, F + 1.05, 4.9], [XC + 0.12, F + 1.42, -0.6]], look: [[XC + 0.55, F + 1.75, -8], [XC + 0.72, F + 1.62, -12]], fov: [44, 38], focus: [9.0, 8.0], range: 3.5, amount: 0.55 },
  ];
  const cam = new THREE.Vector3(), asp = () => R.W / R.H;
  const cinema = { sun: { x: 0, y: 0, on: 0, flare: 0, colour: [1.0, 0.62, 0.34] }, grade: { t: 0, contrast: 0.52, colour: 1.12, corners: 0.14, sharp: 0.115, low: [0.000, 0.004, 0.022], high: [1.02, 1.0, 0.975], flare: [1.0, 0.56, 0.26], fade: 1, bars: 0 } };
  let stage = null; const c1 = new THREE.Color(), c2 = new THREE.Color(), v3 = new THREE.Vector3(), mixC = (o, a, b, k) => o.copy(c1.setRGB(...a)).lerp(c2.setRGB(...b), k);

  function update(t) {
    const shot = stage || R.view ? null : SHOTS.find((s) => t >= s.from && t < s.to), since = stage ? (stage === "day" ? 26 : -9) : t - SUN;
    const dawn = stage ? (stage === "day" ? 1 : 0.13) : t < CUT ? mix(0.10, 0.20, t / CUT) : t < SUN ? mix(0.34, 0.66, smooth(CUT, SUN, t)) : mix(0.62, 1, smooth(0, 2.6, since));
    const az = shot === SHOTS[1] ? 0.046 : AZ, el = stage ? (stage === "day" ? 0.088 : -0.075) : t < CUT ? mix(-0.085, -0.055, t / CUT) : t < SUN ? mix(-0.030, 0.034, smooth(CUT + 0.6, SUN, t)) : 0.004 + 0.100 * (1 - Math.exp(-since * 0.50));
    sun.set(Math.sin(az) * Math.cos(el), Math.sin(el), -Math.cos(az) * Math.cos(el));
    U.uT.value = t; U.uDawn.value = dawn; U.uUp.value = smooth(-0.006, 0.022, el); U.uFly.value = since > 0.05 ? since - 0.05 : -1; U.uDash.value = stage ? -1 : t - (SUN - 1.25); U.uLamp.value = 1 - 0.62 * smooth(0.6, 1, dawn); uLampOn.value = U.uLamp.value * (stage === "eve" ? 3.2 : 1); U.uPx.value = R.px;
    if (shot) {
      const k = clamp((t - shot.from) / (shot.to - shot.from)), e = shot === SHOTS[1] ? ease(k) * 0.65 + k * 0.35 : k, tall = asp() < 1;
      camera.clearViewOffset(); camera.aspect = asp(); camera.fov = tall ? Math.min(68, THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(mix(...shot.fov, e) / 2)) * 1.55))) : mix(...shot.fov, e);
      camera.position.set(...a3(...shot.at, e)); look.set(...a3(...shot.look, e)); if (tall && shot === SHOTS[0]) { look.x -= 0.14; look.y += 0.04; } const hand = 0.0025 * (shot === SHOTS[1] ? 2.4 : 1); camera.position.x += hand * Math.sin(t * 1.7); camera.position.y += hand * Math.sin(t * 2.3 + 1); camera.lookAt(look); camera.updateProjectionMatrix();
    } else { R.place(t); look.copy(R.look); }
    camera.updateMatrixWorld();
    // where the sun is on the screen, and how much of it is there
    v3.copy(camera.position).addScaledVector(sun, 900).project(camera); const front = v3.z < 1 && sun.dot(camera.getWorldDirection(cam)) > 0; Object.assign(cinema.sun, { x: (v3.x + 1) / 2, y: (v3.y + 1) / 2 });
    const inside = front ? smooth(1.45, 0.9, Math.abs(v3.x)) * smooth(1.5, 0.9, Math.abs(v3.y)) : 0, burst = since > 0 ? Math.exp(-since * 0.9) : 0; cinema.sun.on = R.view ? 0 : inside * (shot === SHOTS[1] ? 0.05 * smooth(SUN - 1.5, SUN, t) : 0); cinema.sun.flare = R.view ? 0 : inside * (shot === SHOTS[1] ? 0.35 * smooth(SUN - 0.8, SUN, t) : since >= 0 ? 0.05 + 0.22 * burst : 0);
    const G = cinema.grade; G.t = t; G.fade = 1; G.bars = 0; if (R.view) G.corners = 0.05; else G.corners = 0.14;
    // light on the stone
    if (shot) { beam.position.copy(sun).multiplyScalar(150); beam.position.y = Math.max(beam.position.y, 2.2) + 7; beam.intensity = 4.6 * smooth(-0.014, 0.030, el); } else { beam.position.copy(KEY); beam.intensity = 4.6 * smooth(-0.004, 0.075, el); } beam.color.setRGB(1.0, mix(0.42, 0.70, smooth(0.0, 0.09, el)), mix(0.14, 0.42, smooth(0, 0.09, el)));
    fill.intensity = mix(0.34, 0.42, dawn); mixC(fill.color, [0.34, 0.46, 1.0], [0.72, 0.72, 1.0], dawn);
    mixC(amb.up.value, [0.030, 0.042, 0.110], [0.24, 0.25, 0.42], dawn); mixC(amb.side.value, [0.020, 0.026, 0.066], [0.19, 0.155, 0.225], dawn); mixC(amb.down.value, [0.010, 0.010, 0.020], [0.20, 0.10, 0.09], dawn); mixC(amb.back.value, [0.05, 0.03, 0.05], [0.95, 0.38, 0.17], dawn);
    if (shot === SHOTS[1]) { const k = smooth(SUN - 1.3, SUN, t); amb.back.value.multiplyScalar(0.9 + 1.4 * k); mixC(amb.side.value, [0.120, 0.125, 0.220], [0.30, 0.265, 0.350], k); mixC(amb.up.value, [0.12, 0.13, 0.24], [0.44, 0.36, 0.42], k); fill.intensity *= 0.45; }
    if (shot === SHOTS[0]) { amb.up.value.setRGB(0.085, 0.115, 0.260); amb.side.value.setRGB(0.050, 0.060, 0.135); fill.intensity *= 1.6; }
    wood.color.setRGB(mix(0.012, 0.05, dawn), mix(0.012, 0.022, dawn), mix(0.026, 0.026, dawn)); cloth.uniforms.color.value.setRGB(mix(0.05, 0.78, dawn), mix(0.045, 0.34, dawn), mix(0.075, 0.20, dawn));
    for (const g of boats) { g.position.set(g.userData.x + g.userData.v * t, 0.12 * Math.sin(t * 1.0 + g.userData.x), g.userData.z); g.rotation.z = 0.025 * Math.sin(t * 0.85 + g.userData.z); }
    pennant.rotation.y = -0.25 + 0.12 * Math.sin(t * 0.6);
    mirror.draw();
  }
  return { scene, camera, update, cinema, resize: (w, h, pr) => { R.size(w, h, pr); mirror.size(w, h, pr); }, busy: SUN + 1.6, busy2: CUT + 1.2, bloom: { strength: 0.075, radius: 0.30, threshold: 1.5 }, exposure: 1.0, setView: (v) => { R.view = v?.at ? v : null; stage = v?.stage ?? null; }, project: () => R.project(LAMPS) };
}
