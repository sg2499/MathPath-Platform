// The engine behind every festival and special-day scene (2026-12-25).
// Everyone is shown the filmed scene, with the live wish, music and buttons on
// top (Shailesh, 31 Dec 2026: "all the cut scenes must play instantly and
// should never lag or be buggy"). Until then a device built the 3D scene and
// measured itself first, and a computer with ordinary graphics waited 6 to 16
// seconds to be told it was too slow. A film starts at once and runs the same
// on every device.
// A world (./<scene>.js) is the studio the film is made in: a three.js scene
// that is a pure function of the time t. It is built only by the tools below.
//
// ?scene=christmas  ?v=<version>
// tools: ?clock=manual (window.__occasion.seek(t)), ?quality=<step> (live 3D), ?debug=1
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

const { T, LOOK, fine = false, easy = false } = (await import(`./looks.js${V}`)).SCENES[SCENE], END = T.actions + 0.7;
for (const k of ["a", "b", "c", "glow", "shade", "veil", "veil2", "ink", "ink2", "fv", "fk", "fh", "fy"]) if (LOOK[k]) document.documentElement.style.setProperty(`--${k}`, LOOK[k]);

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
  const room = document.body.classList.contains("tall") ? innerWidth - 28 : innerWidth * (innerWidth / innerHeight < 1.3 ? 0.42 : 0.47);   // nearly square: the subject stands closer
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
  let buffer = null, src = null, startedAt = 0, offsetAt = 0, playing = false, held = false, clock = null, lastFollow = 0;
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
    hold() { if (playing) { stop(); held = true; } },                       // the film waits for the network: the music waits with it
    resume(t) { if (held) { held = false; if (ctx.state === "running") play(t); } },
    follow(t) { const a = at(), n = performance.now(); if (a !== null && Math.abs(a - t) > 0.18 && t < buffer.duration - 0.2 && n - lastFollow > 2000) { lastFollow = n; play(t); } },
    fadeOut() { if (ctx && playing) { gain.gain.setTargetAtTime(0, ctx.currentTime, 0.09); setTimeout(stop, 600); } },
  };
})();

// ---------------------------------------------------------------------------
// the studio: the live 3D scene, for the tools that film it
// ---------------------------------------------------------------------------
const tall = () => innerWidth / innerHeight < 0.95;

async function studio() {
  const world = await import(`./${SCENE}.js${V}`), DPR = window.devicePixelRatio || 1;
  const base = "../rank/vendor/postprocessing/";
  const [THREE, { EffectComposer }, { RenderPass }, { UnrealBloomPass }, { OutputPass }, { FXAAPass }] = await Promise.all([
    import("three"), import(`${base}EffectComposer.js`), import(`${base}RenderPass.js`), import(`${base}UnrealBloomPass.js`), import(`${base}OutputPass.js`), import(`${base}FXAAPass.js`)]);
  const small = Math.min(screen.width, screen.height) < 600;
  const light = Q.get("detail") === "light" || (Q.get("detail") !== "full" && (small || (navigator.hardwareConcurrency || 4) <= 2 || (navigator.deviceMemory || 4) <= 2));
  const renderer = new THREE.WebGLRenderer({ antialias: false, powerPreference: "high-performance", preserveDrawingBuffer: MANUAL });
  if (!renderer.capabilities.isWebGL2) throw new Error("no webgl2");
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  const canvas = renderer.domElement; canvas.setAttribute("aria-hidden", "true"); document.body.prepend(canvas);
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
  const step = Math.max(0, STEPS.findIndex((s) => s.name === (Q.get("quality") || "high")));
  apply(STEPS[step]); w.update(END);
  try { await renderer.compileAsync(w.scene, w.camera); } catch (e) { renderer.compile(w.scene, w.camera); }
  return { kind: "live", name: STEPS[step].name, draw, fit, w, STEPS, apply };
}

