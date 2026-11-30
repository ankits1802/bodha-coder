"use client";

import { useSession } from "@/lib/session/useSession";
import { lockedChecks, type LockedChecks } from "./checkList";

const NONE: LockedChecks = {};

export function useLockedChecks(): LockedChecks {
  const practice = useSession().user?.practice;
  return practice ? lockedChecks(practice.entitled_checks, practice.check_tiers) : NONE;
}
