#!/usr/bin/env node
/*
 * Wraps the quiz data files as a UMD module so the generator can use them in
 * Node and in the offline browser player without any network call:
 *   az-bank.json       the A-Z quiz (26 questions per content level)
 *   science-bank.json  the science sets (PL-4 to MM-2)
 * Run after editing either file:  node lesson_bank/build-quiz-bank.cjs
 * The output, quiz-bank.js, holds answers and hints: it is for the generator
 * and the offline player, never for a student's browser in the portal.
 */
"use strict";
const fs = require("fs");
const path = require("path");
const read = (name) => JSON.parse(fs.readFileSync(path.join(__dirname, name), "utf8"));
const az = read("az-bank.json");
const science = read("science-bank.json");
const body = JSON.stringify({ pack_version: az.pack_version, az: az.questions, science: science.questions });
const out = `(function(root,data){
  if(typeof module==="object"&&module.exports)module.exports=data;
  else root.BrainSmartQuiz=data;
})(globalThis,${body});
`;
fs.writeFileSync(path.join(__dirname, "quiz-bank.js"), out);
console.log(`quiz-bank.js: ${az.questions.length} A-Z and ${science.questions.length} science questions`);
