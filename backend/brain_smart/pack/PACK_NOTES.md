# MathPath Brain Smart: pack bs4-2026-12-11

This pack answers *MathPath Brain Smart: requirements for the updated pack* (11 December 2026), which applies the decisions in *MathPath Brain Smart Developer Responses* (26 November 2026). Each section below follows the requirements in order. Every file change is listed in `CHANGELOG.md`.

## Delivery and compatibility

- **Layout.** The layout is the same: `lesson_bank/`, `portal/`, `lesson_videos/` and `videos/`. `CHANGELOG.md` and `reference/` are new.
- **Versions.** The schema version is 4. The pack version string is `bs4-2026-12-11`. `worksheet-bank.js` exports it as `PACK_VERSION`, and it is written into every lesson set, manifest and answer-key file (`pack_version`).
- **Existing activities.** Every activity from schema 3 is unchanged: same challenge ID (still `bs3:…`), scene, options, key and timings.
  - The only slot that changes by design is the knowledge slot of lessons 1–26, which now takes the A–Z question.
  - Bloomers, YLP and PL-1 activities gain one added field, `spoken_intro`.
  - `lesson_bank/check-pack.cjs` and the CHANGELOG list these changes. The CHANGELOG lists the 44 changed lesson 1–4 slots by ID.
  - Checked: 3,300 activities (11 levels × lessons 1–60). 3,014 are identical to schema 3, and the 286 knowledge slots of lessons 1–26 became A–Z.
- **New IDs.** These IDs are stable and never reused:
  - A–Z questions: `az1:<LEVEL>:<LETTER>`, for example `az1:PL-2:A`.
  - Science questions: `sci1:<LEVEL>:<NNN>`, for example `sci1:IM-1:014`.
  - A–Z activities: `bs4:<LEVEL>:<LESSON>:sheet<N>:az1-<LETTER>`.
- **Interfaces.** `buildLesson(level, lessonId, {lessonNumber})`, `forPortal(set)`, `score(key, responses)` and `render(ctx, challenge, ms, logo)` keep their signatures. The new options are optional: `bandStart` and `sheets` in `buildLesson`, and `text_fields` in a key.
- **Keys stay separate.**
  - A manifest never holds a key, accepted answers, a hint or an explanation.
  - The renderer draws every activity from the public data alone.
  - The scene's `hint` is the on-screen watch hint that every student sees ("The question stays on screen while you answer."). It is not a practice hint.
  - `check-pack.cjs` tests all of this on every activity.
- **Self-contained.** The pack uses UMD modules as before. It makes no network calls, adds no new browser dependency, and runs on Node 20 or later. The quiz data is in JSON data files, and `quiz-bank.js` wraps them for the browser (see `build-quiz-bank.cjs`).
- **Assets and rights.** See `ASSETS.md`.
- **Videos.**
  - The 44 lesson 1–4 slots that changed are re-rendered with the pack's own pipeline (`export.cjs --mp4-missing`): 540 × 960, 20 fps, H.264, silent AAC. Their old clips are removed.
  - Bloomers lessons 1–4 get 20 new clips.
  - The other 176 clips are the original files, byte for byte.

## A–Z quiz bank

`lesson_bank/az-bank.json` holds 312 questions. That is the 286 required (26 for each of the 11 content levels) plus 26 for Bloomers.

