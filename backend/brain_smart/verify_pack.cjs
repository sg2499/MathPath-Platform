#!/usr/bin/env node
/*
 * Check an updated Brain Smart pack against what we asked for (the
 * "Requirements for the Updated Pack", 11 Dec 2026) before it is exported.
 * Nothing is written to the repo; the trial export goes to a temp folder.
 *
 * Usage (from backend/):
 *   node brain_smart/verify_pack.cjs --pack /path/to/new/lesson_bank --base /path/to/previous/lesson_bank
 *
 * Each line is PASS, WARN (ask the pack's author) or FAIL (do not import).
 * Exits 1 when anything fails.
 */
"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");
const { execFileSync } = require("child_process");
const { parseArgs } = require("util");

const { values } = parseArgs({ options: { pack: { type: "string" }, base: { type: "string" }, lessons: { type: "string", default: "1:40" } } });
if (!values.pack || !values.base) {
  console.error("Usage: node brain_smart/verify_pack.cjs --pack <new lesson_bank> --base <previous lesson_bank>");
  process.exit(2);
}
const PACK = path.resolve(values.pack);
const OURS = path.resolve(values.base);
const [FROM, TO] = values.lessons.split(":").map(Number);
// Activities show a watch hint on screen, so "hint" is only a leak in practice.
const KEY_WORDS = { public: ["accepted_answers", "answer_key", "explanation"], practice: ["accepted_answers", "answer_key", "explanation", "hint"] };

let failed = 0;
function report(status, text, detail) {
  if (status === "FAIL") failed += 1;
  console.log(status.padEnd(5) + text);
  for (const line of (detail || []).slice(0, 10)) console.log("       " + line);
  if (detail && detail.length > 10) console.log("       ... and " + (detail.length - 10) + " more");
}

function load(dir) {
  return {
    bank: require(path.join(dir, "worksheet-bank.js")),
    knowledge: fs.existsSync(path.join(dir, "knowledge.js")) ? require(path.join(dir, "knowledge.js")) : {},
  };
}

// 1. Files
const files = fs.readdirSync(PACK);
const missing = ["worksheet-bank.js", "challenges.js"].filter((name) => !files.includes(name));
if (missing.length) {
  report("FAIL", "Pack files missing: " + missing.join(", "));
  process.exit(1);
}
const packRoot = path.dirname(PACK);
report(files.some((name) => /^changelog/i.test(name)) || fs.existsSync(path.join(packRoot, "CHANGELOG.md")) ? "PASS" : "WARN", "CHANGELOG in the pack");

const ours = load(OURS);
const theirs = load(PACK);
report("PASS", "Pack loads (schema " + theirs.bank.VERSION + ", pack version " + (theirs.bank.PACK_VERSION || theirs.bank.packVersion || "not given") + ")");

// 2. Levels
const ourBands = ours.bank.levels.map((level) => level.code);
const theirBands = theirs.bank.levels.map((level) => level.code);
const lost = ourBands.filter((band) => !theirBands.includes(band));
report(lost.length ? "FAIL" : "PASS", "Every current content level is still there", lost.map((band) => "missing " + band));
report(theirBands.includes("BLM") ? "PASS" : "WARN", "Bloomers (BLM) content level");
const extra = theirBands.filter((band) => !ourBands.includes(band) && band !== "BLM");
if (extra.length) report("WARN", "Levels the portal does not map yet: " + extra.join(", "));

// 3. Existing activities unchanged, except the general-knowledge slot
// The read-aloud text is an allowed addition (Bloomers, YLP, PL-1).
function strip(challenge) {
  const copy = JSON.parse(JSON.stringify(challenge));
  delete copy.id;
  delete copy.spoken_intro;
  return JSON.stringify(copy);
}
function formatOf(challenge) {
  return String(challenge.id || "").split(":").pop();
}
const changed = [];
const knowledgeChanged = [];
for (const band of ourBands.filter((code) => theirBands.includes(code))) {
  for (let lesson = FROM; lesson <= TO; lesson += 1) {
    const options = { lessonNumber: lesson };
    const before = ours.bank.buildLesson(band, String(lesson), options).challenges;
    const after = theirs.bank.buildLesson(band, String(lesson), options).challenges;
    for (let sheet = 0; sheet < before.length; sheet += 1) {
      if (after[sheet] && strip(before[sheet]) === strip(after[sheet])) continue;
      const where = band + " lesson " + lesson + " sheet " + (sheet + 1) + " (" + formatOf(before[sheet]) + " -> " + (after[sheet] ? formatOf(after[sheet]) : "gone") + ")";
      (ours.knowledge[formatOf(before[sheet])] ? knowledgeChanged : changed).push(where);
    }
  }
}
report(changed.length ? "FAIL" : "PASS", "Activities other than general knowledge are unchanged (lessons " + FROM + "-" + TO + ")", changed);
report("PASS", knowledgeChanged.length + " general-knowledge activities changed (allowed)");

