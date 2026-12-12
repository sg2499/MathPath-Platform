#!/usr/bin/env node
/*
 * Checks every activity the generator makes, for every level and lesson in a
 * range (default 1-40; MM-2 also with --band-start 16, the portal's rule).
 *   node lesson_bank/check-pack.cjs [--lessons 1:40] [--report reference/check-report.json]
 * Exits 1 if anything fails. What it checks is listed in CHECKS below.
 */
"use strict";
const fs = require("fs");
const path = require("path");
const { parseArgs } = require("util");
const bank = require("./worksheet-bank.js");
const knowledge = require("./knowledge.js");

const { values } = parseArgs({ options: { lessons: { type: "string", default: "1:40" }, report: { type: "string" } } });
const [FROM, TO] = values.lessons.split(":").map(Number);
const CHECKS = {
  structure: "Five activities per lesson, five different formats, exactly one knowledge or A-Z slot.",
  ids: "Every activity ID is unique and never reused.",
  options: "Choice option IDs are A, B, C, D in order and match the labels drawn on screen.",
  keys: "Every key answers its own fields: a choice is one of its option IDs, a number is in range, an order uses the right tokens, a typed answer lists its accepted answers.",
  self_score: "Scoring each activity's own answer key gives full marks.",
  letter_alone: "A typed answer that is only the starting letter scores nothing.",
  public_clean: "What students receive holds no answer key, accepted answers, hint or explanation.",
  memory_hidden: "Memory activities hide what was remembered before the answer phase.",
  stroop: "Ink-colour rounds ask for the ink colour.",
  read_aloud: "Bloomers, YLP and PL-1 activities have read-aloud text with no answer in it.",
  timing: "Phases run back to back and the answer window sits inside the activity.",
};
const failures = Object.fromEntries(Object.keys(CHECKS).map((k) => [k, []]));
const fail = (check, where, message) => failures[check].push(`${where}: ${message}`);
const norm = bank.normaliseText;
const MEMORY = /memory|recall|remember/i;

