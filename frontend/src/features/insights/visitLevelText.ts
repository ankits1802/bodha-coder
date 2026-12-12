import { recentMonths } from "@/components/shared/month-picker/months";
import type { VisitLevelPeriod } from "@/lib/api/types";
import { formatCount } from "@/lib/format";

const QUARTER_TEXT = /^(\d{4})-Q([1-4])$/;
const MONTHS_PER_QUARTER = 3;
const QUARTERS_SHOWN = 12;

export const VISIT_LEVELS_TEXT = {
  title: "Visit levels by provider",
  periodLabel: "Period",
  periods: { month: "Month", quarter: "Quarter" } satisfies Record<VisitLevelPeriod, string>,
  chosenLabel: { month: "Month", quarter: "Quarter" } satisfies Record<VisitLevelPeriod, string>,
  quarter: (year: string, number: string) => `Q${number} ${year}`,
  loading: "Loading visit levels",
  empty: "No visits read in this period",
  retry: "Try again",
  shareTitle: (code: string, period: string) => `${code} share · ${period}`,
  practice: (share: string) => `Practice ${share}`,
  providersLabel: "Providers",
  noShares: "No subsequent nursing facility visits read in this period",
  shareBar: (provider: string, share: string) => `${provider}, ${share}`,
  seenOftenTitle: (period: string) => `Patients seen often · ${period}`,
  threshold: (count: number) => `${formatCount(count)} or more visits by one provider`,
  noneSeenOften: "No patient seen this often",
} as const;

export function quarterOf(month: string): string {
  const [year, number] = month.split("-");
  return `${year}-Q${Math.floor((Number(number) - 1) / MONTHS_PER_QUARTER) + 1}`;
}

export function recentQuarters(today: string): string[] {
  const quarters = recentMonths(today, QUARTERS_SHOWN * MONTHS_PER_QUARTER).map(quarterOf);
  return [...new Set(quarters)].slice(0, QUARTERS_SHOWN);
}

export function quarterLabel(quarter: string): string {
  const found = QUARTER_TEXT.exec(quarter);
  return found ? VISIT_LEVELS_TEXT.quarter(found[1] ?? "", found[2] ?? "") : quarter;
}

export function chosenValue(value: string | null, values: readonly string[]): string {
  return value !== null && values.includes(value) ? value : (values[0] ?? "");
}
