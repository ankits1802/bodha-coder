"use client";

import { useRef, useState } from "react";
import { isWithin } from "@/lib/dates";
import { formatCalendarDay, parseCalendarDay } from "@/lib/format";

export type DateProblem = "unread" | "outside";

export interface DateText {
  shown: string;
  problem: DateProblem | null;
  editing: boolean;
  type: (text: string) => void;
  settle: () => void;
  revert: () => void;
  forget: () => void;
}

interface DateTextOptions {
  min?: string;
  max?: string;
  onUnread?: (text: string) => void;
}

export function useDateText(value: string | null, onChange: (value: string | null) => void, { min, max, onUnread }: DateTextOptions): DateText {
  const [draft, setDraft] = useState<string | null>(null);
  const [problem, setProblem] = useState<DateProblem | null>(null);
  const replaced = useRef<{ value: string | null } | null>(null);
  const accepted = (text: string): string | null => {
    const day = parseCalendarDay(text);
    return day && isWithin(day, min, max) ? day : null;
  };

  function type(text: string): void {
    setDraft(text);
    setProblem(null);
    const day = text.trim() ? accepted(text) : null;
    if (text.trim() && !day) {
      if (onUnread) replaced.current ??= { value };
      onUnread?.(text);
      return;
    }
    replaced.current = null;
    if (!text.trim() && value !== null) onChange(null);
    if (day && day !== value) onChange(day);
  }

  function settle(): void {
    if (draft === null) return;
    if (!draft.trim() || accepted(draft)) setDraft(null);
    else setProblem(parseCalendarDay(draft) ? "outside" : "unread");
  }

  function forget(): void {
    replaced.current = null;
    setDraft(null);
    setProblem(null);
  }

  function revert(): void {
    const before = replaced.current;
    forget();
    if (before) onChange(before.value);
  }

  const shown = draft ?? (value ? formatCalendarDay(value, "year") : "");
  return { shown, problem, editing: draft !== null, type, settle, revert, forget };
}
