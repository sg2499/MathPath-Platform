// The engine behind every festival and special-day scene (2026-12-25).
// A world (./<scene>.js) gives a three.js scene that is a pure function of the
// time t; this file gives it the clock, the measured quality, the glow, the
// music, the wish and the buttons. Grown out of rank/scene.js, whose rules it
// keeps: decide the quality before anything moves, never skip part of the
// scene, and never leave a slow device with a stutter -- it plays the filmed
// version of the same scene instead, behind the same live wish.
//
// ?scene=christmas  ?v=<version>
// tools: ?clock=manual (window.__occasion.seek(t)), ?quality=film|<step>, ?debug=1
const V = new URL(import.meta.url).search;
const Q = new URLSearchParams(location.search);
const SCENE = (Q.get("scene") || "").replace(/[^a-z0-9-]/g, "") || "christmas";
const MANUAL = Q.get("clock") === "manual";
const REDUCE = Q.get("motion") === "reduce" || matchMedia("(prefers-reduced-motion: reduce)").matches;
const DEBUG = Q.get("debug") === "1";
const AUTO_CLOSE = 17;                // seconds on the finished wish before it closes itself
const pause = () => new Promise((r) => setTimeout(r, 0));
const $ = (id) => document.getElementById(id);
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const easeOut = (x) => 1 - Math.pow(1 - clamp(x), 3);
const post = (type, more) => { try { parent.postMessage({ type, ...more }, location.origin); } catch (e) { /* standalone */ } };
const MUSIC = MANUAL ? null : fetch(new URL(`./audio/${SCENE}.mp3${V}`, import.meta.url)).then((r) => (r.ok ? r.arrayBuffer() : null)).catch(() => null);

const world = await import(`./${SCENE}.js${V}`);
const T = world.T, END = T.actions + 0.7;
for (const k of ["a", "b", "c", "glow", "shade", "veil", "veil2", "ink", "ink2", "fv", "fk", "fh", "fy"]) if (world.LOOK[k]) document.documentElement.style.setProperty(`--${k}`, world.LOOK[k]);

// ---------------------------------------------------------------------------
// the wish
// ---------------------------------------------------------------------------
const TEXT = { eyebrow: "MathPath Wishes You", title: document.title, name: "", line: "", button: "Continue", after: "" };
function setText(next) {
  for (const k of Object.keys(TEXT)) if (typeof next?.[k] === "string") TEXT[k] = next[k].slice(0, 220);
  $("eyebrow").textContent = TEXT.eyebrow; $("title").firstChild.textContent = TEXT.title; $("name").textContent = TEXT.name; $("line").textContent = TEXT.line;
  $("name").hidden = !TEXT.name; $("line").hidden = !TEXT.line; $("continue").firstChild.textContent = TEXT.button;
  fitTitle();
  if (picture && (still || !started)) picture.draw(now); // a still picture makes room for it too
}
let picture = null, now = 0, started = false, still = false;
// on a tall screen the wish lies under the picture: the share of the screen above it
let above = 1;
const GAP = 14;
let probe = null;
/**
 * The final framing on a tall screen: the subject, from its top to its foot
 * (two points in the scene), stays above the wish however long that is and
 * however short the screen: it moves up, and only if that is not enough does
 * it get smaller. sy: the framing's own shift. fin: how far it has set in.
 */
