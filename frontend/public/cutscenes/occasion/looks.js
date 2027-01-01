// What the engine (scene.js) must know of a scene without building it: the
// moments of its story, in seconds on its music, and the colours of its words.
// The scene's own file takes them from here, so the film, the music and the
// wish can never disagree. One entry per look; a new festival adds its own.
// fine: there is a film at 60 pictures a second too (-60.mp4). easy: and a small
// one for a slow line (-easy.mp4).
export const SCENES = {
  "christmas": (() => {
    const T = { spark: 0.35, climb: 2.3, top: 6.2, wave: 6.35, back: 6.7, title: 8.1, line: 8.8, actions: 9.6 };
    const LOOK = { a: "#fffdf3", b: "#ffd98a", c: "#d99a35", glow: "#ffcf7a" };
    return { T, LOOK };
  })(),
  "new-year": (() => {
    const BEAT = 60 / 88, BAR = 4 * BEAT, NEW = 2 * BAR;
    const T = { click: NEW - BEAT, wave: NEW, title: NEW + BAR, line: NEW + BAR + 0.75, actions: NEW + 1.5 * BAR };
    const LOOK = { a: "#fffdf3", b: "#ffd772", c: "#ff9a4a", glow: "#ffb65c", shade: "39%", film: true };
    return { T, LOOK, fine: true, easy: true };
  })(),
  "youth-day-2027": (() => {
    const BAR = 10 / 3, SUN = 2 * BAR;
    const T = { break: SUN, title: SUN + BAR / 2, line: SUN + BAR / 2 + 0.9, actions: SUN + BAR };
    const LOOK = { a: "#fffaf0", b: "#ffd48a", c: "#ff8f5a", glow: "#ffb070", veil: "46, 16, 44", shade: "36%", film: true, fv: "34, 12, 42", fk: "0.88", fh: "52%", fy: "47%" };
    return { T, LOOK, fine: true, easy: true };
  })(),
  "makar-sankranti-2027": (() => {
    const BEAT = 60 / 96, BAR = 4 * BEAT, CUT = BAR, POP = BAR + 2 * BEAT, DAY = 2 * BAR;
    const T = { fire: 0, spark: CUT, pop: POP, day: DAY, title: DAY + BAR, line: DAY + BAR + 0.75, actions: DAY + 1.5 * BAR };
    const LOOK = { a: "#fffdf2", b: "#ffdc6a", c: "#ff8a3a", glow: "#ffb45c", veil: "6, 38, 112", veil2: "5, 30, 92", shade: "42%", film: true, fv: "6, 40, 116", fk: "0.94", fh: "47%", fy: "45%" };
    return { T, LOOK, fine: true, easy: true };
  })(),
  "guru-gobind-singh-2027": (() => {
    const BAR = 10 / 3, CUT = BAR, SUN = 2 * BAR;
    const T = { first: BAR / 4, arcade: CUT, sun: SUN, title: SUN + BAR / 2, line: SUN + BAR / 2 + 0.9, actions: SUN + BAR };
    const LOOK = { a: "#fffdf0", b: "#ffdf85", c: "#f7a63c", glow: "#ffc864", veil: "5, 13, 44", veil2: "4, 10, 36", shade: "40%", film: true, fv: "3, 8, 30", fk: "0.94", fh: "50%", fy: "47%" };
    return { T, LOOK, fine: true, easy: true };
  })(),
  "netaji-jayanti-2027": (() => {
    const BEAT = 60 / 108, BAR = 4 * BEAT, CUT = BAR, SUN = 3 * BAR;
    const T = { lit: BEAT, march: CUT, sun: SUN, title: SUN + BEAT, line: SUN + BEAT + 0.9, actions: SUN + BAR };
    const LOOK = { a: "#fffaf0", b: "#ffd08a", c: "#ff9648", glow: "#ffb45e", veil: "8, 16, 52", veil2: "7, 14, 44", shade: "40%", film: true, fv: "6, 14, 48", fk: "0.92", fh: "50%", fy: "47%" };
    return { T, LOOK, fine: true, easy: true };
  })(),
  "republic-day-2027": (() => {
    const BEAT = 60 / 104, BAR = 4 * BEAT, CUT = BAR, RISE = 3 * BAR;
    const T = { pen: 0, road: CUT, rise: RISE, title: RISE + 3 * BEAT, line: RISE + 3 * BEAT + 0.8, actions: RISE + 6 * BEAT };
    const LOOK = { a: "#fffdf4", b: "#ffdf9a", c: "#ff9d3c", glow: "#ffbd66", veil: "4, 12, 38", veil2: "3, 10, 32", shade: "40%", film: true, fv: "2, 8, 28", fk: "0.94", fh: "50%", fy: "47%" };
    return { T, LOOK, fine: true, easy: true };
  })(),
};
