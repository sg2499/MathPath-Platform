"use client";

/* 2026-12-11 (Brain Smart, phase 6): the pack's videos for staff (the
   client's G1: never shown to students; staff can preview them). One clip
   per activity of Lessons 1-4 at each content level, and the Number Quest
   video. Each clip is fetched only when opened. Used on the admin page
   (Videos tab), the teacher page (Video Library), in Content Review and in
   the round dialogs.

   2026-12-14: every clip opens in a full-screen viewer. The pack's videos are
   portrait (9:16, 540 x 960); the viewer fits the whole frame into whatever
   screen it is on, a phone, a tablet either way up, or a monitor, so nothing
   is ever cropped or stretched. Arrow keys or the side buttons move through a
   lesson; Esc closes. Styles: .bs-vid-* and .bs-vv-* in app/globals.css (they
   follow the admin or teacher colours). */

import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Film, Loader2, Maximize2, Minimize2, Play, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { apiErrorMessage } from "@/lib/api";
import { getBrainSmartVideo, getBrainSmartVideos, getNumberQuestVideo, type BrainSmartVideoClip } from "@/lib/api/brainSmartStaff";

export function useBrainSmartVideos() {
  return useQuery({ queryKey: ["brain-smart-videos"], queryFn: getBrainSmartVideos, staleTime: 10 * 60_000 });
}

/** A clip's name: the activity's own title when the server knows it, else its format in words. */
export function ClipTitle(Clip: { format: string; title?: string | null }) {
  if (Clip.title) return Clip.title;
  if (Clip.format === "az-quiz") return "A to Z quiz";
  const Text = Clip.format.replace(/[-_]+/g, " ");
  return Text ? Text[0].toUpperCase() + Text.slice(1) : "Activity";
}

type ViewerClip = { Band?: string; Lesson?: number; Sheet?: number; Quest?: boolean; Title: string; Meta: string };