// 4. Master lesson 16 restart
const plain = JSON.stringify(theirs.bank.buildLesson("MM-2", "16", { lessonNumber: 16 }).challenges.map(strip));
const restarted = JSON.stringify(theirs.bank.buildLesson("MM-2", "16", { lessonNumber: 16, bandStart: 16 }).challenges.map(strip));
report(plain === restarted ? "WARN" : "PASS", "MM-2 honours bandStart 16 (the A-Z restart at Master lesson 16)");

// 5. Read-aloud for the youngest levels
for (const band of ["BLM", "YLP", "PL-1"].filter((code) => theirBands.includes(code))) {
  const challenges = theirs.bank.buildLesson(band, "1", { lessonNumber: 1 }).challenges;
  const spoken = challenges.filter((challenge) => JSON.stringify(challenge).includes("spoken_intro")).length;
  report(spoken === challenges.length ? "PASS" : "WARN", band + " lesson 1 activities with spoken_intro: " + spoken + "/" + challenges.length);
}

// 6. Trial export: no answers in what students see, and the practice library
const out = fs.mkdtempSync(path.join(os.tmpdir(), "bs-verify-"));
try {
  execFileSync("node", [path.join(__dirname, "export_content.cjs"), "--pack", PACK, "--out", out, "--version", "vcheck", "--lessons", FROM + ":" + TO], { stdio: "pipe" });
  const root = path.join(out, "vcheck");
  const leaks = [];
  for (const folder of ["public", "practice"]) {
    if (!fs.existsSync(path.join(root, folder))) continue;
    for (const name of fs.readdirSync(path.join(root, folder))) {
      const text = fs.readFileSync(path.join(root, folder, name), "utf8");
      for (const word of KEY_WORDS[folder]) if (text.includes('"' + word + '"')) leaks.push(folder + "/" + name + " has " + word);
    }
  }
  report(leaks.length ? "FAIL" : "PASS", "No answers, hints or explanations in what students see", leaks);
  const meta = JSON.parse(fs.readFileSync(path.join(root, "version.json"), "utf8"));
  const bands = meta.practice_bands || [];
  report(bands.length ? "PASS" : "WARN", "Practice library: " + (bands.length ? bands.join(", ") : "none found"));
  for (const band of bands) {
    const library = JSON.parse(fs.readFileSync(path.join(root, "practice", band + ".json"), "utf8"));
    const keys = JSON.parse(fs.readFileSync(path.join(root, "practice_keys", band + ".json"), "utf8")).items;
    const sets = library.sets.map((set) => set.code + " " + set.items.length);
    const az = library.sets.find((set) => set.code === "AZ");
    const letters = new Set(az ? az.items.map((item) => String(item.label || "").toUpperCase()) : []);
    report(letters.size === 26 ? "PASS" : "WARN", band + ": " + sets.join(", ") + " (A-Z letters " + letters.size + "/26)");
    const thin = Object.entries(keys).filter(([, key]) => !key.hint || !key.explanation).map(([id]) => id + " has no hint or explanation");
    if (thin.length) report("WARN", band + ": questions missing a hint or explanation", thin);
  }
} catch (error) {
  report("FAIL", "Trial export failed: " + String(error.stderr || error.message).split("\n")[0]);
} finally {
  fs.rmSync(out, { recursive: true, force: true });
}

// 7. Short-answer rule test vectors and the Number Quest module
const refDir = path.join(packRoot, "reference");
const vectors = files.find((name) => /short.?text.*\.json$/i.test(name)) ||
  (fs.existsSync(path.join(refDir, "short-text-vectors.json")) ? "../reference/short-text-vectors.json" : undefined);
report(vectors ? "PASS" : "WARN", "Short-answer test vectors" + (vectors
  ? ": run BRAIN_SMART_SHORT_TEXT_VECTORS=" + path.join(PACK, vectors) + " python -m pytest tests/test_brain_smart_practice.py -k vectors"
  : " not found"));
const quest = files.find((name) => /number.?quest.*\.(c?js)$/i.test(name));
if (quest) {
  const module_ = require(path.join(PACK, quest));
  const ok = ["createBoard", "tap", "render", "results"].every((fn) => typeof module_[fn] === "function");
  const a = JSON.stringify(module_.createBoard("check", "PL-2")), b = JSON.stringify(module_.createBoard("check", "PL-2"));
  report(ok && a === b ? "PASS" : "FAIL", "Number Quest module has createBoard, tap, render, results and is deterministic");
}
report(quest ? "PASS" : "WARN", "Number Quest module" + (quest ? ": " + quest : " not found"));

console.log(failed ? "\n" + failed + " check(s) failed: do not import this pack yet." : "\nNo failures. Read any WARN lines before exporting.");
process.exit(failed ? 1 : 0);
