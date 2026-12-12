// Loads the Brain Smart pack's own drawing code (public/brain-smart, copied
// unchanged from backend/brain_smart/lesson_bank) once per page, with Open
// Sans (the pack draws its text in it) and the MathPath logo it puts on every
// screen. Nothing here knows any answer: the pack draws from the public
// challenge alone.

export type WorksheetDrawApi = {
  W: number;
  H: number;
  render: (ctx: CanvasRenderingContext2D, challenge: unknown, ms: number, logo?: HTMLImageElement | null) => { name: string; label: string; start_ms: number; end_ms: number };
  phaseAt: (challenge: unknown, ms: number) => { name: string; label: string; start_ms: number; end_ms: number };
  fill: Record<string, string>;
  shapeColour: Record<string, string>;
};

export type BrainSmartEngine = {
  draw: WorksheetDrawApi;
  inks: Record<string, string>;
  logo: HTMLImageElement;
};

const BASE = "/brain-smart";
const SCRIPTS = ["challenges.js", "draw.js", "worksheet-draw.js"];
let Loading: Promise<BrainSmartEngine> | null = null;

function LoadScript(Src: string): Promise<void> {
  return new Promise((Resolve, Reject) => {
    const Existing = document.querySelector<HTMLScriptElement>(`script[data-brain-smart="${Src}"]`);
    if (Existing?.dataset.loaded === "1") return Resolve();
    const Tag = Existing || document.createElement("script");
    Tag.addEventListener("load", () => {
      Tag.dataset.loaded = "1";
      Resolve();
    });
    Tag.addEventListener("error", () => Reject(new Error(`Could not load ${Src}`)));
    if (!Existing) {
      Tag.src = `${BASE}/${Src}`;
      Tag.async = false;
      Tag.dataset.brainSmart = Src;
      document.head.appendChild(Tag);
    }
  });
}

function LoadFonts(): Promise<void> {
  if (typeof document === "undefined" || !("fonts" in document)) return Promise.resolve();
  if (!document.getElementById("brain-smart-fonts")) {
    const Style = document.createElement("style");
    Style.id = "brain-smart-fonts";
    // The pack asks for 'Open Sans' by name, so the face is declared under it.
    Style.textContent = [
      `@font-face{font-family:'Open Sans';font-style:normal;font-display:block;font-weight:300 800;src:url(${BASE}/fonts/open-sans-latin-ext-wght-normal.woff2) format('woff2-variations');unicode-range:U+0100-02AF,U+0304,U+0308,U+0329,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF}`,
      `@font-face{font-family:'Open Sans';font-style:normal;font-display:block;font-weight:300 800;src:url(${BASE}/fonts/open-sans-latin-wght-normal.woff2) format('woff2-variations');unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+2074,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD}`,
    ].join("\n");
    document.head.appendChild(Style);
  }
  const Fonts = (document as Document & { fonts: FontFaceSet }).fonts;
  return Promise.all([
    Fonts.load("400 32px 'Open Sans'"),
    Fonts.load("700 32px 'Open Sans'"),
    Fonts.load("800 32px 'Open Sans'"),
    Fonts.load("700 32px 'Open Sans'", "₹"),
  ]).then(() => undefined, () => undefined);
}

function LoadLogo(): Promise<HTMLImageElement> {
  return new Promise((Resolve) => {
    const Image_ = new Image();
    Image_.onload = () => Resolve(Image_);
    Image_.onerror = () => Resolve(Image_);
    Image_.src = `${BASE}/mathpath-logo.png`;
  });
}

export function LoadBrainSmartEngine(): Promise<BrainSmartEngine> {
  if (!Loading) {
    Loading = (async () => {
      for (const Src of SCRIPTS) await LoadScript(Src);
      const [Logo] = await Promise.all([LoadLogo(), LoadFonts()]);
      const Root = window as unknown as { WorksheetDraw?: WorksheetDrawApi; BrainSmart?: { INKS: Record<string, string> } };
      if (!Root.WorksheetDraw) throw new Error("The Brain Smart drawing code did not load.");
      return { draw: Root.WorksheetDraw, inks: Root.BrainSmart?.INKS || {}, logo: Logo };
    })().catch((Error_) => {
      Loading = null;
      throw Error_;
    });
  }
  return Loading;
}

// Server time: every round runs on the server's clock (the deadline and the
// marking live there), so a reload or a wrong device clock never adds time.
export function ServerOffsetMs(ServerNowIso: string, RequestSentAt: number, ResponseAt: number): number {
  const ServerNow = Date.parse(ServerNowIso);
  const Midpoint = (RequestSentAt + ResponseAt) / 2;
  return ServerNow - Midpoint;
}
