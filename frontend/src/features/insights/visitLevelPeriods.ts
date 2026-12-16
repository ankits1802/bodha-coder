import { recentMonths } from "@/components/shared/month-picker/months";
import { VISIT_LEVELS_TEXT } from "./strings";

const QUARTER_TEXT = /^(\d{4})-Q([1-4])$/;
const MONTHS_PER_QUARTER = 3;
const QUARTERS_SHOWN = 12;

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
