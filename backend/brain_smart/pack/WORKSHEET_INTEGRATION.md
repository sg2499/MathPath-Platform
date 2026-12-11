# Brain Smart worksheet integration

## Map the five activities

Attach each challenge to its level, lesson, and worksheet number. The suggested placement is after the student completes that worksheet. Use the portal’s existing attempt and completion workflow.

| File | Contents |
| --- | --- |
| `worksheets-all-1-to-4-manifest.json` | 48 complete lesson sets (11 levels and Bloomers) with five worksheet records each. Each record contains its title, activity format, skill, timing, answer fields, read-aloud text where used, and MP4 path. |
| `worksheets-all-1-to-4-answer-key.json` | Correct responses, scoring, and feedback for the 240 records. Keep this file with the grading backend. |
| `lesson_bank/worksheet-bank.js` | Creates new five-worksheet sets from the lesson and level, with the level’s rotation and the A–Z quiz in the knowledge slot. `practiceLibrary(level)` gives the optional practice list. |
| `lesson_bank/quiz-bank.js` | The A–Z and science questions with their answers and hints (from `az-bank.json` and `science-bank.json`). Keep it with the generator and the grading backend; never send it to a student's browser. |
| `lesson_bank/number-quest.js` | Number Quest: the board from a seed, taps, results with a tap log, and drawing. |
| `lesson_bank/worksheet-draw.js` | Renders the timed visual round in a Canvas. The offline player is an example of the rendering and scoring flow. |
| `lesson_bank/export.cjs` | Exports JSON for more lessons and can render the matching MP4s. |

Paths in the manifest are relative to the extracted **MathPath_Brain_Smart** folder. Use the lesson’s actual ID and its one-based position in the level when generating new rounds. The same inputs reproduce the assignment and its question. Keep existing challenge IDs and their keys with any attempts already recorded.

```js
const brain = require("./lesson_bank/worksheet-bank.js");
const set = brain.buildLesson("PL-2", "mathpath-lesson-id", { lessonNumber: 7 });
const { manifest, answer_key } = brain.forPortal(set);
// MM-2 inside MM-L1 (lessons 16-30): the A-Z quiz starts again at A in lesson 16.
const master = brain.buildLesson("MM-2", "16", { lessonNumber: 16, bandStart: 16 });
```

## Export more lessons

With Node.js 20 or later, run from the extracted **MathPath_Brain_Smart** folder.

```sh
node lesson_bank/export.cjs --level PL-2 --lesson mathpath-lesson-id --lesson-number 7 --out ./lesson-export
```

Use `--range 5:8` in place of `--lesson` to export lessons 5 through 8. Use `--level all` to export those lesson numbers for every level.

For MP4 export, install FFmpeg with H.264 support and install the Canvas package. Install Open Sans and a colour emoji font on the rendering machine. If needed, set `MATHPATH_OPEN_SANS_DIR` to the Open Sans font directory and `MATHPATH_EMOJI_FONT` to the emoji font file.

```sh
npm install @napi-rs/canvas
node lesson_bank/export.cjs --level PL-2 --lesson mathpath-lesson-id --lesson-number 7 --out ./lesson-export --mp4
```

## Play and grade

- Display the challenge for the matching `worksheet_number`. For Bloomers, YLP and PL-1, offer `spoken_intro` to be read aloud before the timer starts. Open answers at `response_window.start_ms` and close them at `response_window.end_ms`. These timings are relative to the start of the round.
- Render either the MP4 or the Canvas timeline. Use `fields` for the answer controls. Score integer answers, choice IDs, ordered token arrays and typed answers against the matching key with `score(key, responses)`. A typed (`short_text`) field is named in the key's `text_fields`. Its accepted answers are compared after the normalisation rule in `PACK_NOTES.md`, and the starting letter alone never scores. Preserve the A–D choice IDs printed on screen.
- Award one point for each correctly answered field. Two-part challenges grade both parts separately. Show feedback after submission or when time ends.
- Serve the public manifest and the media or renderer to students. Keep the answer keys on the backend. The offline player includes its own local grading logic for practice.

## Practice library and Number Quest

- `brain.practiceLibrary(level)` returns all 26 A–Z questions of a level and, from PL-4, its science set, each with its accepted answers, hint and explanation. Practice is untimed and never scored. Show the hint only on request, and keep answers on the server.
- `number-quest.js`: build the board with `createBoard(seed, level)` (PL-2 and above, 1–50). Collect the tap log from `results(state)`, and check it on the server by rebuilding the board from the same seed and replaying each tap with `position(board, n, t)`.