- **Fields.** Every question has these fields:
  - `id`, `level`, `letter`, `prompt` and `answer_type` (`short_text`, `single_choice` or `integer`);
  - `options` (A–D IDs with labels, for choices);
  - `accepted_answers` (key only);
  - `display_letter`, plus `hint` and `explanation` (key only);
  - `topic`, `skill`, `region` (India or World) and `image` (an emoji, drawn with the device's emoji font);
  - `timing_ms` (`read_ms`, `answer_ms`), `max_points` (1);
  - `facts_as_of` (2026-12-11), and `review` (see Content quality).
- **Facts.** The questions use stable facts only, with no undated current affairs. A dated past event, such as Chandrayaan-3 in 2023, is stated with its year.
- **Ages.** The assumed ages are these. Please correct them if a level's learners differ.

  | Level | Assumed age |
  | --- | --- |
  | BLM | 4–5 |
  | YLP | 5–6 |
  | PL-1 | 6–7 |
  | PL-2 | 7 |
  | PL-3 | 7–8 |
  | PL-4 | 8–9 |
  | IM-1 | 9–10 |
  | IM-2, IM-3 | 10–11 |
  | IM-4 | 11 |
  | MM-1 | 11–12 |
  | MM-2 | 12–13 |

- **Answer types by age.**
  - Bloomers: picture choices only (letter sounds, all four options are pictures).
  - YLP and PL-1: choices only, most with pictures. The letter shown is a clue: the answer starts with it.
  - PL-2 to MM-2: typed answers (the letter shown is a clue), number answers, and choices. When a choice question shows the letter, every option starts with it, so the letter gives nothing away.
  - X uses an "ends with X" or X-themed question where a word starting with X would not suit the age.
- **Accepted answers.** They hold the main answer plus listed variants: spelling variants (aluminium and aluminum), common names (Bengaluru and Bangalore), plurals where natural, and short forms (CO2, ISRO, UN). A leading "the", "a" or "an" never needs listing, because the rule removes it.
- **The A–Z scene.**
  - It shows the pack's look and timer.
  - The starting letter appears as a large tile when `display_letter` is true, with the question's picture beside it and the topic as a caption.
  - The question stays on screen through the answer phase.
  - The answer area shows the A–D options, a number box, or a typing box. The typing box shows the starting letter and one plain writing line, which never hints at the answer's length.
- **After Z.** Lessons 27 onwards keep the schema 3 general-knowledge topic in the slot, which is the existing reviewed GK.

## Science sets

`lesson_bank/science-bank.json` holds 140 questions: 20 for each level, with IDs `sci1:<LEVEL>:001` to `020`.

| Level | Strand | Answer types |
| --- | --- | --- |
| PL-4 | Everyday science | choice, typed, number |
| IM-1 | Physics | choice, typed, number |
| IM-2 | Chemistry | choice, typed, number |
| IM-3 | Biology | choice, typed, number |
| IM-4 | Earth and space | choice, typed, number |
| MM-1 | Applied science and evidence | choice, typed, number |
| MM-2 | Applied science and evidence | choice, typed, number |

- **Checks.** Every question was written for the level's age, reading level and the knowledge a child of that age normally has, not only for the abacus level.
- **Diagrams.** No science question uses a diagram, so none needs to stay on screen. Pictures are emoji.
- **Timings.** They are the same as the A–Z timings for the level (see Timings).

## Short-text answers and grading

**Field (public):**

```json
{"id":"answer","type":"short_text","prompt":"…","max_length":30,
 "allowed":"letters, digits, spaces, hyphen, apostrophe","starts_with":"B"}
```

`starts_with` appears only when the letter is shown. The key (server only) is `{"fields":{"answer":["banana","bananas"]},"text_fields":["answer"],"feedback":"…","max_points":1}`.

**Normalisation rule** (`normaliseText` and `textMatches` in `challenges.js`, applied in order to the response and to every accepted answer):

1. Accents removed: NFKD, then every combining mark dropped ("Café" becomes "cafe").
2. Lower case.
3. Every character that is not a letter, a digit or an underscore becomes a space. So punctuation, hyphens and apostrophes count as spaces: "o'clock" is "o clock" and "X-ray" is "x ray".
4. Runs of spaces become one space, and spaces at either end are removed.
5. One leading "the ", "a " or "an " is removed, if anything follows it.

**Matching.** A response scores when it equals any accepted answer after the rule.

- Singular and plural forms match only when both are listed. There is no plural rule.
- A response of one character never scores, unless an accepted answer is itself one character. So the starting letter alone never scores, and neither does an empty answer.
- Spelling slips are not accepted unless listed.

**`score()`** grades `short_text` with this rule for every field named in the key's `text_fields`, and grades every other type exactly as before. The MathPath server implements the same rule. It is checked against all 2,171 vectors and every score test: no disagreements.

**Test vectors.** `reference/short-text-vectors.json` holds 2,171 vectors, between 177 and 278 for each level that has typed answers. They cover the main answer, every variant, capitals and extra spaces, repeated spaces, punctuation, a leading "the", a wrong answer, the letter alone, an empty answer, and a spelling slip. BLM, YLP and PL-1 have no typed answers by design (picture choices for young learners), so they have no vectors. The rule is the same at every level.

## Scheduling in the generator

All of these rules live inside `buildLesson`. The same inputs always give the same five activities.

1. **Five different activities per lesson.** Today's rotation is unchanged for every level. Each level has its own list, and Bloomers has its own picture-only list.
2. **The knowledge slot.** Each lesson has exactly one, and its sheet position rotates as in schema 3. The other four activities are unchanged.
3. **A–Z in that slot.** Lesson *n* takes letter *n*: lesson 1 = A, lesson 2 = B, through to lesson 26 = Z. The exact rule is `letter = ALPHABET[lessonNumber − bandStart]` when `0 ≤ lessonNumber − bandStart < 26`, and `bandStart` defaults to 1.
4. **MM-2 band.** Build MM-2 inside MM-L1 with `{lessonNumber: n, bandStart: 16}`: lesson 16 is A and lesson 30 is O, while the lesson number stays 16 to 30. MM-1 covers MM-L1 lessons 1–15 (A to O).
5. **After Z.** From lesson 27 (and for any lesson before `bandStart`), the slot keeps its reviewed schema 3 general-knowledge topic, unchanged. Levels with up to 40 lessons therefore get Z at lesson 26, then GK for lessons 27–40.
6. **Science.** It is optional practice only (enrichment, G6). Science questions never appear in the scored schedule.
7. **Practice library.** `practiceLibrary(level)` returns every A–Z question of the level (all 26) and, from PL-4, the level's science set, with hints and explanations. Practice is never scored and never uses up the scored attempt.
8. **The 20 GK banks.** They stay as the after-Z pool, used in lessons 27 onwards exactly as in schema 3. None is retired, and they are not part of the practice library.
9. **A lesson with fewer DPS.** Pass `{sheets: n}` (1 to 5). The knowledge slot is never dropped: if its position is past sheet *n*, it moves to sheet *n*. Every current MathPath lesson has at least 5 DPS (one has 6, and DPS 6 gets no activity), so the option is only for future use.

## Younger learners

- **Bloomers (`BLM`, YLM-L0, under 8).**
  - It is based on YLP's difficulty (level index 0) with smaller counts: two cues, 3 pieces, 2 pictures, 2-item memory.
  - It uses picture formats only (counting, picture memory, patterns, matching, placing), with little reading.
  - Its watch and answer windows are 1.35 times longer.
  - It has its own A–Z set: letter sounds with four picture options.
  - Added without moving any other level: no other activity changes. It stays off until MathPath reviews it.
- **Bridge (BM-L1).** PL-1 suits Bridge learners: its activities need no prior MathPath knowledge, and its reading load is low. Bridge uses PL-1 for all 40 lessons, so no separate profile is needed.
- **Timings (C7).**
  - The existing activities for YLP and PL-1 must stay identical, so their built-in timings are unchanged.
  - Bloomers has longer windows built in.
  - The A–Z and science questions carry their own timings for each level: reading time is a base plus a little per character, and typed answers get 3.5 s more to type.
  - Recommended extra seconds (the portal's per-level setting):

    | Level | Watch | Answer |
    | --- | --- | --- |
    | YLP | +3 s | +4 s |
    | PL-1 | +2 s | +3 s |
    | Bridge (BM-L1) | +0 s | +2 s |
    | BLM | none (built in) | none (built in) |

- **Read-aloud text (F5).**
  - Every Bloomers, YLP and PL-1 activity has `spoken_intro`. It holds the activity's own instructions only, to be read aloud before the timer starts.
  - For an A–Z question it also holds the question itself, which is the instruction, stays on screen, and contains no answer.
  - It never holds an answer, a memory cue or a colour word to look out for. No Stroop round is used at these levels. This is checked on every activity.
- **Challenge rules (G6), checked by `check-pack.cjs` for every level, lessons 1–40:**
  - remembered objects and sequences are hidden before recall;
  - reasoning clues stay visible while solving;
  - Stroop rounds ask for the ink colour;
  - option IDs always match the labels on screen.

## Number Quest as a module

`lesson_bank/number-quest.js` (UMD, `window.NumberQuest` in a browser) provides:

| Function | What it does |
| --- | --- |
| `createBoard(seed, level)` | Returns the 1–50 board, deterministically from the seed: the same seed gives the same board. Numbers are shuffled over the 50 places of the original page (a centre spot, then rings of 6, 11, 14 and 18), and the board's starting turn is 0–359°. It uses the pack's own FNV-1a and generator, written out so a server can repeat it. The MathPath server builds the identical board (checked on 300 seeds). |
| `start(board)` | Starts a run. |
| `tap(state, x, y, ms)` | Returns `{correct, number, state}`. `correct` is true only when the tap is within 23 px of the next number in order, during the 60 s hunt. |
| `results(state)` | Returns `{highest, completionMs, taps}`: the highest number found in order out of 50, the completion time only when all 50 are found, and the tap log `{n, t, x, y}` with `t` in ms from the start of the hunt. |
| `render(ctx, state, ms, logo)` | Draws the board and the 60 s timer in the pack's look. It never reveals or highlights the next number. |
| `position(board, n, huntMs)` | Gives where a number is at a moment, for checking taps. |

- **Ranges.** Every eligible level (PL-2 and above) uses 1–50.
- **Pages.** `Play_Number_Quest.html` now runs on the module. The original video version is kept as `Play_Number_Quest_Video.html`.
- **Samples.** `reference/number-quest-samples.json` has three seeds, each with its board, its tap log and its expected results.

## Content quality and review evidence

- **Item register.** `reference/item-register.csv` and `.json` have one row per A–Z question, science question and GK item (532 rows). Each row gives the ID, level, topic, region, question, main answer, the date the facts were checked, the reviewer, the review date and the status.
- **Review status.** Every item's review status is `pending`. Approval is MathPath's own step: the portal's Content Review records the reviewer and date for each item by version and item ID, and nothing reaches a student until it is approved. The register is the list to work through. No reviewer name is filled in by the pack.
- **Activity register.** `reference/activity-register.csv` and `.json` cover every format: its skill, the levels it appears at, whether its clues stay on screen, and known edge cases.
- **Later lessons.**
  - All of lessons 1–40 at every level were checked automatically (`reference/check-report.json`: 2,600 activities, every check passed).
  - A sample of lessons 8 and 33 at every level was also reviewed on screen, at the answer phase: 120 activities. Nothing needed to be excluded or corrected.
- **Wording.** Activities are described only by their named skills and topics. The pack makes no claims about IQ or guaranteed academic improvement.
- **Corrections later.** Any fix comes as a new pack version. The CHANGELOG names the item IDs and says whether each is corrected (new key) or void (removed from scoring). Old IDs are never reused.

## Files to verify the pack

See `reference/` and `REPRODUCE.md`.

1. `reference/exports/<LEVEL>-1-to-40-manifest.json` and `-answer-key.json` cover every level and Bloomers. The lesson number is the lesson ID. MM-2 is also exported with the band rule (`MM-2-band-start-16-…`). Bridge uses the PL-1 files.
2. `reference/short-text-vectors.json`
3. `reference/score-tests.json` covers every answer type, two-part activities included.
4. `reference/number-quest-samples.json`
5. `REPRODUCE.md` lists the commands.