function frameAbove(camera, W, H, sy, fin, top, foot, highest) {
  camera.setViewOffset(W, H, 0, sy * H, W, H); camera.updateProjectionMatrix();
  if (fin <= 0 || !(above < 1)) return;
  camera.updateMatrixWorld();
  const at = (p) => (1 - (probe ??= p.clone()).copy(p).project(camera).y) / 2, a = at(top), b = at(foot), B = above - GAP / H;
  if (b <= B) return;
  const z = clamp((B - Math.min(a, highest)) / (b - a), 0.55), f = fin * fin * (3 - 2 * fin), k = 1 + (1 / z - 1) * f, y = sy + (b - B / z) * f;
  camera.setViewOffset(W, H, (W - W * k) / 2, y * H, W * k, H * k); camera.updateProjectionMatrix();
}
// the title stays on one line at every width
function fitTitle() {
  const el = $("title"); el.style.fontSize = "";
  const room = document.body.classList.contains("tall") ? innerWidth - 28 : innerWidth * 0.47;
  const w = el.firstChild.offsetWidth; if (w > room) el.style.fontSize = `${Math.floor(parseFloat(getComputedStyle(el).fontSize) * room / w)}px`;
  // (above= in the address: for filming, when there is no wish to measure)
  above = document.body.classList.contains("tall") ? Number(Q.get("above")) || ($("card").offsetTop + $("eyebrow").offsetTop) / innerHeight : 1;
  if (above < 0.6) $("shade").style.setProperty("--shade", `${Math.round((1 - above) * 100 + 8)}%`); else $("shade").style.removeProperty("--shade");
}
function cardAt(t) {
  const rise = (id, at, d = 0.8, y = 16) => { const k = easeOut((t - at) / d); const s = $(id).style; s.opacity = k; s.transform = k >= 1 ? "" : `translateY(${((1 - k) * y).toFixed(2)}px)`; };
  rise("eyebrow", T.title - 0.35); rise("name", T.line); rise("line", T.line + 0.25); rise("actions", T.actions, 0.7, 12);
  const w = clamp((t - T.title) / 1.15), e = w * w * (3 - 2 * w), el = $("title").style;
  el.opacity = w > 0 ? 1 : 0; el.setProperty("--write", `${(e * 118).toFixed(2)}%`);
  el.setProperty("--sheen", `${(100 - 100 * easeOut((t - T.title - 0.5) / 3)).toFixed(2)}%`);
  $("shade").style.opacity = easeOut((t - T.title + 0.8) / 1.4);
  $("actions").style.pointerEvents = t >= T.actions - 0.2 ? "auto" : "none";
}

