# CHANGELOG

## 17 December 2026 (same pack version, bs4-2026-12-11)

Brought in line with the client's *Consolidated developer guide* (11 December 2026). No activity, key, timing or ID changes.

| File | Change |
| --- | --- |
| `challenges.js` | `normaliseText` (guide p8, step 3): typographic apostrophes and dashes become plain ones; an apostrophe inside a word is removed (`don't` = `dont`); every other mark, the underscore included, becomes a space. No current accepted answer has an apostrophe, so every existing result stays the same. |
| `number-quest.js` | Every tap is logged, found or not (guide p10): `state.log` and `results().log`, each tap with its time, board x/y, the number under it and `hit`, `wrong`, `miss` or `late`. Taps count only for 0 <= t < the hunt (exactly at the end is `late`). |
| `make-reference.cjs` | Short-text vectors add accents, a leading "an", a typographic apostrophe inside the word, hyphens for spaces, an underscore and two non-text responses. Number Quest samples now carry the full tap log; seed 3 has a wrong number, a miss, an out-of-order tap, a find at 59,999 ms and a tap exactly at 60,000 ms. |

## bs4-2026-12-11 (schema 4)

Follows *MathPath Brain Smart: requirements for the updated pack* (11 December 2026). See `PACK_NOTES.md` for how each requirement is met.

Every activity that existed in schema 3 (pack of 19 November 2026) is unchanged: ID, scene, options, key and timings. The exceptions are:
- the knowledge slot of lessons 1–26 at every level, which is now the A–Z question;
- the added `spoken_intro` field on Bloomers, YLP and PL-1 activities.

`lesson_bank/check-pack.cjs` confirms this.

### lesson_bank/

| File | Change |
| --- | --- |
| `worksheet-bank.js` | Schema 4 and `PACK_VERSION`. Existing activity IDs keep the `bs3` prefix. The knowledge slot takes the A–Z letter for lessons 1–26, and `bandStart` restarts it (MM-2: 16). After Z the slot keeps its GK topic. New option `sheets` for lessons with fewer DPS. New: the Bloomers profile (`BLM`) with its own picture rotation and 1.35× windows; `spoken_intro` for BLM, YLP and PL-1; `practiceLibrary(level)`, `quizItem(id)`, `quizChallenge(item)`, `letterFor()`, `normaliseText`. `pack_version` is added to lesson sets and answer keys. |
| `challenges.js` | `score()` grades `short_text` fields named in a key's `text_fields` with the normalisation rule (`normaliseText`, `textMatches`, both exported). Other answer types are graded exactly as before. |
| `worksheet-draw.js` | New `letter` scene for A–Z and science questions: letter tile, picture and topic. New typing box for `short_text` answers. No other drawing changes. |
| `player.js` | The offline player gains a typed-answer box (letters, digits, spaces, hyphen, apostrophe; at most 30). |
| `export.cjs` | New: `--band-start`, `--mp4-missing` (renders only clips not yet present), and `pack_version` in every manifest and key. Clips that exist are recorded in the manifest. |
| `az-bank.json` | **New.** 312 A–Z questions: 26 for each of YLP, PL-1 to PL-4, IM-1 to IM-4, MM-1 and MM-2, plus 26 for Bloomers. |
| `science-bank.json` | **New.** 140 science questions, 20 for each of PL-4, IM-1 to IM-4, MM-1 and MM-2. |
| `build-quiz-bank.cjs`, `quiz-bank.js` | **New.** Wraps the two JSON files as a UMD module for the generator and the offline player. |
| `number-quest.js` | **New.** Number Quest as a module: `createBoard`, `start`, `tap`, `results`, `render` and `position`. |
| `check-pack.cjs` | **New.** Checks every activity for a range of lessons and writes the check report. |
| `make-reference.cjs` | **New.** Writes `reference/`. |
| `knowledge.js`, `draw.js`, `player.css`, `mathpath-logo.png` | Unchanged. |

### Other folders and files

| File | Change |
| --- | --- |
| `Play_Brain_Smart.html` | Loads `quiz-bank.js`. Bloomers appears in the level list. |
| `Play_Number_Quest.html` | Now runs on `number-quest.js`: a live board from a seed, any level from PL-2 up, with the tap log shown. |
| `Play_Number_Quest_Video.html` | **New name** for the original video version, unchanged. |
| `portal/worksheets-all-1-to-4-manifest.json`, `…-answer-key.json` | Regenerated for schema 4: 240 records (now including Bloomers) with `pack_version`. The 176 unchanged records are identical apart from `spoken_intro` (BLM, YLP, PL-1) and the added `pack_version`. |
| `portal/WORKSHEET_INTEGRATION.md` | Updated for typed answers, the band rule, the practice library and Number Quest. |
| `lesson_videos/` | 44 clips replaced (the changed slots below) and 20 Bloomers clips added. The other 176 clips are the original files. |
| `videos/` | Unchanged. |
| `reference/` | **New.** Exports for lessons 1–40, the short-text vectors, the `score()` tests, Number Quest samples, the item and activity registers, and the check report. |
| `START_HERE.md`, `00_READ_ME_FIRST.txt` | Updated. |
| `PACK_NOTES.md`, `ASSETS.md`, `REPRODUCE.md`, `CHANGELOG.md` | **New.** |

