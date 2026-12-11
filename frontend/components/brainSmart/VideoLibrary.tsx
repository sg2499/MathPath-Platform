"use client";

/* 2026-12-11 (Brain Smart, phase 6): the pack's videos for staff (the
   client's G1: never shown to students; staff can preview them). One clip
   per activity of Lessons 1-4 at each content level, and the Number Quest
   video. Each clip is fetched only when opened. Used on the admin page
   (Videos tab), the teacher page (Video Library) and in the round dialogs.
   Styles: .bs-vid-* in app/globals.css (they follow the admin or teacher
   colours). */

import { useQuery } from "@tanstack/react-query";
import { Film, Loader2, Play } from "lucide-react";
import { useEffect, useState } from "react";

import { apiErrorMessage } from "@/lib/api";
import { getBrainSmartVideo, getBrainSmartVideos, getNumberQuestVideo } from "@/lib/api/brainSmartStaff";

export function useBrainSmartVideos() {
  return useQuery({ queryKey: ["brain-smart-videos"], queryFn: getBrainSmartVideos, staleTime: 10 * 60_000 });
}

const Title = (Format: string) => {
  const Text = Format.replace(/[-_]+/g, " ");
  return Text ? Text[0].toUpperCase() + Text.slice(1) : "Activity";
};

/** One clip: a button until it is opened, then the video. */
export function VideoClip({ Band, Lesson, Sheet, Quest = false, Label, AutoOpen = false }: { Band?: string; Lesson?: number; Sheet?: number; Quest?: boolean; Label: string; AutoOpen?: boolean }) {
  const [Open, SetOpen] = useState(AutoOpen);
  const [Url, SetUrl] = useState<string | null>(null);
  const [Problem, SetProblem] = useState<string | null>(null);
  useEffect(() => {
    if (!Open) return;
    let Alive = true;
    let Made: string | null = null;
    (Quest ? getNumberQuestVideo() : getBrainSmartVideo(Band as string, Lesson as number, Sheet as number)).then(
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
  }, [Open, Band, Lesson, Sheet, Quest]);
  if (!Open) {
    return <button type="button" className="bs-vid-open" onClick={() => SetOpen(true)}><Play size={15} aria-hidden="true" /> {Label}</button>;
  }
  return (
    <div className="bs-vid-frame">
      {Url ? <video src={Url} controls playsInline className="bs-vid-video" aria-label={Label} /> : Problem ? <p className="bs-vid-problem">{Problem}</p> : <span className="bs-vid-wait"><Loader2 size={18} className="animate-spin" /> Loading video…</span>}
    </div>
  );
}

export function VideoLibrary() {
  const Library = useBrainSmartVideos();
  const Bands = Object.keys(Library.data?.bands ?? {});
  const [Band, SetBand] = useState<string>("");
  const Shown = Band || Bands[0] || "";
  const Clips = Library.data?.bands[Shown] ?? [];
  const Lessons = Array.from(new Set(Clips.map((Clip) => Clip.lesson))).sort((A, B) => A - B);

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
      <p className="bs-vid-note">Staff only: students never see these. Each video plays one activity from start to end, answer included, as the pack recorded it for Lessons 1 to 4.</p>
      {Library.data.numberQuest ? (
        <section className="bs-vid-quest">
          <h3 className="bs-vid-h3">Number Quest</h3>
          <VideoClip Quest Label="Play the Number Quest video" />
        </section>
      ) : null}
      <div className="bs-vid-bands" role="group" aria-label="Content level">
        {Bands.map((Code) => (
          <button key={Code} type="button" aria-pressed={Shown === Code} className={`bs-vid-band ${Shown === Code ? "is-on" : ""}`} onClick={() => SetBand(Code)}>{Code}</button>
        ))}
      </div>
      {Lessons.map((Lesson) => (
        <section key={`${Shown}-${Lesson}`} className="bs-vid-lesson">
          <h3 className="bs-vid-h3">{Shown} · Lesson {Lesson}</h3>
          <ul className="bs-vid-grid">
            {Clips.filter((Clip) => Clip.lesson === Lesson).map((Clip) => (
              <li key={Clip.sheet} className="bs-vid-card">
                <p className="bs-vid-title"><span className="bs-vid-dps">DPS {Clip.sheet}</span> {Title(Clip.format)}</p>
                <VideoClip Band={Shown} Lesson={Lesson} Sheet={Clip.sheet} Label="Play" />
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
