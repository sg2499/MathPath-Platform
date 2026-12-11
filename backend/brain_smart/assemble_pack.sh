#!/usr/bin/env bash
# Builds the Brain Smart pack zip from this repo plus the previous pack's videos.
#   brain_smart/assemble_pack.sh <previous pack folder: .../MathPath_Brain_Smart> <out dir>
# Needs Node 20+, FFmpeg, @napi-rs/canvas (NODE_PATH), and the fonts named in
# portal/WORKSHEET_INTEGRATION.md (MATHPATH_OPEN_SANS_DIR, MATHPATH_EMOJI_FONT).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PREV="$1"; OUT="$2"
VERSION="$(node -e 'console.log(require(process.argv[1]).PACK_VERSION)' "$HERE/lesson_bank/worksheet-bank.js")"
rm -rf "$OUT" && mkdir -p "$OUT/MathPath_Brain_Smart/portal"
P="$OUT/MathPath_Brain_Smart"
cp -r "$PREV/lesson_videos" "$PREV/videos" "$P/"
cp -r "$HERE/lesson_bank" "$P/lesson_bank"
rm -f "$P/lesson_bank/"*.partial.mp4
cp "$HERE/pack/"{Play_Brain_Smart.html,Play_Number_Quest.html,Play_Number_Quest_Video.html,START_HERE.md,CHANGELOG.md,PACK_NOTES.md,ASSETS.md,REPRODUCE.md} "$P/"
cp "$HERE/pack/WORKSHEET_INTEGRATION.md" "$P/portal/"
cp "$HERE/pack/00_READ_ME_FIRST.txt" "$OUT/"
cd "$P"
node lesson_bank/build-quiz-bank.cjs
# A slot whose activity changed loses its old clip; only missing clips are rendered.
node -e '
const b=require("./lesson_bank/worksheet-bank.js"),ex=require("./lesson_bank/export.cjs"),fs=require("fs");
for(const l of b.levels.map(x=>x.code))for(let n=1;n<=4;n++)for(const c of b.buildLesson(l,String(n)).challenges){
  const want=ex.videoPath(c),dir=want.split("/").slice(0,-1).join("/");
  if(fs.existsSync(dir))for(const f of fs.readdirSync(dir))if(f.startsWith("Sheet_"+c.worksheet_number+"_")&&f!==want.split("/").pop())fs.unlinkSync(dir+"/"+f);
}'
node lesson_bank/export.cjs --level all --range 1:4 --out . --mp4-missing --jobs 6
node lesson_bank/make-reference.cjs --out reference
cd "$OUT"
rm -f "MathPath_Brain_Smart_${VERSION}.zip"
zip -qr -X "MathPath_Brain_Smart_${VERSION}.zip" 00_READ_ME_FIRST.txt MathPath_Brain_Smart
echo "built $OUT/MathPath_Brain_Smart_${VERSION}.zip"