### Changed lesson 1–4 slots (by design)

Each of these knowledge slots is now the lesson's A–Z question. The old clip is removed and the new one is rendered.

| Level | Lesson | Sheet | Was | Now |
| --- | --- | --- | --- | --- |
| YLP | 1 | 5 | `bs3:YLP:1:sheet5:animal-homes` (Animal Homes) | `bs4:YLP:1:sheet5:az1-A` (A to Z: A) |
| YLP | 2 | 3 | `bs3:YLP:2:sheet3:animal-clues` (Who Am I?) | `bs4:YLP:2:sheet3:az1-B` (A to Z: B) |
| YLP | 3 | 5 | `bs3:YLP:3:sheet5:everyday-world` (Everyday Objects) | `bs4:YLP:3:sheet5:az1-C` (A to Z: C) |
| YLP | 4 | 1 | `bs3:YLP:4:sheet1:weather-watch` (Weather Watch) | `bs4:YLP:4:sheet1:az1-D` (A to Z: D) |
| PL-1 | 1 | 5 | `bs3:PL-1:1:sheet5:sky-explorer` (Sky Explorer) | `bs4:PL-1:1:sheet5:az1-A` (A to Z: A) |
| PL-1 | 2 | 3 | `bs3:PL-1:2:sheet3:nature-matches` (Nature Match) | `bs4:PL-1:2:sheet3:az1-B` (A to Z: B) |
| PL-1 | 3 | 5 | `bs3:PL-1:3:sheet5:weather-watch` (Weather Watch) | `bs4:PL-1:3:sheet5:az1-C` (A to Z: C) |
| PL-1 | 4 | 1 | `bs3:PL-1:4:sheet1:animal-clues` (Who Am I?) | `bs4:PL-1:4:sheet1:az1-D` (A to Z: D) |
| PL-2 | 1 | 5 | `bs3:PL-2:1:sheet5:india-symbols` (India Symbols) | `bs4:PL-2:1:sheet5:az1-A` (A to Z: A) |
| PL-2 | 2 | 3 | `bs3:PL-2:2:sheet3:weather-order` (Weather Sequence) | `bs4:PL-2:2:sheet3:az1-B` (A to Z: B) |
| PL-2 | 3 | 5 | `bs3:PL-2:3:sheet5:planet-order` (Planet Line-Up) | `bs4:PL-2:3:sheet5:az1-C` (A to Z: C) |
| PL-2 | 4 | 1 | `bs3:PL-2:4:sheet1:nature-matches` (Nature Match) | `bs4:PL-2:4:sheet1:az1-D` (A to Z: D) |
| PL-3 | 1 | 5 | `bs3:PL-3:1:sheet5:planet-riddle` (Planet Riddle) | `bs4:PL-3:1:sheet5:az1-A` (A to Z: A) |
| PL-3 | 2 | 3 | `bs3:PL-3:2:sheet3:india-symbols` (India Symbols) | `bs4:PL-3:2:sheet3:az1-B` (A to Z: B) |
| PL-3 | 3 | 5 | `bs3:PL-3:3:sheet5:water-cycle` (Water Cycle Lab) | `bs4:PL-3:3:sheet5:az1-C` (A to Z: C) |
| PL-3 | 4 | 1 | `bs3:PL-3:4:sheet1:planet-order` (Planet Line-Up) | `bs4:PL-3:4:sheet1:az1-D` (A to Z: D) |
| PL-4 | 1 | 5 | `bs3:PL-4:1:sheet5:water-cycle` (Water Cycle Lab) | `bs4:PL-4:1:sheet5:az1-A` (A to Z: A) |
| PL-4 | 2 | 3 | `bs3:PL-4:2:sheet3:heritage-detective` (Heritage Detective) | `bs4:PL-4:2:sheet3:az1-B` (A to Z: B) |
| PL-4 | 3 | 5 | `bs3:PL-4:3:sheet5:planet-riddle` (Planet Riddle) | `bs4:PL-4:3:sheet5:az1-C` (A to Z: C) |
| PL-4 | 4 | 1 | `bs3:PL-4:4:sheet1:weather-order` (Weather Sequence) | `bs4:PL-4:4:sheet1:az1-D` (A to Z: D) |
| IM-1 | 1 | 5 | `bs3:IM-1:1:sheet5:india-landmarks` (India Landmarks) | `bs4:IM-1:1:sheet5:az1-A` (A to Z: A) |
| IM-1 | 2 | 3 | `bs3:IM-1:2:sheet3:planet-order` (Planet Line-Up) | `bs4:IM-1:2:sheet3:az1-B` (A to Z: B) |
| IM-1 | 3 | 5 | `bs3:IM-1:3:sheet5:heritage-detective` (Heritage Detective) | `bs4:IM-1:3:sheet5:az1-C` (A to Z: C) |
| IM-1 | 4 | 1 | `bs3:IM-1:4:sheet1:fact-pair` (Fact Pairing) | `bs4:IM-1:4:sheet1:az1-D` (A to Z: D) |
| IM-2 | 1 | 5 | `bs3:IM-2:1:sheet5:space-fact-check` (Space Fact Check) | `bs4:IM-2:1:sheet5:az1-A` (A to Z: A) |
| IM-2 | 2 | 3 | `bs3:IM-2:2:sheet3:india-landmarks` (India Landmarks) | `bs4:IM-2:2:sheet3:az1-B` (A to Z: B) |
| IM-2 | 3 | 5 | `bs3:IM-2:3:sheet5:earth-clock` (Earth’s Clock) | `bs4:IM-2:3:sheet5:az1-C` (A to Z: C) |
| IM-2 | 4 | 1 | `bs3:IM-2:4:sheet1:science-evidence` (Science Evidence) | `bs4:IM-2:4:sheet1:az1-D` (A to Z: D) |
| IM-3 | 1 | 5 | `bs3:IM-3:1:sheet5:ocean-map` (Ocean Map Clues) | `bs4:IM-3:1:sheet5:az1-A` (A to Z: A) |
| IM-3 | 2 | 3 | `bs3:IM-3:2:sheet3:space-fact-check` (Space Fact Check) | `bs4:IM-3:2:sheet3:az1-B` (A to Z: B) |
| IM-3 | 3 | 5 | `bs3:IM-3:3:sheet5:earth-clock` (Earth’s Clock) | `bs4:IM-3:3:sheet5:az1-C` (A to Z: C) |
| IM-3 | 4 | 1 | `bs3:IM-3:4:sheet1:fact-pair` (Fact Pairing) | `bs4:IM-3:4:sheet1:az1-D` (A to Z: D) |
| IM-4 | 1 | 5 | `bs3:IM-4:1:sheet5:earth-clock` (Earth’s Clock) | `bs4:IM-4:1:sheet5:az1-A` (A to Z: A) |
| IM-4 | 2 | 3 | `bs3:IM-4:2:sheet3:science-evidence` (Science Evidence) | `bs4:IM-4:2:sheet3:az1-B` (A to Z: B) |
| IM-4 | 3 | 5 | `bs3:IM-4:3:sheet5:which-source` (Source Check) | `bs4:IM-4:3:sheet5:az1-C` (A to Z: C) |
| IM-4 | 4 | 1 | `bs3:IM-4:4:sheet1:ocean-map` (Ocean Map Clues) | `bs4:IM-4:4:sheet1:az1-D` (A to Z: D) |
| MM-1 | 1 | 5 | `bs3:MM-1:1:sheet5:cricket-calls` (Cricket Umpire) | `bs4:MM-1:1:sheet5:az1-A` (A to Z: A) |
| MM-1 | 2 | 3 | `bs3:MM-1:2:sheet3:space-fact-check` (Space Fact Check) | `bs4:MM-1:2:sheet3:az1-B` (A to Z: B) |
| MM-1 | 3 | 5 | `bs3:MM-1:3:sheet5:which-source` (Source Check) | `bs4:MM-1:3:sheet5:az1-C` (A to Z: C) |
| MM-1 | 4 | 1 | `bs3:MM-1:4:sheet1:heritage-detective` (Heritage Detective) | `bs4:MM-1:4:sheet1:az1-D` (A to Z: D) |
| MM-2 | 1 | 5 | `bs3:MM-2:1:sheet5:science-evidence` (Science Evidence) | `bs4:MM-2:1:sheet5:az1-A` (A to Z: A) |
| MM-2 | 2 | 3 | `bs3:MM-2:2:sheet3:cricket-calls` (Cricket Umpire) | `bs4:MM-2:2:sheet3:az1-B` (A to Z: B) |
| MM-2 | 3 | 5 | `bs3:MM-2:3:sheet5:which-source` (Source Check) | `bs4:MM-2:3:sheet5:az1-C` (A to Z: C) |
| MM-2 | 4 | 1 | `bs3:MM-2:4:sheet1:earth-clock` (Earth’s Clock) | `bs4:MM-2:4:sheet1:az1-D` (A to Z: D) |

The same change applies to the knowledge slot of lessons 5–26 at every level. Lessons 27 onwards are unchanged.

### Corrected or void items

None. This is the first version of the A–Z and science banks.