let activities = 0;
const ids = new Set();
const runs = [];
for (const level of bank.levels.map((l) => l.code)) {
  runs.push({ level, options: {} });
  if (level === "MM-2") runs.push({ level, options: { bandStart: 16 }, label: "MM-2 (band from 16)" });
}
for (const run of runs) {
  for (let n = FROM; n <= TO; n++) {
    const set = bank.buildLesson(run.level, String(n), { lessonNumber: n, ...run.options });
    const { manifest } = bank.forPortal(set);
    const where0 = `${run.label || run.level} lesson ${n}`;
    const formats = set.challenges.map((c) => c.format);
    if (set.challenges.length !== 5) fail("structure", where0, "not five activities");
    if (new Set(formats).size !== formats.length) fail("structure", where0, "a format repeats: " + formats.join(", "));
    const slots = set.challenges.filter((c) => knowledge[c.format] || c.format === "az-quiz").length;
    if (slots !== 1) fail("structure", where0, `${slots} knowledge slots`);
    set.challenges.forEach((c, i) => {
      activities++;
      const where = c.id;
      if (!run.options.bandStart) { if (ids.has(c.id)) fail("ids", where, "duplicate ID"); ids.add(c.id); }
      const key = c.key, fields = c.fields || [];
      // options
      for (const f of fields.filter((f) => f.type === "single_choice")) {
        f.options.forEach((o, j) => { if (o.id !== bank.LETTERS[j]) fail("options", where, `option ${j} has ID ${o.id}`); });
        if (c.options) c.options.forEach((o, j) => {
          const name = typeof o === "object" ? o.name : String(o);
          if (f.options[j] && name !== f.options[j].label) fail("options", where, `drawn "${name}" but labelled "${f.options[j].label}"`);
        });
      }
      // keys
      if (key.max_points !== fields.length) fail("keys", where, "max_points is not the number of fields");
      const text = new Set(key.text_fields || []);
      const responses = {};
      for (const f of fields) {
        const want = key.fields[f.id];
        if (want === undefined) { fail("keys", where, `no key for ${f.id}`); continue; }
        if (f.type === "single_choice" && !f.options.some((o) => o.id === want)) fail("keys", where, `${want} is not an option`);
        if (f.type === "integer" && !(Number.isInteger(want) && want >= f.min && want <= f.max)) fail("keys", where, `${want} out of range`);
        if (f.type === "ordered_tokens" && !(Array.isArray(want) && want.length === f.length && want.every((t) => f.tokens.some((k) => k.id === t)))) fail("keys", where, "bad token order");
        if (f.type === "short_text") {
          if (!text.has(f.id)) fail("keys", where, "typed field not in text_fields");
          if (!Array.isArray(want) || !want.length || !want.every((a) => typeof a === "string" && a.trim())) fail("keys", where, "no accepted answers");
          if (f.starts_with && bank.score(key, { [f.id]: f.starts_with }) !== 0) fail("letter_alone", where, "the letter alone scores");
          if (bank.score(key, { [f.id]: f.starts_with ? f.starts_with.toLowerCase() : "" }) !== 0) fail("letter_alone", where, "the lower-case letter scores");
        }
        responses[f.id] = f.type === "short_text" ? want[0] : want;
      }
      if (bank.score(key, responses) !== key.max_points) fail("self_score", where, "its own answers do not score full marks");
      // public data
      const pub = manifest.challenges[i];
      // The scene's "hint" is the on-screen watch hint the pack draws for
      // everyone; no other hint may be there.
      const json = JSON.stringify({ ...pub, scene: pub.scene ? { ...pub.scene, hint: undefined } : undefined });
      for (const word of ['"key"', '"accepted_answers"', '"hint"', '"explanation"', '"answer_key"', '"text_fields"']) if (json.includes(word)) fail("public_clean", where, `public data has ${word}`);
      if (pub.feedback !== undefined) fail("public_clean", where, "public data has the explanation");
      for (const f of fields.filter((f) => f.type === "short_text")) {
        const shown = norm([pub.question, pub.intro, pub.watchHint, pub.scene && pub.scene.caption, pub.spoken_intro].join(" "));
        for (const a of key.fields[f.id]) if (norm(a).length > 1 && ` ${shown} `.includes(` ${norm(a)} `)) fail("public_clean", where, `"${a}" appears on screen`);
      }
      // G6
      if (MEMORY.test(c.skill || "") && c.kind === "worksheet-scene" && c.keep && !c.answerScene) fail("memory_hidden", where, "memory scene stays on screen while answering");
      if (c.format === "ink-colour" && !/ink colour/i.test([c.intro, c.question, c.watchHint].join(" "))) fail("stroop", where, "does not ask for the ink colour");
      // read aloud
      if (["BLM", "YLP", "PL-1"].includes(run.level)) {
        if (!c.spoken_intro) fail("read_aloud", where, "no spoken_intro");
        else if (c.format === "az-quiz" || c.kind === "worksheet-scene") {
          for (const f of fields) {
            const want = key.fields[f.id];
            const words = f.type === "single_choice" ? [f.options.find((o) => o.id === want).label] : f.type === "short_text" ? want : [];
            for (const w of words) if (norm(w).length > 2 && ` ${norm(c.spoken_intro)} `.includes(` ${norm(w)} `)) fail("read_aloud", where, `spoken text says "${w}"`);
          }
        }
      } else if (c.spoken_intro) fail("read_aloud", where, "spoken_intro outside Bloomers/YLP/PL-1");
      // timing
      let t = 0;
      for (const p of c.phases) { if (p.start_ms !== t || p.end_ms <= p.start_ms) fail("timing", where, `phase ${p.name} out of step`); t = p.end_ms; }
      if (t !== c.duration_ms) fail("timing", where, "phases do not end at the duration");
      const w = pub.response_window;
      if (!(w.start_ms >= 0 && w.end_ms > w.start_ms && w.end_ms <= c.duration_ms)) fail("timing", where, "answer window outside the activity");
    });
  }
}
const failed = Object.values(failures).reduce((n, list) => n + list.length, 0);
const report = {
  pack_version: bank.PACK_VERSION, schema_version: bank.VERSION, lessons: `${FROM}-${TO}`,
  levels: bank.levels.map((l) => l.code), activities_checked: activities,
  checks: Object.fromEntries(Object.entries(CHECKS).map(([k, text]) => [k, { rule: text, failures: failures[k].length, examples: failures[k].slice(0, 10) }])),
  result: failed ? "FAIL" : "PASS",
};
if (values.report) { fs.mkdirSync(path.dirname(values.report), { recursive: true }); fs.writeFileSync(values.report, JSON.stringify(report, null, 2) + "\n"); }
for (const [k, v] of Object.entries(report.checks)) console.log(`${v.failures ? "FAIL" : "PASS"}  ${k}: ${v.rule}${v.failures ? " (" + v.failures + ")" : ""}`);
for (const [k, list] of Object.entries(failures)) for (const line of list.slice(0, 5)) console.log("      " + k + " " + line);
console.log(`${activities} activities checked, lessons ${FROM}-${TO}: ${report.result}`);
process.exit(failed ? 1 : 0);