// ---------------------------------------------------------------------------
// music: starts by itself where the browser allows it; otherwise the button
// asks for a tap and the music joins in step
// ---------------------------------------------------------------------------
const Sound = (() => {
  const KEY = "mp_rank_sound";        // one choice for every cut scene
  let wanted = true;
  try { wanted = localStorage.getItem(KEY) !== "off"; } catch (e) { /* storage blocked */ }
  const AC = window.AudioContext || window.webkitAudioContext;
  const ctx = !MANUAL && AC ? new AC({ latencyHint: "interactive" }) : null;
  let buffer = null, src = null, startedAt = 0, offsetAt = 0, playing = false, clock = null, lastFollow = 0;
  const LEVEL = 0.8, gain = ctx ? ctx.createGain() : null;
  if (gain) { gain.gain.value = LEVEL; gain.connect(ctx.destination); }
  const btn = $("sound");
  const paint = () => {
    const on = !!(wanted && ctx && ctx.state === "running"), asking = !!(wanted && ctx && ctx.state !== "running" && clock && !document.hidden);
    btn.setAttribute("aria-pressed", on ? "true" : "false"); btn.classList.toggle("asking", asking);
    btn.setAttribute("aria-label", on ? "Sound On" : asking ? "Tap For Music" : "Sound Off"); btn.title = btn.getAttribute("aria-label");
  };
  const ready = ctx && MUSIC ? MUSIC.then((b) => (b ? ctx.decodeAudioData(b) : null)).then((b) => { buffer = b; if (b && clock && !playing && ctx.state === "running") play(clock()); return b; }).catch(() => null) : Promise.resolve(null);
  if (ctx) {
    ctx.onstatechange = () => { paint(); if (ctx.state === "running" && wanted && !playing && clock) play(clock()); };
    document.addEventListener("pointerdown", (e) => { if (wanted && ctx.state !== "running" && !e.target.closest("#sound")) ctx.resume().catch(() => {}); }, true);
  } else btn.hidden = !MANUAL;
  function stop() { if (src) { try { src.stop(); } catch (e) { /* already stopped */ } src.disconnect(); src = null; } playing = false; }
  function play(at) {
    if (!ctx || !buffer || !wanted || at >= buffer.duration - 0.05) { paint(); return; }
    stop();
    src = ctx.createBufferSource(); src.buffer = buffer; src.connect(gain);
    gain.gain.cancelScheduledValues(ctx.currentTime); gain.gain.setValueAtTime(at > 0.3 ? 0.0001 : LEVEL, ctx.currentTime); if (at > 0.3) gain.gain.exponentialRampToValueAtTime(LEVEL, ctx.currentTime + 0.25);
    src.start(ctx.currentTime + 0.005, Math.max(0, at)); startedAt = ctx.currentTime; offsetAt = at; playing = true; paint();
  }
  const at = () => (playing ? offsetAt + ctx.currentTime - startedAt : null);
  window.__occasionSound = () => ({ state: ctx && ctx.state, wanted, playing, loaded: !!buffer, at: at() });
  document.addEventListener("visibilitychange", () => { if (!ctx) return; if (document.hidden) ctx.suspend().catch(() => {}); else if (wanted && clock) ctx.resume().catch(() => {}); });
  btn.addEventListener("click", () => {
    if (!ctx) return;
    if (wanted && ctx.state !== "running") { ctx.resume().catch(() => {}); return; }      // the tap it asked for
    wanted = !wanted;
    try { localStorage.setItem(KEY, wanted ? "on" : "off"); } catch (e) { /* storage blocked */ }
    if (!wanted) stop(); else if (clock) play(clock());
    paint();
  });
  return {
    ready,
    begin(now) { clock = now; if (ctx && wanted) { ctx.resume().catch(() => {}); if (ctx.state === "running") play(now()); } paint(); },
    seek(t) { if (playing) play(t); },
    follow(t) { const a = at(), n = performance.now(); if (a !== null && Math.abs(a - t) > 0.18 && t < buffer.duration - 0.2 && n - lastFollow > 2000) { lastFollow = n; play(t); } },
    fadeOut() { if (ctx && playing) { gain.gain.setTargetAtTime(0, ctx.currentTime, 0.09); setTimeout(stop, 600); } },
  };
})();

// ---------------------------------------------------------------------------
// the picture: live 3D where the device can, the filmed scene where it cannot
// ---------------------------------------------------------------------------
const tall = () => innerWidth / innerHeight < 0.95;
const TRIALS = [];
let quality = { name: "-" };

