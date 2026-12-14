"use client";

// The Brain Smart card on a DPS result page (the client's A4): the round
// that DPS unlocked, with Start. The DPS result stays on screen; the student
// chooses when to start. Shown only where Brain Smart is on and approved.

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Brain, CheckCircle2, ChevronRight, Clock3, RotateCcw } from "lucide-react";
import { getBrainSmartCardAfterAttempt } from "@/lib/api/brainSmart";
import { RoundLength } from "@/lib/brainSmartTime";

export function BrainSmartCard({ AttemptId }: { AttemptId: string }) {
  const Query = useQuery({
    queryKey: ["brain-smart-card", AttemptId],
    queryFn: () => getBrainSmartCardAfterAttempt(AttemptId),
    staleTime: 15_000,
  });
  const Card = Query.data;
  if (!Card || !Card.available || !Card.assignmentId || Card.status === "PAUSED" || Card.status === "WITHDRAWN") return null;
  const Done = Card.status === "DONE";
  const Again = Card.status === "INTERRUPTED" || Card.status === "IN_PROGRESS";
  return (
    <section className="mp-bs-card" aria-labelledby={`bs-card-${Card.assignmentId}`}>
      <span className="mp-bs-card-mark" aria-hidden="true"><Brain size={22} /></span>
      <div className="min-w-0 flex-1">
        <p className="mp-bs-eyebrow">MathPath Brain Smart · Sheet {Card.sheet}</p>
        <h2 id={`bs-card-${Card.assignmentId}`} className="mp-bs-card-title">{Card.title}</h2>
        <p className="mp-bs-card-meta">
          {Card.skill ? <span>{Card.skill}</span> : null}
          <span><Clock3 size={13} aria-hidden="true" /> {RoundLength(Card.durationSeconds)}</span>
          {Done ? <span className="mp-bs-card-done"><CheckCircle2 size={13} aria-hidden="true" /> {Card.points} / {Card.maxPoints}</span> : null}
        </p>
      </div>
      <Link href={`/student/brain-smart/${Card.assignmentId}`} className={Done ? "math-button-secondary" : "math-button-primary"}>
        {Done ? <>See Result <ChevronRight size={16} /></> : Again ? <><RotateCcw size={16} /> Start Again</> : <><Brain size={16} /> Start Brain Smart</>}
      </Link>
    </section>
  );
}
