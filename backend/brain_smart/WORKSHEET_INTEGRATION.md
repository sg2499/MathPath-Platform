# Brain Smart worksheet integration

## Map the five activities

Attach each challenge to its level, lesson, and worksheet number. The suggested placement is after the student completes that worksheet. Use the portal’s existing attempt and completion workflow.

| File | Contents |
| --- | --- |
| `worksheets-all-1-to-4-manifest.json` | 44 complete lesson sets with five worksheet records each. Each record contains its title, activity format, skill, timing, answer fields, and MP4 path. |
| `worksheets-all-1-to-4-answer-key.json` | Correct responses, scoring, and feedback for the 220 records. Keep this file with the grading backend. |
| `lesson_bank/worksheet-bank.js` | Creates new five-worksheet sets from the lesson and level, with the level’s 20-format rotation. |
| `lesson_bank/worksheet-draw.js` | Renders the timed visual round in a Canvas. The offline player is an example of the rendering and scoring flow. |
| `lesson_bank/export.cjs` | Exports JSON for more lessons and can render the matching MP4s. |

Paths in the manifest are relative to the extracted **MathPath_Brain_Smart** folder. Use the lesson’s actual ID and its one-based position in the level when generating new rounds. The same inputs reproduce the assignment and its question. Keep existing challenge IDs and their keys with any attempts already recorded.

```js
const brain = require("./lesson_bank/worksheet-bank.js");
const set = brain.buildLesson("PL-2", "mathpath-lesson-id", { lessonNumber: 7 });
const { manifest, answer_key } = brain.forPortal(set);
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

- Display the challenge for the matching `worksheet_number`. Open answers at `response_window.start_ms` and close them at `response_window.end_ms`. These timings are relative to the start of the round.
- Render either the MP4 or the Canvas timeline. Use `fields` for the answer controls. Score integer answers, choice IDs, and ordered token arrays against the matching key. Preserve the A–D choice IDs printed on screen.
- Award one point for each correctly answered field. Two-part challenges grade both parts separately. Show feedback after submission or when time ends.
- Serve the public manifest and the media or renderer to students. Keep the answer keys on the backend. The offline player includes its own local grading logic for practice.