let built = null;                     // the graphics context, to be let go if the film takes over
async function live() {
  const DPR = window.devicePixelRatio || 1, KEY = `mp_occasion_quality_v3:${SCENE}${/-\d{4}$/.test(SCENE) ? `.${V}` : ""}:${innerWidth}x${innerHeight}@${DPR}`;
  const remember = (step, runs) => { try { localStorage.setItem(KEY, JSON.stringify({ step, runs })); } catch (e) { /* storage blocked */ } };
  const saved = (() => { try { return JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) { return null; } })();
  if (!MANUAL && !Q.get("quality") && saved?.step === "film" && saved.runs < 4) { remember("film", saved.runs + 1); throw new Error("film last time"); }
  const base = "../rank/vendor/postprocessing/";
  const [THREE, { EffectComposer }, { RenderPass }, { UnrealBloomPass }, { OutputPass }, { FXAAPass }] = await Promise.all([
    import("three"), import(`${base}EffectComposer.js`), import(`${base}RenderPass.js`), import(`${base}UnrealBloomPass.js`), import(`${base}OutputPass.js`), import(`${base}FXAAPass.js`)]);
  const small = Math.min(screen.width, screen.height) < 600;
  const light = Q.get("detail") === "light" || (Q.get("detail") !== "full" && (small || (navigator.hardwareConcurrency || 4) <= 2 || (navigator.deviceMemory || 4) <= 2));
  const renderer = new THREE.WebGLRenderer({ antialias: false, powerPreference: "high-performance", preserveDrawingBuffer: MANUAL });
  if (!renderer.capabilities.isWebGL2) throw new Error("no webgl2");
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  built = renderer; const canvas = renderer.domElement; canvas.setAttribute("aria-hidden", "true"); canvas.style.visibility = "hidden"; document.body.prepend(canvas);
  await pause();
  const w = world.build({ renderer, light, small, frameAbove });
  renderer.toneMappingExposure = w.exposure;
  await pause();
  const film_ = w.cinema ? (await import(`./cinema.js${V}`)).passes(w) : null;   // soft focus, shafts of light, the grade: only for worlds made with them
  const target = (samples) => {
    const W = Math.max(1, Math.round(innerWidth * renderer.getPixelRatio())), H = Math.max(1, Math.round(innerHeight * renderer.getPixelRatio()));
    return new THREE.WebGLRenderTarget(W, H, { type: THREE.HalfFloatType, samples: Math.min(samples, renderer.capabilities.maxSamples || 4), ...(film_?.focus ? { depthTexture: new THREE.DepthTexture(W, H, THREE.UnsignedIntType) } : {}) });
  };
  const composer = new EffectComposer(renderer, target(0));
  composer.addPass(new RenderPass(w.scene, w.camera));
  if (film_?.focus) composer.addPass(film_.focus);
  if (film_?.rays) composer.addPass(film_.rays);
  const bloom = new UnrealBloomPass(new THREE.Vector2(512, 512), w.bloom.strength, w.bloom.radius, w.bloom.threshold), sizeBloom = bloom.setSize.bind(bloom); let bloomScale = 1;
  bloom.setSize = (x, y) => sizeBloom(Math.max(2, Math.round(x * bloomScale)), Math.max(2, Math.round(y * bloomScale)));
  composer.addPass(bloom); composer.addPass(new OutputPass()); const fxaa = new FXAAPass(); composer.addPass(fxaa); if (film_) composer.addPass(film_.grade);
  const fit = () => { renderer.setSize(innerWidth, innerHeight, false); composer.setSize(innerWidth, innerHeight); w.resize(innerWidth, innerHeight, renderer.getPixelRatio()); };
  const draw = (t) => { w.update(t); film_?.before(); composer.render(); };
  const SHARP = Math.min(2, DPR);
  const STEPS = [
    { name: "ultra", pr: Math.min(2, Math.max(DPR, 1.5), Math.max(DPR, Math.sqrt(8.3e6 / (innerWidth * innerHeight)))), msaa: 4, bloom: 0.5 }, { name: "high", pr: SHARP, msaa: 4, bloom: 0.5 }, { name: "sharp", pr: SHARP, msaa: 0, bloom: 0.5 },
    { name: "mid", pr: Math.min(1.5, DPR), msaa: 0, bloom: 0.5 }, { name: "low", pr: Math.min(1, DPR), msaa: 0, bloom: 0.5 }, { name: "lowest", pr: Math.min(1, DPR) * 0.75, msaa: 0, bloom: 0.35 },
  ].filter((s) => !film_ || s.pr >= Math.min(DPR, 1.5) - 0.01)   // a film scene is never drawn below the screen's own sharpness: slower than that, the full HD film is the clearer picture
    .filter((s, i, all) => all.findIndex((o) => o.pr === s.pr && o.msaa === s.msaa && o.bloom === s.bloom) === i);
  const apply = (s) => { renderer.setPixelRatio(s.pr); composer.setPixelRatio(s.pr); bloomScale = s.bloom; fxaa.enabled = !s.msaa; composer.reset(target(s.msaa)); fit(); };
  const gl = renderer.getContext(), px = new Uint8Array(4), settleGpu = () => gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
  // a step the graphics card has no room for draws nothing, and nothing is quick: ask the card, not only the clock
  let lost = false;
  const sound = () => { if (lost || gl.isContextLost()) throw new Error("context lost"); let ok = true; for (let e = gl.getError(), n = 0; e !== gl.NO_ERROR && n < 8; e = gl.getError(), n++) if (e === gl.OUT_OF_MEMORY || e === gl.INVALID_FRAMEBUFFER_OPERATION) ok = false; return ok; };
  const BUDGET = 14.5, LAST = film_ ? 24 : 40;
  // the first frames after a change of step pay for new surfaces and are not the scene's own speed: they are drawn and thrown away
  const timeAt = (s, at, runs) => {
    let best = Infinity; for (let i = 0; i < 3; i++) { const b = performance.now(); draw(at + i * 0.01); settleGpu(); best = Math.min(best, performance.now() - b); if (i && best > 120) break; }
    if (best > 120) return best;                    // no graphics power at all: no need to look further
    const a = performance.now(); let n = 0; do { draw(at + n * 0.03); settleGpu(); n++; } while (n < runs && performance.now() - a < 260); return (performance.now() - a) / n;
  };
  const time = (s, runs = 5) => {
    sound(); let ms = timeAt(s, w.busy, runs); if (w.busy2 && ms <= LAST) ms = Math.max(ms, timeAt(s, w.busy2, 4));   // a close shot can cost more than the wide one
    if (!sound()) { TRIALS.push(`${s.name} failed`); return Infinity; }
    TRIALS.push(`${s.name} ${ms.toFixed(1)}`); return ms;
  };
  async function choose() {
    const forced = STEPS.findIndex((s) => s.name === Q.get("quality"));
    if (MANUAL || forced >= 0 || REDUCE) { const i = forced >= 0 ? forced : Math.min(REDUCE && !MANUAL ? 2 : 1, STEPS.length - 1); apply(STEPS[i]); return { name: STEPS[i].name, step: i }; }
    const from = Number.isInteger(saved?.step) ? clamp(saved.step, 0, STEPS.length - 1) : Math.max(0, STEPS.findIndex((s) => s.name === (film_ && !light ? "high" : "sharp")));
    if (saved && saved.step !== "film" && (saved.runs || 0) % 4 !== 0) { apply(STEPS[from]); remember(from, saved.runs + 1); return { name: STEPS[from].name, step: from, saved: true }; }
    apply(STEPS[from]); { const a = performance.now(); let i = 0; while (performance.now() - a < 60 && i < 8) { draw(w.busy + (i++ % 4) * 0.01); settleGpu(); } }
    for (let i = from; i < STEPS.length; i++) {
      if (i !== from) apply(STEPS[i]); await pause(); const ms = time(STEPS[i]);
      if (ms <= BUDGET) {
        if (i === from && i > 0 && ms < BUDGET * 0.5) { apply(STEPS[i - 1]); await pause(); if (time(STEPS[i - 1]) <= BUDGET) { remember(i - 1, 1); return { name: STEPS[i - 1].name, step: i - 1, ms }; } apply(STEPS[i]); }
        remember(i, 1); return { name: STEPS[i].name, step: i, ms };
      }
      const slow = () => { if (film_) remember("film", 0); throw new Error("too slow"); };
      if (ms > 120 && ms < Infinity && (film_ || STEPS[i].pr <= 1)) slow();
      if (i === STEPS.length - 1) { if (ms > LAST) slow(); remember(i, 1); return { name: STEPS[i].name, step: i, ms }; }
    }
  }
  canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); lost = true; toFilm(); });
  apply(STEPS[Math.min(2, STEPS.length - 1)]);
  w.update(END); try { await renderer.compileAsync(w.scene, w.camera); } catch (e) { renderer.compile(w.scene, w.camera); }
  for (const t of [END, w.busy]) { draw(t); settleGpu(); await pause(); }          // every texture and shape goes up to the GPU now, not mid-scene
  const chosen = await choose();
  draw(w.busy); settleGpu(); if (!sound()) { try { localStorage.removeItem(KEY); } catch (e) { /* storage blocked */ } throw new Error("gl failed"); }   // the film, then
  return {
    kind: "live", chosen, slowAt: film_ && chosen.step === STEPS.length - 1 ? 0.04 : 0.027,   // what the test accepted is not slow
    draw, fit, show: () => { canvas.style.visibility = ""; },
    lighter: () => { if (chosen.step === undefined) return; if (chosen.step < STEPS.length - 1) remember(chosen.step + 1, 0); else if (film_) remember("film", 0); },
    dispose: () => { canvas.remove(); try { renderer.dispose(); renderer.forceContextLoss(); } catch (e) { /* gone already */ } }, w, STEPS, apply,
  };
}

