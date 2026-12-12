#!/usr/bin/env node
/*
 * MathPath Brain Smart: write the platform's content files from the pack.
 *
 * The client's pack (lesson_bank/, kept exactly as supplied) generates every
 * activity deterministically from (content level, lesson ID, lesson number).
 * The portal uses the lesson NUMBER as the lesson ID, which reproduces the
 * pack's own 220 shipped answer keys and videos for Lessons 1-4.
 *
 * Output (one content version):
 *   app/assets/brain_smart/<version>/public/<BAND>.json  what students may see
 *   app/assets/brain_smart/<version>/keys/<BAND>.json    server only
 *   app/assets/brain_smart/<version>/version.json        what was built, checksums
 *
 * Usage (from backend/):
 *   node brain_smart/export_content.cjs --version v1 --lessons 1:40
 *   node brain_smart/export_content.cjs --parity tests/fixtures/brain_smart_score_parity.json
 *   node brain_smart/export_content.cjs --pack /path/to/new/lesson_bank --version v2 --lessons 1:40
 *
 * 2026-12-11 (phase 8, ready for the updated pack):
 *   --pack     read another lesson_bank (the updated pack) instead of ours.
 *   --out      write the version folder somewhere else (a trial run).
 *   MM-2       is built with {lessonNumber, bandStart: 16} so a pack that
 *              restarts A-Z at Master lesson 16 can do so (older packs
 *              ignore the option, so v1 is unchanged).
 *   Practice   if the pack offers a practice library (practiceLibrary(level),
 *              or A-Z / science JSON data files in lesson_bank/), it is
 *              written to practice/<BAND>.json and practice_keys/<BAND>.json.
 *   The pack's own version string (PACK_VERSION / packVersion) goes into
 *   version.json.
 */
"use strict";
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const { parseArgs } = require("util");

const PACK_ARG = process.argv.indexOf("--pack");
const PACK_DIR = path.resolve(PACK_ARG > -1 ? process.argv[PACK_ARG + 1] : path.join(__dirname, "lesson_bank"));
const bank = require(path.join(PACK_DIR, "worksheet-bank.js"));
const classic = require(path.join(PACK_DIR, "challenges.js"));

const BANDS = bank.levels.map((level) => level.code);
const MM_TWO_FROM_LESSON = 16;

function lessonOptions(band, lesson) {
  return band === "MM-2" ? { lessonNumber: lesson, bandStart: MM_TWO_FROM_LESSON } : { lessonNumber: lesson };
}

function sha256(text) {
  return crypto.createHash("sha256").update(text).digest("hex");
}

function packChecksum() {
  const dir = PACK_DIR;
  const hash = crypto.createHash("sha256");
  for (const name of fs.readdirSync(dir).sort()) {
    if (!fs.statSync(path.join(dir, name)).isFile()) continue;
    hash.update(name);
    hash.update(fs.readFileSync(path.join(dir, name)));
  }
  return hash.digest("hex");
}

function buildBand(band, from, to) {
  const publicLessons = [];
  const keyLessons = [];
  for (let lesson = from; lesson <= to; lesson += 1) {
    const set = bank.buildLesson(band, String(lesson), lessonOptions(band, lesson));
    const { manifest, answer_key: key } = bank.forPortal(set);
    publicLessons.push({
      lesson_number: lesson,
      challenges: manifest.challenges.map((c) => ({
        id: c.id,
        sheet: c.worksheet_number,
        format: c.format,
        title: c.title,
        skill: c.skill,
        duration_ms: c.duration_ms,
        response_window: c.response_window,
        max_points: key.challenges[c.id].max_points,
        data: c,
      })),
    });
    keyLessons.push({
      lesson_number: lesson,
      keys: key.challenges,
    });
  }
  return { publicLessons, keyLessons };
}

function exportVersion(version, from, to) {
  const outArg = process.argv.indexOf("--out");
  const root = outArg > -1 ? path.resolve(process.argv[outArg + 1], version) : path.join(__dirname, "..", "app", "assets", "brain_smart", version);
  fs.mkdirSync(path.join(root, "public"), { recursive: true });
  fs.mkdirSync(path.join(root, "keys"), { recursive: true });
  const files = {};
  let count = 0;
  for (const band of BANDS) {
    const { publicLessons, keyLessons } = buildBand(band, from, to);
    const publicText = JSON.stringify({ schema_version: bank.VERSION, band, lessons: publicLessons });
    const keyText = JSON.stringify({ schema_version: bank.VERSION, band, lessons: keyLessons });
    // The public file must never carry an answer: a cheap structural check.
    for (const lesson of publicLessons) {
      for (const item of lesson.challenges) {
        if (item.data.key !== undefined) throw new Error("key leaked into public data: " + item.id);
      }
    }
    fs.writeFileSync(path.join(root, "public", band + ".json"), publicText + "\n");
    fs.writeFileSync(path.join(root, "keys", band + ".json"), keyText + "\n");
    files[band] = { public: sha256(publicText + "\n"), keys: sha256(keyText + "\n") };
    count += publicLessons.reduce((n, lesson) => n + lesson.challenges.length, 0);
  }
  const practiceBands = exportPractice(root, files);
  const meta = {
    version,
    schema_version: bank.VERSION,
    pack_version: bank.PACK_VERSION || bank.packVersion || null,
    program: "MathPath Brain Smart",
    pack: PACK_ARG > -1 ? PACK_DIR : "MathPath_Brain_Smart_WhatsApp_Complete (lesson_bank as supplied)",
    pack_checksum: packChecksum(),
    lessons: { from, to },
    bands: BANDS,
    practice_bands: practiceBands,
    items: count,
    files,
  };
  fs.writeFileSync(path.join(root, "version.json"), JSON.stringify(meta, null, 2) + "\n");
  console.log(count + " activities written to " + root);
}

