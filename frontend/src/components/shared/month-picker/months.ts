import { addMonths, dayInMonth, parseIsoDate } from "@/lib/dates";
import { formatMonthYear } from "@/lib/format";

export const MONTHS_SHOWN = 12;
export const MONTH_PARAM = "month";
const MONTH_TEXT = /^(\d{4})-(\d{2})$/;

export function recentMonths(today: string, count: number = MONTHS_SHOWN): string[] {
  const day = parseIsoDate(today);
  if (!day) return [];
  const first = dayInMonth(day.year, day.month, 1);
  return Array.from({ length: count }, (_, index) => (addMonths(first, -index) ?? first).slice(0, 7));
}

export function chosenMonth(value: string | null, months: readonly string[]): string {
  return months.find((month) => month === value) ?? months[0] ?? "";
}

export function monthLabel(month: string): string {
  const found = MONTH_TEXT.exec(month);
  return found ? formatMonthYear(Number(found[1]), Number(found[2])) : month;
}
