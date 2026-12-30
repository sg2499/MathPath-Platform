// The film side of a scene (2026-12-30): soft focus, shafts of light, and the
// last grade, for worlds that ask for it (world.cinema). Everything is off at
// the moments that do not need it, so it costs only where it is seen.
import * as THREE from "three";
const { Pass, FullScreenQuad } = await import("../rank/vendor/postprocessing/Pass.js");
const VERT = "varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }";
const quad = (uniforms, fragmentShader, more) => new FullScreenQuad(new THREE.ShaderMaterial({ uniforms, vertexShader: VERT, fragmentShader, depthTest: false, depthWrite: false, ...more }));
const half = () => new THREE.WebGLRenderTarget(8, 8, { type: THREE.HalfFloatType });

/** Focus. dof: { on 0..1, near focus distance, range: sharp this far either side, size: blur in parts of the height } */
class FocusPass extends Pass {
  constructor(camera, dof) {
    super(); this.camera = camera; this.dof = dof; this.a = half();
    this.u = { tDiffuse: { value: null }, tDepth: { value: null }, uClip: { value: new THREE.Vector2() }, uDof: { value: new THREE.Vector4() }, uAsp: { value: 1 } };
    const COC = `uniform sampler2D tDiffuse, tDepth; uniform vec2 uClip; uniform vec4 uDof; uniform float uAsp; varying vec2 vUv;
      float dist(vec2 uv){ float z = texture2D(tDepth, uv).x*2.0 - 1.0; return 2.0*uClip.x*uClip.y/(uClip.y + uClip.x - z*(uClip.y - uClip.x)); }
      float coc(vec2 uv){ float d = dist(uv); float k = abs(d - uDof.x) - uDof.y; return clamp(k/max(d, 0.001)*uDof.z, 0.0, 1.0)*(d < uDof.x ? 1.0 : 1.0); }`;
    this.blur = quad(this.u, `${COC}
      void main(){ float c0 = coc(vUv), d0 = dist(vUv); vec3 s = min(texture2D(tDiffuse, vUv).rgb, vec3(14.0)); float n = 1.0; float a = fract(sin(dot(vUv, vec2(127.1, 311.7)))*43758.5)*0.5;
        for(int i = 1; i < 44; i++){ float r = sqrt(float(i)/44.0); a += 2.39996; vec2 o = vec2(cos(a)/uAsp, sin(a))*r*uDof.w; vec2 q = vUv + o; float c = coc(q); if(dist(q) > d0) c = min(c, c0*1.6 + 0.02); float w = smoothstep(r - 0.12, r + 0.06, c); vec3 k = min(texture2D(tDiffuse, q).rgb, vec3(14.0)); w *= 1.0 + 0.8*smoothstep(1.0, 4.0, max(k.r, k.g)); s += k*w; n += w; }
        gl_FragColor = vec4(s/n, c0); }`);
    this.join = quad({ ...this.u, tBlur: { value: this.a.texture } }, `${COC} uniform sampler2D tBlur;
      void main(){ vec4 b = texture2D(tBlur, vUv); vec3 c = texture2D(tDiffuse, vUv).rgb; float k = max(coc(vUv), b.a*0.0); gl_FragColor = vec4(mix(c, b.rgb, smoothstep(0.04, 0.22, k)), 1.0); }`);
  }
  setSize(w, h) { this.a.setSize(Math.max(2, w >> 1), Math.max(2, h >> 1)); this.u.uAsp.value = w / h; }
  render(renderer, write, read) {
    const u = this.u, d = this.dof; u.tDiffuse.value = read.texture; u.tDepth.value = read.depthTexture; u.uClip.value.set(this.camera.near, this.camera.far); u.uDof.value.set(d.at, d.range, d.amount * d.on, d.size);
    renderer.setRenderTarget(this.a); this.blur.render(renderer); renderer.setRenderTarget(this.renderToScreen ? null : write); this.join.render(renderer);
  }
  dispose() { this.a.dispose(); }
}