// ---------------------------------------------------------------------------
// the film. The tall one is taken with the wish at 53% of the screen
// (above=0.53); for a longer one it slides up as the wish appears.
// ---------------------------------------------------------------------------
const FILM_FOOT = 0.516;
function filmRoom(el, t) {
  const H = innerHeight, tallness = Math.max(H, innerWidth * 16 / 9);
  const over = above < 1 ? FILM_FOOT * tallness - (tallness - H) / 2 - (above * H - GAP) : 0, k = clamp((t - T.title + 1.6) / 1.4);
  el.style.transform = over > 0 && k > 0 ? `translateY(${(-over * k * k * (3 - 2 * k)).toFixed(1)}px)` : "";
  el.style.maskImage = el.style.webkitMaskImage = over > 0 && k > 0 ? "linear-gradient(#000 80%, transparent 99%)" : ""; // no edge where it has moved up
}
// "fine": also at 60 pictures a second in the newer format, for a device that
// says it plays that with ease; everyone else gets the format everything plays.
// "easy": also small, for a line too slow to bring the full film in time.
const IPHONE = /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.maxTouchPoints > 1 && /Mac/.test(navigator.platform));
async function best(FILM) {
  if (!fine || !navigator.mediaCapabilities?.decodingInfo) return `${FILM}.mp4`;
  const video = { contentType: 'video/mp4; codecs="av01.0.09M.08"', width: tall() ? 810 : 1920, height: tall() ? 1440 : 1080, bitrate: 3e6, framerate: 60 };
  const can = await Promise.race([navigator.mediaCapabilities.decodingInfo({ type: "file", video }).catch(() => null), new Promise((r) => setTimeout(r, 250))]);
  return can?.supported && can.smooth && can.powerEfficient ? `${FILM}-60.mp4` : `${FILM}.mp4`;
}
function reel(src) {
  const el = document.createElement("video"); el.className = "film"; el.muted = true; el.defaultMuted = true; el.playsInline = true; el.setAttribute("playsinline", ""); el.preload = "auto"; el.setAttribute("aria-hidden", "true");
  el.src = new URL(`${src}${V}`, import.meta.url).href; document.body.prepend(el); return el;
}
/**
 * Settles when the film can be played to its end without a stop: true; or false
 * when it could start, but the line is too slow to keep up with it. An iPhone
 * fetches nothing until it is asked to play: so it is asked, and held on its
 * first picture. Saving its battery it may refuse, and then the app's still
 * picture is shown at once.
 */
