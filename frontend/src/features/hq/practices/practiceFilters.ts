import { practiceStanding } from "@/components/shared/practices/practiceStanding";
import type { HqPractice } from "@/lib/api/types";
import { isClosed, isEndingSoon, isLive, practiceToday } from "../practiceStatus";

const PRACTICES_PATH = "/hq/practices";

export type PracticeFilter = "all" | "live" | "active" | "trial" | "ending" | "ended" | "blocked" | "closed";

export const PRACTICE_FILTERS: readonly PracticeFilter[] = ["all", "live", "active", "trial", "ending", "ended", "blocked", "closed"];

export function isPracticeFilter(value: string | null): value is PracticeFilter {
  return value !== null && (PRACTICE_FILTERS as readonly string[]).includes(value);
}

export function inPracticeFilter(practice: HqPractice, filter: PracticeFilter, now: Date = new Date()): boolean {
  if (filter === "all") return true;
  if (filter === "live") return isLive(practice);
  if (filter === "ending") return isEndingSoon(practice, practiceToday(practice, now));
  if (filter === "closed") return isClosed(practice);
  return practiceStanding(practice) === filter;
}

export function countPractices(practices: HqPractice[], filter: PracticeFilter, now: Date = new Date()): number {
  return practices.filter((practice) => inPracticeFilter(practice, filter, now)).length;
}

export function practicesPath(filter: PracticeFilter): string {
  return filter === "all" ? PRACTICES_PATH : `${PRACTICES_PATH}?status=${filter}`;
}
