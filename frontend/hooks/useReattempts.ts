"use client";

import { useQuery } from "@tanstack/react-query";
import { getStudentReattempts, getTeacherReattempts } from "@/lib/api/reattempts";
import { useShowDemo } from "@/lib/demoSwitch";

// Read again on every visit, and when the tab is looked at again after half a
// minute, so the count drops as soon as a sheet is done. The alert and the page share one
// key, so they always show the same figure.
const Fresh = { staleTime: 30_000, refetchOnMount: "always", refetchOnWindowFocus: true } as const;

export function useTeacherReattempts(Enabled: boolean) {
  const ShowDemo = useShowDemo();
  return useQuery({ queryKey: ["teacher-re-attempts", ShowDemo], queryFn: getTeacherReattempts, enabled: Enabled, ...Fresh });
}

export function useStudentReattempts(Enabled: boolean) {
  return useQuery({ queryKey: ["student-re-attempts"], queryFn: getStudentReattempts, enabled: Enabled, ...Fresh });
}
