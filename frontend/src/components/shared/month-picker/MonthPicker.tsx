"use client";

import { Select } from "@/components/ui/Select";
import { useQueryParams } from "@/hooks/useQueryParams";
import { SHARED_TEXT } from "../strings";
import { MONTH_PARAM, chosenMonth, monthLabel, monthsWith, recentMonths } from "./months";

export interface ChosenMonth {
  months: string[];
  month: string;
}

export function useChosenMonth(today: string): ChosenMonth {
  const params = useQueryParams();
  const recent = recentMonths(today);
  const month = chosenMonth(params.get(MONTH_PARAM), recent);
  return { months: monthsWith(recent, month), month };
}

export function MonthPicker({ months, month }: ChosenMonth) {
  const params = useQueryParams();
  return (
    <Select
      variant="filter"
      label={SHARED_TEXT.monthPicker.label}
      value={month}
      options={months.map((value) => ({ value, label: monthLabel(value) }))}
      onChange={(value) => params.update({ [MONTH_PARAM]: value === months[0] ? null : value })}
    />
  );
}
