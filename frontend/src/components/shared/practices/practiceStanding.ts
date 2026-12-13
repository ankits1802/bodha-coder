import type { StatusTone } from "@/components/ui/StatusDot";
import type { PracticeStatus } from "@/lib/api/types";
import { formatCalendarDay } from "@/lib/format";
import { PRACTICE_STATUS_LABELS } from "@/lib/labels";
import { PRACTICE_TEXT } from "./strings";

export const PRACTICE_STATUS_TONES: Record<PracticeStatus, StatusTone> = {
  active: "ok",
  trial: "low",
  ended: "bad",
  blocked: "bad",
  closed: "neutral",
  purged: "neutral",
};

const LIVE_STATUSES: readonly PracticeStatus[] = ["active", "trial"];

export interface PracticeDates {
  status: PracticeStatus;
  plan_ended: boolean;
  renews_on: string | null;
}

export function practiceStanding(practice: Pick<PracticeDates, "status" | "plan_ended">): PracticeStatus {
  return practice.plan_ended && LIVE_STATUSES.includes(practice.status) ? "ended" : practice.status;
}

export function practiceStandingView(practice: Pick<PracticeDates, "status" | "plan_ended">): { tone: StatusTone; label: string } {
  const standing = practiceStanding(practice);
  return { tone: PRACTICE_STATUS_TONES[standing], label: PRACTICE_STATUS_LABELS[standing] };
}

export function renewalWords(practice: PracticeDates): string | null {
  if (!practice.renews_on) return null;
  const day = formatCalendarDay(practice.renews_on, "year");
  return practiceStanding(practice) === "ended" ? PRACTICE_TEXT.ended(day) : PRACTICE_TEXT.renews(day);
}