/** Shafts of light from what is bright round the sun. sun: { x, y (0..1 on the screen), on, colour } */
class RaysPass extends Pass {
  constructor(sun) {
    super(); this.sun = sun; this.a = half(); this.b = half();
    const at = { value: new THREE.Vector2() }, asp = { value: 1 }; this.at = at; this.asp = asp;
    this.pick = quad({ tDiffuse: { value: null }, uAt: at, uAsp: asp }, "uniform sampler2D tDiffuse; uniform vec2 uAt; uniform float uAsp; varying vec2 vUv; void main(){ vec3 c = min(texture2D(tDiffuse, vUv).rgb, vec3(6.0)); float l = dot(c, vec3(0.3,0.5,0.2)); vec2 d = (vUv - uAt)*vec2(uAsp,1.0); gl_FragColor = vec4(c*smoothstep(1.1, 3.4, l)*exp(-dot(d,d)*5.0), 1.0); }");
    const smear = (len) => quad({ tDiffuse: { value: null }, uAt: at, uLen: { value: len } }, `uniform sampler2D tDiffuse; uniform vec2 uAt; uniform float uLen; varying vec2 vUv;
      void main(){ vec2 d = (uAt - vUv)*uLen/24.0; vec2 p = vUv + d*fract(sin(dot(vUv, vec2(91.7, 47.3)))*43758.5); vec3 s = vec3(0.0); float w = 1.0, n = 0.0; for(int i = 0; i < 24; i++){ s += texture2D(tDiffuse, p).rgb*w; n += w; w *= 0.965; p += d; } gl_FragColor = vec4(s/n, 1.0); }`);
    this.one = smear(0.92); this.two = smear(0.16);
    this.add = quad({ tDiffuse: { value: null }, tRays: { value: null }, uC: { value: new THREE.Vector3() } }, "uniform sampler2D tDiffuse, tRays; uniform vec3 uC; varying vec2 vUv; void main(){ gl_FragColor = vec4(texture2D(tDiffuse, vUv).rgb + texture2D(tRays, vUv).rgb*uC, 1.0); }");
  }
  setSize(w, h) { for (const t of [this.a, this.b]) t.setSize(Math.max(2, w >> 2), Math.max(2, h >> 2)); this.asp.value = w / h; }
  render(renderer, write, read) {
    const go = (q, from, to) => { q.material.uniforms.tDiffuse.value = from; renderer.setRenderTarget(to); q.render(renderer); }, s = this.sun; this.at.value.set(s.x, s.y);
    go(this.pick, read.texture, this.a); go(this.one, this.a.texture, this.b); go(this.two, this.b.texture, this.a);
    this.add.material.uniforms.tRays.value = this.a.texture; this.add.material.uniforms.uC.value.set(...s.colour).multiplyScalar(s.on); go(this.add, read.texture, this.renderToScreen ? null : write);
  }
  dispose() { this.a.dispose(); this.b.dispose(); }
}

