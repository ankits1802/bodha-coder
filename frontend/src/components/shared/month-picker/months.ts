import { addMonths, dayInMonth, parseIsoDate } from "@/lib/dates";
import { formatMonthYear } from "@/lib/format";

export const MONTHS_SHOWN = 36;
export const MONTH_PARAM = "month";
const MONTH_TEXT = /^(\d{4})-(\d{2})$/;
const MONTHS_IN_YEAR = 12;

export function recentMonths(today: string, count: number = MONTHS_SHOWN): string[] {
  const day = parseIsoDate(today);
  if (!day) return [];
  const first = dayInMonth(day.year, day.month, 1);
  return Array.from({ length: count }, (_, index) => (addMonths(first, -index) ?? first).slice(0, 7));
}

function isMonth(value: string): boolean {
  const found = MONTH_TEXT.exec(value);
  if (!found) return false;
  const [year, month] = [Number(found[1]), Number(found[2])];
  return year >= 1 && month >= 1 && month <= MONTHS_IN_YEAR;
}

export function chosenMonth(value: string | null, months: readonly string[]): string {
  const current = months[0] ?? "";
  if (value === null || !isMonth(value) || value > current) return current;
  return value;
}

export function monthsWith(months: readonly string[], month: string): string[] {
  return month === "" || months.includes(month) ? [...months] : [...months, month];
}

export function monthLabel(month: string): string {
  const found = MONTH_TEXT.exec(month);
  return found ? formatMonthYear(Number(found[1]), Number(found[2])) : month;
}
