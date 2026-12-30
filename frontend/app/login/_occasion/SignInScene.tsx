"use client";

// The day's cut scene, straight after sign-in (Shailesh, 25 Dec 2026: "ideally
// it should be instant"). It is built out of sight while the person signs in,
// so it starts the moment they are in, and the dashboard opens when it ends.
// Nothing here can hold a sign-in up: any doubt, and the dashboard opens as on
// any other day.

import { forwardRef, useCallback, useEffect, useImperativeHandle, useRef, useState } from "react";
import { AnyoneSawHere, RememberHere, SavesData, SeenHere } from "@/components/occasions/occasionMemory";
import { OccasionOverlay, PrefetchOccasionScene, PreloadOpening, type FestivalYear } from "@/components/occasions/OccasionOverlay";
import { getOccasionToday, markOccasionSeen, type OccasionToday } from "@/lib/api/occasions";

export type SignInSceneHandle = {
  /** The person has pressed Login: a strong computer builds the scene while the server answers. */
  Prepare: () => void;
  /** They are in. True once the scene has played; false when there is none to play. */
  Play: (PersonId: string) => Promise<boolean>;
};

/** Builds the scene without the person noticing. Everyone else sees its opening picture first. */
const Strong = () => window.innerWidth >= 900 && (navigator.hardwareConcurrency || 0) >= 8;

/** Longer than anyone reads the wish: then the dashboard opens whatever the scene is doing. */
const CEILING_MS = 90_000;

const Within = <T,>(Job: Promise<T>, Ms: number, Otherwise: T) => Promise.race([Job.catch(() => Otherwise), new Promise<T>((Resolve) => window.setTimeout(() => Resolve(Otherwise), Ms))]);

const SignInScene = forwardRef<SignInSceneHandle, { Occasion: FestivalYear }>(function SignInScene({ Occasion: { key: Occasion, year: Year } }, Ref) {
  const [Built, SetBuilt] = useState(false);
  const [Wish, SetWish] = useState<OccasionToday | null>(null);
  const Finish = useRef<(() => void) | null>(null);

  // if the scene ever breaks and is taken away, the sign-in goes on without it
  useEffect(() => () => Finish.current?.(), []);

  // the files, once the page itself has settled
  useEffect(() => {
    if (SavesData() || AnyoneSawHere(Occasion)) return;
    let Idle = 0;
    const Timer = window.setTimeout(() => {
      PreloadOpening({ key: Occasion, year: Year });
      void PrefetchOccasionScene({ key: Occasion, year: Year }).then((Here) => {
        // a strong computer builds it now; on a phone nothing is built until
        // the person is in, so typing stays quick
        if (Here && Strong()) Idle = window.setTimeout(() => SetBuilt(true), 400);
      });
    }, 1200);
    return () => {
      window.clearTimeout(Timer);
      window.clearTimeout(Idle);
    };
  }, [Occasion, Year]);

  useImperativeHandle(
    Ref,
    () => ({
      Prepare: () => {
        if (Strong() && !SavesData() && !AnyoneSawHere(Occasion)) SetBuilt(true);
      },
      Play: async (PersonId) => {
        if (SavesData() || document.hidden || SeenHere(Occasion, PersonId)) return false;
        const Today = await Within(getOccasionToday(), 1500, null);
        if (!Today || Today.key !== Occasion || Today.seen || Today.hold) return false;
        const Scene = new Promise<void>((Resolve) => {
          Finish.current = Resolve;
          SetWish(Today);
          SetBuilt(true);
        });
        await Within(Scene, CEILING_MS, undefined);
        RememberHere(Today.key, Today.personId);
        await Within(markOccasionSeen(Today.key), 900, undefined);
        return true;
      },
    }),
    [Occasion],
  );

  const OnDone = useCallback(() => Finish.current?.(), []);
  return Built ? <OccasionOverlay Occasion={{ key: Occasion, year: Year }} Wish={Wish} Show={Boolean(Wish)} After="Opening Your Dashboard…" OnDone={OnDone} /> : null;
});

export default SignInScene;