// ---------------------------------------------------------------- practice library
// The requirements (11 Dec) ask for the full A-Z alphabet per level and the
// science sets, each question with: id, level, letter, prompt, answer_type,
// options, accepted_answers, display_letter, hint, explanation, topic, skill,
// region, image, timing_ms, max_points, facts_as_of, review. A pack may offer
// them through practiceLibrary(level) or as JSON data files; both are read.
const KEY_ONLY = ["accepted_answers", "answer", "answers", "hint", "explanation", "correct", "key"];

function practiceRecords() {
  const records = [];
  for (const name of fs.readdirSync(PACK_DIR).sort()) {
    if (!name.endsWith(".json")) continue;
    let data;
    try { data = JSON.parse(fs.readFileSync(path.join(PACK_DIR, name), "utf8")); } catch { continue; }
    const list = Array.isArray(data) ? data : Array.isArray(data.questions) ? data.questions : Array.isArray(data.items) ? data.items : [];
    for (const item of list) {
      if (item && typeof item === "object" && item.id && item.prompt && (item.accepted_answers || item.answer !== undefined)) records.push(item);
    }
  }
  return records;
}

function setOf(item) {
  const prefix = String(item.id).split(":")[0].replace(/\d+$/, "").toLowerCase();
  if (prefix === "az" || item.letter) return { code: "AZ", title: "A to Z" };
  if (prefix === "sci" || /science|physics|chemistry|biology|earth/i.test(String(item.topic || ""))) return { code: "SCIENCE", title: "Science" };
  return { code: prefix.toUpperCase() || "QUIZ", title: item.set_title || "Quiz" };
}

function practiceItem(item) {
  // A schema 4 pack builds the question exactly as it builds an A-Z activity
  // (picture options, starting letter, typed-answer key fields).
  if (typeof bank.quizChallenge === "function") {
    const kind = String(item.id).startsWith("sci") ? "science" : "az";
    const ch = bank.quizChallenge(item, kind);
    const data = {
      id: item.id, level: item.level, letter: item.letter || null, display_letter: Boolean(item.display_letter),
      prompt: item.prompt, topic: item.topic || null, skill: item.skill || null, region: item.region || null,
      image: item.image || null, ...(ch.options ? { options: ch.options } : {}), fields: ch.fields,
    };
    const key = { fields: ch.correct, hint: item.hint || null, explanation: item.explanation || null, max_points: ch.fields.length };
    if (ch.textFields) key.text_fields = ch.textFields;
    return { data, key };
  }
  const type = item.answer_type || (item.options ? "single_choice" : "short_text");
  const field = { id: "answer", type, prompt: item.prompt };
  if (type === "single_choice") field.options = (item.options || []).map((o) => ({ id: String(o.id), label: String(o.label) }));
  if (type === "short_text") field.max_length = item.max_length || 30;
  if (type === "integer") { field.min = item.min ?? 0; field.max = item.max ?? 9999; }
  const data = {
    id: item.id,
    level: item.level,
    letter: item.letter || null,
    display_letter: Boolean(item.display_letter),
    prompt: item.prompt,
    topic: item.topic || null,
    skill: item.skill || null,
    region: item.region || null,
    image: item.image || null,
    diagram: item.diagram || null,
    timing_ms: item.timing_ms || null,
    fields: [field],
  };
  const accepted = item.accepted_answers !== undefined ? item.accepted_answers : item.answer;
  const key = {
    fields: { answer: type === "short_text" ? [].concat(accepted) : accepted },
    hint: item.hint || null,
    explanation: item.explanation || null,
    max_points: item.max_points || 1,
  };
  return { data, key };
}