/** The grade: contrast, cool shadows and warm lights, the lens (streak, ghosts), corners, grain, and film bars that open for the wish. */
class GradePass extends Pass {
  constructor(g, sun) {
    super(); this.g = g; this.sun = sun;
    this.q = quad({ tDiffuse: { value: null }, uT: { value: 0 }, uAsp: { value: 1 }, uG: { value: new THREE.Vector4() }, uLow: { value: new THREE.Vector3() }, uHigh: { value: new THREE.Vector3() }, uSun: { value: new THREE.Vector4() }, uBar: { value: 0 }, uFade: { value: 1 }, uFlare: { value: new THREE.Vector3() }, uPix: { value: new THREE.Vector2(1, 1) } }, `
      uniform sampler2D tDiffuse; uniform float uT, uAsp, uBar, uFade; uniform vec4 uG, uSun; uniform vec3 uLow, uHigh, uFlare; uniform vec2 uPix; varying vec2 vUv;
      float h(vec2 p){ p = fract(p*vec2(123.34,456.21)); p += dot(p, p + 45.32); return fract(p.x*p.y); }
      void main(){ vec2 d = vUv - 0.5; vec3 c = texture2D(tDiffuse, vUv).rgb;
        // crisp edges: contrast-adaptive, so it never rings round the sun or the words
        vec3 n = texture2D(tDiffuse, vUv + vec2(0.0,uPix.y)).rgb, s0 = texture2D(tDiffuse, vUv - vec2(0.0,uPix.y)).rgb, e0 = texture2D(tDiffuse, vUv + vec2(uPix.x,0.0)).rgb, w0 = texture2D(tDiffuse, vUv - vec2(uPix.x,0.0)).rgb;
        vec3 lo = min(c, min(min(n,s0),min(e0,w0))), hi = max(c, max(max(n,s0),max(e0,w0))); vec3 am = sqrt(clamp(min(lo, 1.0 - hi)/max(hi, vec3(0.001)), 0.0, 1.0)); vec3 wt = -am*uG.w; c = clamp((c + (n + s0 + e0 + w0)*wt)/(1.0 + 4.0*wt), 0.0, 1.0);
        float l = dot(c, vec3(0.26,0.60,0.14)); c = mix(vec3(l), c, uG.y); vec3 s = c*c*(3.0 - 2.0*c); c = mix(c, s, uG.x);
        l = dot(c, vec3(0.26,0.60,0.14)); c += uLow*sqrt(max(l,0.0))*(1.0 - l)*(1.0 - l) ; c *= mix(vec3(1.0), uHigh, smoothstep(0.35, 1.0, l));
        if(uSun.z > 0.0){ vec2 p = (vUv - uSun.xy)*vec2(uAsp,1.0); float v = 0.0; for(int i = 0; i < 9; i++){ vec2 o = vec2(float(i - (i/3)*3) - 1.0, float(i/3) - 1.0)*0.006; v += smoothstep(0.80, 0.98, dot(texture2D(tDiffuse, clamp(uSun.xy + o, 0.0, 1.0)).rgb, vec3(0.4,0.5,0.1))); } v *= uSun.z/9.0;
          float f = exp(-abs(p.y)*95.0)*exp(-abs(p.x)*1.9)*0.42 + exp(-length(p)*7.0)*0.24; vec2 g = 0.5 - uSun.xy; vec3 gh = vec3(0.0);
          gh += vec3(1.0,0.55,0.25)*smoothstep(0.075,0.055,length((vUv - (uSun.xy + g*1.35))*vec2(uAsp,1.0)))*0.045; gh += vec3(0.45,0.75,1.0)*smoothstep(0.034,0.020,length((vUv - (uSun.xy + g*1.75))*vec2(uAsp,1.0)))*0.07; gh += vec3(1.0,0.45,0.5)*smoothstep(0.13,0.10,length((vUv - (uSun.xy + g*2.35))*vec2(uAsp,1.0)))*0.03;
          c = 1.0 - (1.0 - c)*(1.0 - clamp((uFlare*f + gh)*v, 0.0, 1.0)); }
        c *= 1.0 - uG.z*smoothstep(0.30, 0.95, length(d*vec2(mix(1.0,uAsp,0.35),1.0))*1.25);
        c += (h(vUv*vec2(1123.0,917.0)) - 0.5)*0.006;   // only enough to keep a smooth sky from banding
        c *= uFade; float b = min(vUv.y, 1.0 - vUv.y); c *= smoothstep(uBar - 0.0012, uBar + 0.0012, b + (uBar <= 0.0 ? 1.0 : 0.0));
        gl_FragColor = vec4(c, 1.0); }`);
  }
  setSize(w, h) { this.q.material.uniforms.uAsp.value = w / h; this.wide = w / h; this.q.material.uniforms.uPix.value.set(1 / w, 1 / h); }
  render(renderer, write, read) {
    const u = this.q.material.uniforms, g = this.g, s = this.sun; u.tDiffuse.value = read.texture; u.uT.value = g.t; u.uG.value.set(g.contrast, g.colour, g.corners, g.sharp); u.uLow.value.set(...g.low); u.uHigh.value.set(...g.high); u.uFlare.value.set(...g.flare); u.uSun.value.set(s.x, s.y, s.flare, 0); u.uFade.value = g.fade;
    u.uBar.value = this.wide > 1.2 ? g.bars * Math.max(0, (1 - this.wide / 2.35) / 2) : 0;
    renderer.setRenderTarget(this.renderToScreen ? null : write); this.q.render(renderer);
  }
}
export const passes = (w) => { const c = w.cinema, focus = c.dof ? new FocusPass(w.camera, c.dof) : null, rays = c.sun ? new RaysPass(c.sun) : null, grade = new GradePass(c.grade, c.sun ?? { x: 0, y: 0, flare: 0 }); return { focus, rays, grade, before: () => { if (focus) focus.enabled = c.dof.on > 0.01; if (rays) rays.enabled = c.sun.on > 0.01; } }; };