// the same scene, filmed: for a device without the graphics power. The tall film is taken with the
// wish at 53% of the screen (above=0.53); for a longer one it slides up as the wish appears.
const FILM_FOOT = 0.516;
function filmRoom(el, t) {
  const H = innerHeight, tallness = Math.max(H, innerWidth * 16 / 9);
  const over = above < 1 ? FILM_FOOT * tallness - (tallness - H) / 2 - (above * H - GAP) : 0, k = clamp((t - T.title + 1.6) / 1.4);
  el.style.transform = over > 0 && k > 0 ? `translateY(${(-over * k * k * (3 - 2 * k)).toFixed(1)}px)` : "";
  el.style.maskImage = el.style.webkitMaskImage = over > 0 && k > 0 ? "linear-gradient(#000 80%, transparent 99%)" : ""; // no edge where it has moved up
}
async function film() {
  const el = document.createElement("video"); el.className = "film"; el.muted = true; el.defaultMuted = true; el.playsInline = true; el.setAttribute("playsinline", ""); el.preload = "auto"; el.setAttribute("aria-hidden", "true");
  el.src = new URL(`./film/${SCENE}-${tall() ? "tall" : "wide"}.mp4${V}`, import.meta.url).href; el.style.visibility = "hidden"; document.body.prepend(el);
  await new Promise((ok, no) => { el.oncanplay = ok; el.onerror = () => no(new Error("film")); setTimeout(() => no(new Error("film slow")), 9000); el.load(); });
  const last = () => Math.max(0, (el.duration || END) - 0.05);
  return {
    kind: "film", slowAt: 0.027, chosen: { name: "film" }, fit: () => {}, show: () => { el.style.visibility = ""; }, lighter: () => {}, dispose: () => el.remove(), clock: () => el.currentTime, el,
    draw: (t) => { filmRoom(el, t); if (el.paused && Math.abs(el.currentTime - Math.min(t, last())) > 0.12) el.currentTime = Math.min(t, last()); }, play: () => el.play().catch(() => { el.currentTime = last(); }), jump: (t) => { el.currentTime = Math.min(t, last()); },
  };
}
let swapping = false;
async function toFilm() {
  if (swapping || !picture || picture.kind === "film") return; swapping = true;
  try { const f = await film(); picture.dispose(); picture = f; f.jump(now); f.show(); f.play(); } catch (e) { post("mathpath-occasion-error", { message: "picture lost" }); }
}

