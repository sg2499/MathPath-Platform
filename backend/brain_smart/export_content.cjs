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
 */
"use strict";
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const { parseArgs } = require("util");

const bank = require("./lesson_bank/worksheet-bank.js");
const classic = require("./lesson_bank/challenges.js");

const BANDS = bank.levels.map((level) => level.code);

function sha256(text) {
  return crypto.createHash("sha256").update(text).digest("hex");
}

function packChecksum() {
  const dir = path.join(__dirname, "lesson_bank");
  const hash = crypto.createHash("sha256");
  for (const name of fs.readdirSync(dir).sort()) {
    hash.update(name);
    hash.update(fs.readFileSync(path.join(dir, name)));
  }
  return hash.digest("hex");
}

function buildBand(band, from, to) {
  const publicLessons = [];
  const keyLessons = [];
  for (let lesson = from; lesson <= to; lesson += 1) {
    const set = bank.buildLesson(band, String(lesson), { lessonNumber: lesson });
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
  const root = path.join(__dirname, "..", "app", "assets", "brain_smart", version);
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
  const meta = {
    version,
    schema_version: bank.VERSION,
    program: "MathPath Brain Smart",
    pack: "MathPath_Brain_Smart_WhatsApp_Complete (lesson_bank as supplied)",
    pack_checksum: packChecksum(),
    lessons: { from, to },
    bands: BANDS,
    items: count,
    files,
  };
  fs.writeFileSync(path.join(root, "version.json"), JSON.stringify(meta, null, 2) + "\n");
  console.log(count + " activities written to " + root);
}

// Responses the Python marking must score exactly as the pack's score() does:
// the right answer, wrong ones, partial two-part answers, empty, wrong types.
function parityCases(from, to) {
  const cases = [];
  for (const band of BANDS) {
    for (let lesson = from; lesson <= to; lesson += 1) {
      const set = bank.buildLesson(band, String(lesson), { lessonNumber: lesson });
      const { manifest, answer_key: key } = bank.forPortal(set);
      for (const c of manifest.challenges) {
        const k = key.challenges[c.id];
        const fieldDefs = Object.fromEntries(c.fields.map((f) => [f.id, f]));
        const right = { ...k.fields };
        const tries = [right, {}];
        const wrong = {};
        for (const [name, expected] of Object.entries(k.fields)) {
          const def = fieldDefs[name] || {};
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
          cases.push({ id: c.id, key: k.fields, responses, points: classic.score(k, responses) });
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
