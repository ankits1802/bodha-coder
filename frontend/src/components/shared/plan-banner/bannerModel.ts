import type { PlanStatus } from "@/lib/api/types";
import { formatCalendarDay } from "@/lib/format";
import { PLAN_BANNER_TEXT } from "./strings";

export type BannerKind = "past_due" | "trial";

export interface BannerView {
  kind: BannerKind;
  tone: "ok" | "warn";
  text: string;
  action: string;
}

const DISMISS_PREFIX = "bodha.planBanner";

const words = PLAN_BANNER_TEXT;

export function bannerFor(status: PlanStatus): BannerView | null {
  if (status.standing === "past_due") {
    return { kind: "past_due", tone: "warn", text: words.pastDue(formatCalendarDay(status.renews_on, "year")), action: words.fixPayment };
  }
  if (status.standing === "trial" && status.trial_days_left !== null) {
    const tone = status.ending_soon ? "warn" : "ok";
    return { kind: "trial", tone, text: words.trialLeft(status.trial_days_left), action: words.choosePlan };
  }
  return null;
}

export function dismissalKey(practiceId: string, userId: string): string {
  return `${DISMISS_PREFIX}.${practiceId}.${userId}`;
}

export function dismissalOf(kind: BannerKind, day: string): string {
  return `${kind}:${day}`;
}

export function readDismissal(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

export function saveDismissal(key: string, dismissal: string): void {
  try {
    window.localStorage.setItem(key, dismissal);
  } catch {
    return;
  }
}
