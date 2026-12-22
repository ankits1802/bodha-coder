"use client";

import { practiceDay } from "@/lib/dates";
import { useSession } from "@/lib/session/useSession";
import { useNow } from "./useNow";

export function usePracticeToday(): string {
  const { user } = useSession();
  return practiceDay(useNow(), user?.practice?.time_zone);
}