/** The full-screen viewer for one clip, or a list of clips to move through. */
export function VideoViewer({ Clips, Start = 0, OnClose }: { Clips: ViewerClip[]; Start?: number; OnClose: () => void }) {
  const [Index, SetIndex] = useState(Start);
  const [Url, SetUrl] = useState<string | null>(null);
  const [Problem, SetProblem] = useState<string | null>(null);
  const [Full, SetFull] = useState(false);
  const [CanFull, SetCanFull] = useState(false);
  const Root = useRef<HTMLDivElement | null>(null);
  const CloseButton = useRef<HTMLButtonElement | null>(null);
  const Clip = Clips[Index];
  const Count = Clips.length;

  const Move = useCallback((Step: number) => {
    if (Count < 2) return;
    SetIndex((Before) => (Before + Step + Count) % Count);
  }, [Count]);

  useEffect(() => {
    let Alive = true;
    let Made: string | null = null;
    SetUrl(null);
    SetProblem(null);
    (Clip.Quest ? getNumberQuestVideo() : getBrainSmartVideo(Clip.Band as string, Clip.Lesson as number, Clip.Sheet as number)).then(
      (Blob_) => {
        if (!Alive) return;
        Made = URL.createObjectURL(Blob_);
        SetUrl(Made);
      },
      (Error_) => Alive && SetProblem(apiErrorMessage(Error_)),
    );
    return () => {
      Alive = false;
      if (Made) URL.revokeObjectURL(Made);
    };
  }, [Clip.Band, Clip.Lesson, Clip.Sheet, Clip.Quest]);

  useEffect(() => {
    SetCanFull(Boolean(document.fullscreenEnabled));
    const Sync = () => SetFull(Boolean(document.fullscreenElement));
    document.addEventListener("fullscreenchange", Sync);
    const Before = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const Focused = document.activeElement as HTMLElement | null;
    CloseButton.current?.focus();
    return () => {
      document.removeEventListener("fullscreenchange", Sync);
      document.body.style.overflow = Before;
      if (document.fullscreenElement) document.exitFullscreen().catch(() => undefined);
      Focused?.focus?.();
    };
  }, []);

  useEffect(() => {
    const OnKey = (Event: KeyboardEvent) => {
      if (Event.key === "Escape" && !document.fullscreenElement) OnClose();
      else if (Event.key === "ArrowRight") Move(1);
      else if (Event.key === "ArrowLeft") Move(-1);
    };
    window.addEventListener("keydown", OnKey);
    return () => window.removeEventListener("keydown", OnKey);
  }, [Move, OnClose]);

  function ToggleFull() {
    if (document.fullscreenElement) document.exitFullscreen().catch(() => undefined);
    else Root.current?.requestFullscreen().catch(() => undefined);
  }

  return createPortal(
    <div ref={Root} className="bs-vv" role="dialog" aria-modal="true" aria-label={`Video: ${Clip.Title}`} onClick={(Event) => { if (Event.target === Event.currentTarget) OnClose(); }}>
      <div className="bs-vv-bar">
        <div className="bs-vv-name">
          <p className="bs-vv-title">{Clip.Title}</p>
          <p className="bs-vv-meta">{Clip.Meta}{Count > 1 ? ` · ${Index + 1} of ${Count}` : ""}</p>
        </div>
        <div className="bs-vv-tools">
          {CanFull ? (
            <button type="button" className="bs-vv-tool" onClick={ToggleFull} aria-label={Full ? "Leave full screen" : "Full screen"} title={Full ? "Leave full screen" : "Full screen"}>
              {Full ? <Minimize2 size={18} aria-hidden="true" /> : <Maximize2 size={18} aria-hidden="true" />}
            </button>
          ) : null}
          <button ref={CloseButton} type="button" className="bs-vv-tool" onClick={OnClose} aria-label="Close video" title="Close (Esc)">
            <X size={20} aria-hidden="true" />
          </button>
        </div>
      </div>
      <div className="bs-vv-body">
        {Count > 1 ? (
          <button type="button" className="bs-vv-step is-prev" onClick={() => Move(-1)} aria-label="Previous video"><ChevronLeft size={26} aria-hidden="true" /></button>
        ) : null}
        <div className="bs-vv-area">
          <div className="bs-vv-screen">
            {Url ? (
              <video key={Url} src={Url} controls autoPlay playsInline className="bs-vv-video" aria-label={Clip.Title} />
            ) : Problem ? (
              <p className="bs-vv-problem">{Problem}</p>
            ) : (
              <span className="bs-vv-wait"><Loader2 size={22} className="animate-spin" aria-hidden="true" /> Loading video…</span>
            )}
          </div>
        </div>
        {Count > 1 ? (
          <button type="button" className="bs-vv-step is-next" onClick={() => Move(1)} aria-label="Next video"><ChevronRight size={26} aria-hidden="true" /></button>
        ) : null}
      </div>
    </div>,
    document.body,
  );
}

/** One clip, as a button that opens the viewer. */
export function VideoClip({ Band, Lesson, Sheet, Quest = false, Label, Title, Meta }: { Band?: string; Lesson?: number; Sheet?: number; Quest?: boolean; Label: string; Title?: string; Meta?: string }) {
  const [Open, SetOpen] = useState(false);
  const Name = Title || (Quest ? "Number Quest" : `Lesson ${Lesson}, DPS ${Sheet}`);
  const Where = Meta || (Quest ? "The pack's Number Quest recording" : `${Band} · Lesson ${Lesson} · DPS ${Sheet}`);
  return (
    <>
      <button type="button" className="bs-vid-open" onClick={() => SetOpen(true)}><Play size={15} aria-hidden="true" /> {Label}</button>
      {Open ? <VideoViewer Clips={[{ Band, Lesson, Sheet, Quest, Title: Name, Meta: Where }]} OnClose={() => SetOpen(false)} /> : null}
    </>
  );
}

const BAND_TINT: Record<string, string> = {
  BLM: "mint", YLP: "sun", "PL-1": "rose", "PL-2": "rose", "PL-3": "sky", "PL-4": "sky",
  "IM-1": "violet", "IM-2": "violet", "IM-3": "violet", "IM-4": "violet", "MM-1": "navy", "MM-2": "navy",
};