// ---------------------------------------------------------------------------
// the clock and the buttons
// ---------------------------------------------------------------------------
let closed = false, cardSince = null;
// after: the words on the button while the next page opens behind (the sign-in
// page); the snow goes on falling until it does
const finish = () => { if (closed) return; closed = true; Sound.fadeOut(); if (TEXT.after) { $("continue").firstChild.textContent = TEXT.after; $("top").hidden = true; $("timer").style.width = "0"; } post("mathpath-occasion-done"); };
const skip = () => { if (now < END) { now = END; Sound.seek(T.title); picture?.jump?.(END); } };
$("skip").addEventListener("click", () => { if (now < T.title) skip(); else finish(); });
$("continue").addEventListener("click", finish);
window.addEventListener("keydown", (e) => {
  if (e.key === "Escape") { e.preventDefault(); finish(); }
  else if ((e.key === "Enter" || e.key === " ") && !(document.activeElement && document.activeElement.tagName === "BUTTON")) { e.preventDefault(); if (now < END) skip(); else finish(); }
});
const layout = () => { document.body.classList.toggle("tall", tall()); fitTitle(); };
document.body.classList.toggle("bright", !!world.LOOK.ink); document.body.classList.toggle("film", !!world.LOOK.film);
window.addEventListener("resize", () => { layout(); if (!picture) return; picture.fit(); if (still || !started) picture.draw(now); });