const REFUSED = "film refused";
const loaded = (el) => new Promise((ok, no) => {
  let timer = 0; const done = (well) => { clearTimeout(nudge); clearTimeout(timer); ok(well); };
  const nudge = setTimeout(() => { if (IPHONE && el.readyState < 3) el.play().then(() => { el.pause(); el.currentTime = 0; done(true); }).catch((e) => { if (e?.name === "NotAllowedError") no(new Error(REFUSED)); }); }, 300);
  el.oncanplaythrough = () => done(true); el.oncanplay = () => { timer ||= setTimeout(() => done(el.readyState >= 4), 800); };
  el.onerror = () => no(new Error("film")); setTimeout(() => no(new Error("film slow")), 25000); el.load();
});
async function film() {
  const DISSOLVE = 1.1;
  const upright = tall(), FILM = `./film/${SCENE}-${upright ? "tall" : "wide"}`;
  let src = await best(FILM), front = reel(src), back = null, turning = 0, first = true, running = false;
  const small = () => { const old = front; src = `${FILM}-easy.mp4`; front = reel(src); old.removeAttribute("src"); old.load(); old.remove(); return loaded(front); };
  // no word of the full film after 2 seconds is a slow line too
  const well = await (easy ? Promise.race([loaded(front).catch((e) => { if (e.message === REFUSED) throw e; return false; }), new Promise((r) => setTimeout(() => r(front.readyState >= 4), 2200))]) : loaded(front));
  if (easy && !well) await small();
  // out of sight, everything waits
  document.addEventListener("visibilitychange", () => { if (!running) return; for (const el of turning ? [front, back] : [front]) if (document.hidden) el.pause(); else el.play().catch(() => {}); });
  const last = () => Math.max(0, (front.duration || END) - 0.05), from = () => Math.min(END + 0.2, last() - DISSOLVE);
  // the wish may be read for longer than the film lasts: the last part of a long film comes round again, one dissolving into the other; a short one holds its last picture
  const round = () => {
    if (!(front.duration > END + 6)) return;
    if (!back) { if (now < T.line) return; back = reel(src); back.style.opacity = 0; $("vignette").before(back); back.onloadedmetadata = () => { back.currentTime = from(); }; return; }
    if (!turning) { if (front.currentTime < last() - DISSOLVE || back.readyState < 3 || back.seeking) return; turning = performance.now(); back.play().catch(() => {}); }
    const k = clamp((performance.now() - turning) / (DISSOLVE * 1000 - 100)); back.style.opacity = k;
    if (k < 1) return;
    turning = 0; first = false; const old = front; front = back; back = old; back.style.opacity = 0; $("vignette").before(back); back.pause(); back.currentTime = from();
  };
  return {
    kind: "film", upright, name: src.replace(FILM, "film"), fit: () => {}, get el() { return front; },
    /** where the film is, while it still tells the time; undefined once the wish has settled */
    clock: () => (first && running && !front.ended && now < END ? front.currentTime : undefined),
    /** the film has run out of what has arrived so far */
    dry: () => first && running && now < END && !front.paused && !front.ended && front.readyState < 3,
    dispose: () => { for (const el of [front, back]) el?.remove(); },
    draw: (t) => { filmRoom(front, t); if (back) filmRoom(back, t); if (running) round(); else if (MANUAL) front.currentTime = Math.min(t, last()); },
    play: () => { running = true; front.play().catch(() => { running = false; if (front.readyState < 2) post("mathpath-occasion-error", { message: REFUSED }); else front.currentTime = last(); }); },   // refused after all: the finished picture, then
    jump: (t) => { front.currentTime = Math.min(t, last()); },
  };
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
document.body.classList.toggle("bright", !!LOOK.ink); document.body.classList.toggle("film", !!LOOK.film);
window.addEventListener("resize", () => { layout(); if (!picture) return; picture.fit(); if (still || !started) picture.draw(now); if (!started) turned(); });
// a phone turned before the scene has begun gets the film of the other shape
let turnedAt = 0;
async function turned() {
  if (picture.kind !== "film" || picture.upright === tall()) return;
  const mine = ++turnedAt, next = await film().catch(() => null);
  if (!next) return; if (started || mine !== turnedAt) return next.dispose();
  picture.dispose(); picture = next; picture.draw(now); if (still) picture.jump(1e3);
}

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
const fonts = Promise.race([document.fonts.load('80px "Great Vibes"').then(() => document.fonts.load('600 20px "Gabarito"')), new Promise((r) => setTimeout(r, 1500))]);
fitTitle(); document.fonts.ready.then(fitTitle);
const STUDIO = MANUAL ? Q.get("quality") !== "film" : !!Q.get("quality") && Q.get("quality") !== "film";
try { [picture] = await Promise.all([STUDIO ? studio() : film(), fonts]); } catch (e) { post("mathpath-occasion-error", { message: String(e && e.message) }); throw e; }
window.__occasionQuality = () => ({ kind: picture.kind, name: picture.name });

if (MANUAL) {
  window.__occasion = { seek: (t) => { now = t; picture.draw(t); cardAt(t); return true; }, text: setText, world: picture.w, end: END, times: T, step: (n) => picture.apply(picture.STEPS.find((s) => s.name === n)) };
  picture.draw(0); post("mathpath-occasion-ready");
} else if (REDUCE) {
  still = true; now = END + 6; picture.draw(now); picture.jump?.(1e3); cardAt(now); post("mathpath-occasion-ready");
  await startSignal; Sound.begin(() => T.title); $("skip").hidden = true; $("continue").focus({ preventScroll: true });
} else {
  picture.draw(0); post("mathpath-occasion-ready");
  window.__occasionTime = () => ({ now, started });
  await startSignal; await Promise.race([Sound.ready, new Promise((r) => setTimeout(r, 500))]);
  let last = 0, focused = false, frames = 0, dryAt = null, dbg = null;
  // anything that breaks mid-scene closes it, rather than leaving a frozen picture
  const loop = (ms) => { try { frame(ms); } catch (e) { finish(); } };
  document.addEventListener("visibilitychange", () => { if (dryAt !== null) dryAt = performance.now(); });
  const frame = (ms) => {
    if (closed && !TEXT.after) return;
    if (!started) { started = true; last = ms; Sound.begin(() => now); picture.play?.(); }
    const raw = clamp((ms - last) / 1000, 0, 1 / 15); last = ms;
    if (!document.hidden) frames++;
    // the network has fallen behind: the music and the words wait with the picture; if it does not catch up, the app shows its still picture
    if (picture.dry?.()) { dryAt ??= ms; if (ms - dryAt > 150) Sound.hold(); if (ms - dryAt > 7000) return post("mathpath-occasion-error", { message: "film stopped" }); return requestAnimationFrame(loop); }
    if (dryAt !== null) { dryAt = null; Sound.resume(now); }
    // the film tells the time: the words follow it smoothly between its pictures, and never go back
    const film = picture.clock?.(), next = now + raw;
    now = film === undefined ? next : Math.max(now, Math.abs(next - film) < 0.1 ? next + (film - next) * 0.15 : film);
    picture.draw(now); cardAt(now); Sound.follow(now);
    if (DEBUG && frames % 15 === 0) { dbg ??= Object.assign(document.body.appendChild(document.createElement("pre")), { style: "position:fixed;left:8px;bottom:8px;margin:0;padding:8px;font:12px monospace;color:#cfe;background:#000b" }); dbg.textContent = `${picture.name} ${frames} frames, t ${now.toFixed(1)}`; }
    if (now >= T.actions && !closed) {
      if (!focused) { focused = true; $("continue").focus({ preventScroll: true }); $("skip").textContent = "Close"; }
      cardSince ??= now; const k = clamp((now - cardSince) / AUTO_CLOSE); $("timer").style.width = `${k * 100}%`; if (k >= 1) return finish();
    }
    requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop);
}