export function VideoLibrary() {
  const Library = useBrainSmartVideos();
  const Bands = Object.keys(Library.data?.bands ?? {});
  const [Band, SetBand] = useState<string>("");
  const [Open, SetOpen] = useState<{ Clips: ViewerClip[]; Start: number } | null>(null);
  const Shown = Band || Bands[0] || "";
  const Clips: BrainSmartVideoClip[] = Library.data?.bands[Shown] ?? [];
  const Lessons = Array.from(new Set(Clips.map((Clip) => Clip.lesson))).sort((A, B) => A - B);
  const Ordered = Lessons.flatMap((Lesson) => Clips.filter((Clip) => Clip.lesson === Lesson).sort((A, B) => A.sheet - B.sheet));
  const ForViewer: ViewerClip[] = Ordered.map((Clip) => ({ Band: Shown, Lesson: Clip.lesson, Sheet: Clip.sheet, Title: ClipTitle(Clip), Meta: `${Shown} · Lesson ${Clip.lesson} · DPS ${Clip.sheet}` }));

  if (Library.isLoading) return <p className="bs-vid-wait"><Loader2 size={18} className="animate-spin" /> Loading the video library…</p>;
  if (Library.error) return <p className="bs-vid-problem">{apiErrorMessage(Library.error)}</p>;
  if (!Library.data?.available) {
    return (
      <div className="bs-vid-empty">
        <Film size={22} aria-hidden="true" />
        <p>The videos haven&apos;t been put on the server yet. They come from the Brain Smart pack&apos;s zip.</p>
      </div>
    );
  }
  return (
    <div className="bs-vid">
      <div className="bs-vid-toolbar">
        <div className="bs-vid-bands" role="tablist" aria-label="Content level">
          {Bands.map((Code) => (
            <button key={Code} type="button" role="tab" aria-selected={Shown === Code} className={`bs-vid-band ${Shown === Code ? "is-on" : ""}`} onClick={() => SetBand(Code)}>{Code}</button>
          ))}
        </div>
        {Library.data.numberQuest ? (
          <button type="button" className="bs-vid-quest-button" onClick={() => SetOpen({ Clips: [{ Quest: true, Title: "Number Quest", Meta: "The pack's Number Quest recording" }], Start: 0 })}>
            <Play size={15} aria-hidden="true" /> Number Quest video
          </button>
        ) : null}
      </div>
      {Lessons.map((Lesson) => (
        <section key={`${Shown}-${Lesson}`} className="bs-vid-lesson" aria-label={`${Shown} lesson ${Lesson}`}>
          <h3 className="bs-vid-h3">Lesson {Lesson}<span>{Shown}</span></h3>
          <ul className="bs-vid-grid">
            {Clips.filter((Clip) => Clip.lesson === Lesson).sort((A, B) => A.sheet - B.sheet).map((Clip) => {
              const At = Ordered.findIndex((Item) => Item.lesson === Clip.lesson && Item.sheet === Clip.sheet);
              const Name = ClipTitle(Clip);
              return (
                <li key={Clip.sheet}>
                  <button type="button" className={`bs-vid-tile tint-${BAND_TINT[Shown] || "navy"}`} onClick={() => SetOpen({ Clips: ForViewer, Start: At })} aria-label={`Play ${Name}, lesson ${Lesson}, DPS ${Clip.sheet}`}>
                    <span className="bs-vid-poster" aria-hidden="true">
                      <span className="bs-vid-poster-dps">DPS {Clip.sheet}</span>
                      <span className="bs-vid-play"><Play size={20} /></span>
                    </span>
                    <span className="bs-vid-tile-text">
                      <span className="bs-vid-title">{Name}</span>
                      {Clip.skill ? <span className="bs-vid-skill">{Clip.skill}</span> : null}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
      <p className="bs-vid-note">Staff only: students never see these recordings. Each one plays an activity from start to end, answer included, as the pack recorded it for Lessons 1 to 4.</p>
      {Open ? <VideoViewer Clips={Open.Clips} Start={Open.Start} OnClose={() => SetOpen(null)} /> : null}
    </div>
  );
}