const embedded = window.parent !== window;
const startSignal = new Promise((ok) => {
  window.addEventListener("message", (e) => {
    if (e.source !== window.parent || e.origin !== location.origin || !e.data) return;
    if (e.data.type === "mathpath-occasion-text") setText(e.data.text);
    if (e.data.type === "mathpath-occasion-start") { setText(e.data.text); ok(); }
  });
  if (!embedded) ok();      // inside the app it waits, built and ready, until the app shows it
});
layout(); setText({}); cardAt(0);
await Promise.race([document.fonts.load('80px "Great Vibes"').then(() => document.fonts.load('600 20px "Gabarito"')), new Promise((r) => setTimeout(r, 1500))]);
fitTitle(); document.fonts.ready.then(fitTitle);
try { picture = Q.get("quality") === "film" ? await film() : await live(); }
catch (e) { document.querySelectorAll("canvas").forEach((c) => c.remove()); try { built?.dispose(); built?.forceContextLoss(); } catch (x) { /* gone already */ } TRIALS.push(String(e && e.message)); picture = await film(); }
quality = picture.chosen; window.__occasionQuality = () => ({ ...quality, trials: TRIALS, kind: picture.kind });

if (MANUAL) {
  window.__occasion = { seek: (t) => { now = t; picture.draw(t); cardAt(t); return true; }, text: setText, world: picture.w, end: END, times: T, step: (n) => picture.apply(picture.STEPS.find((s) => s.name === n)) };
  picture.show(); picture.draw(0); post("mathpath-occasion-ready");
} else if (REDUCE) {
  still = true; now = END + 6; picture.draw(now); picture.jump?.(1e3); picture.show(); cardAt(now); post("mathpath-occasion-ready");
  await startSignal; Sound.begin(() => T.title); $("skip").hidden = true; $("continue").focus({ preventScroll: true });
} else {
  picture.draw(0); picture.show(); post("mathpath-occasion-ready");
  window.__occasionTime = () => ({ now, started });
  await startSignal; await Promise.race([Sound.ready, new Promise((r) => setTimeout(r, 500))]);
  let last = 0, focused = false, frames = 0, slow = 0, dbg = null;
  // anything that breaks mid-scene closes it, rather than leaving a frozen picture
  const loop = (ms) => { try { frame(ms); } catch (e) { finish(); } };
  const frame = (ms) => {
    if (closed && !TEXT.after) return;
    if (!started) { started = true; last = ms; Sound.begin(() => now); picture.play?.(); }
    // the picture is the clock: a slow frame slows the motion for a moment, it never skips part of the scene
    const raw = (ms - last) / 1000; last = ms;
    if (!document.hidden && raw > 0 && raw < 0.25) { frames++; if (raw > picture.slowAt) slow++; }
    const film = picture.clock?.();
    if (film !== undefined && !picture.el.ended && !picture.el.paused) now = Math.max(now, film); else now += Math.min(1 / 30, Math.max(0, raw));
    picture.draw(now); cardAt(now); Sound.follow(now);
    if (DEBUG && frames % 15 === 0) { dbg ??= Object.assign(document.body.appendChild(document.createElement("pre")), { style: "position:fixed;left:8px;bottom:8px;margin:0;padding:8px;font:12px monospace;color:#cfe;background:#000b" }); dbg.textContent = `${quality.name} [${TRIALS.join(", ")}] ${frames} frames, ${slow} slow, t ${now.toFixed(1)}`; }
    if (now >= T.actions && !closed) {
      if (!focused) { focused = true; $("continue").focus({ preventScroll: true }); $("skip").textContent = "Close"; if (frames > 120 && slow > frames * 0.5) picture.lighter(); }
      cardSince ??= now; const k = clamp((now - cardSince) / AUTO_CLOSE); $("timer").style.width = `${k * 100}%`; if (k >= 1) return finish();
    }
    requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop);
}
