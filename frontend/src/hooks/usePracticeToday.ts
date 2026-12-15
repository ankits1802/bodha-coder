"use client";

import { useState } from "react";
import { practiceDay } from "@/lib/dates";
import { useSession } from "@/lib/session/useSession";

export function usePracticeToday(): string {
  const { user } = useSession();
  const [now] = useState(() => new Date());
  return practiceDay(now, user?.practice?.time_zone);
}