function exportPractice(root, files) {
  const byBand = {};
  const add = (band, set, raw) => {
    const built = practiceItem(raw);
    for (const word of KEY_ONLY) {
      if (built.data[word] !== undefined) throw new Error("practice answer leaked into public data: " + raw.id);
    }
    if (JSON.stringify(built.data).includes('"text_fields"')) throw new Error("practice key leaked into public data: " + raw.id);
    const target = (byBand[band] ||= { sets: {}, keys: {} });
    const bucket = (target.sets[set.code] ||= { code: set.code, title: set.title, items: [] });
    bucket.items.push({ id: raw.id, position: bucket.items.length, label: raw.letter || null, topic: raw.topic || null, skill: raw.skill || null, data: built.data });
    target.keys[raw.id] = built.key;
  };
  if (typeof bank.practiceLibrary === "function") {
    for (const band of BANDS) {
      const library = bank.practiceLibrary(band) || {};
      for (const set of library.sets || []) for (const raw of set.items || []) add(band, { code: set.code, title: set.title || set.code }, raw);
    }
  } else {
    for (const raw of practiceRecords()) if (raw.level) add(raw.level, setOf(raw), raw);
  }
  const bands = Object.keys(byBand);
  if (!bands.length) return [];
  fs.mkdirSync(path.join(root, "practice"), { recursive: true });
  fs.mkdirSync(path.join(root, "practice_keys"), { recursive: true });
  for (const band of bands) {
    const publicText = JSON.stringify({ band, sets: Object.values(byBand[band].sets) }) + "\n";
    const keyText = JSON.stringify({ band, items: byBand[band].keys }) + "\n";
    fs.writeFileSync(path.join(root, "practice", band + ".json"), publicText);
    fs.writeFileSync(path.join(root, "practice_keys", band + ".json"), keyText);
    files["practice:" + band] = { public: sha256(publicText), keys: sha256(keyText) };
  }
  console.log(Object.values(byBand).reduce((n, b) => n + Object.keys(b.keys).length, 0) + " practice questions written for " + bands.join(", "));
  return bands;
}

// Responses the Python marking must score exactly as the pack's score() does:
// the right answer, wrong ones, partial two-part answers, empty, wrong types.
function parityCases(from, to) {
  const cases = [];
  for (const band of BANDS) {
    for (let lesson = from; lesson <= to; lesson += 1) {
      const set = bank.buildLesson(band, String(lesson), lessonOptions(band, lesson));
      const { manifest, answer_key: key } = bank.forPortal(set);
      for (const c of manifest.challenges) {
        const k = key.challenges[c.id];
        const fieldDefs = Object.fromEntries(c.fields.map((f) => [f.id, f]));
        const text = new Set(k.text_fields || []);
        const right = Object.fromEntries(Object.entries(k.fields).map(([n, e]) => [n, text.has(n) ? e[0] : e]));
        const tries = [right, {}];
        const wrong = {};
        for (const [name, expected] of Object.entries(k.fields)) {
          const def = fieldDefs[name] || {};
          if (text.has(name)) {
            // Typed answers: variants, case, spaces, punctuation, a leading
            // article, the letter alone, empty, and a near miss.
            wrong[name] = "zzzz";
            for (const v of expected) tries.push({ ...right, [name]: v });
            tries.push({ ...right, [name]: "  THE " + expected[0].toUpperCase() + "!  " });
            tries.push({ ...right, [name]: def.starts_with || expected[0][0] });
            tries.push({ ...right, [name]: "" });
            tries.push({ ...right, [name]: expected[0].slice(0, -1) });
            tries.push({ ...right, [name]: expected });
            continue;
          }
          if (Array.isArray(expected)) {
            wrong[name] = expected.slice().reverse();
            tries.push({ ...right, [name]: expected.slice(0, -1) });
            tries.push({ ...right, [name]: expected.map(String) });
          } else if (typeof expected === "number") {
            wrong[name] = expected + 1;
            tries.push({ ...right, [name]: String(expected) });
            tries.push({ ...right, [name]: expected === 1 ? true : expected });
          } else {
            const other = (def.options || []).map((o) => o.id).find((id) => id !== expected) || "Z";
            wrong[name] = other;
            tries.push({ ...right, [name]: expected.toLowerCase() });
          }
        }
        tries.push(wrong);
        const names = Object.keys(k.fields);
        if (names.length > 1) tries.push({ [names[0]]: right[names[0]] });
        for (const responses of tries) {
          cases.push({ id: c.id, key: k.fields, ...(k.text_fields ? { text_fields: k.text_fields } : {}), responses, points: classic.score(k, responses) });
        }
      }
    }
  }
  return cases;
}

function main() {
  const { values } = parseArgs({
    options: {
      version: { type: "string" },
      pack: { type: "string" },
      out: { type: "string" },
      lessons: { type: "string", default: "1:40" },
      parity: { type: "string" },
    },
  });
  const match = values.lessons.match(/^(\d+):(\d+)$/);
  if (!match) throw new Error("Use --lessons FROM:TO, for example 1:40.");
  const from = Number(match[1]);
  const to = Number(match[2]);
  if (values.parity) {
    const cases = parityCases(from, to);
    fs.writeFileSync(values.parity, JSON.stringify({ schema_version: bank.VERSION, cases }) + "\n");
    console.log(cases.length + " marking cases written to " + values.parity);
    return;
  }
  if (!values.version) throw new Error("Use --version, for example --version v1.");
  exportVersion(values.version, from, to);
}

main();
