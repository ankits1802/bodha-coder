"use client";

import { createContext, useContext, useMemo, useState } from "react";

export interface QuoteFocus {
  focused: string | null;
  focus: (quote: string) => void;
}

export interface FocusedQuote {
  quote: string;
  turn: number;
}

export const QuoteFocusContext = createContext<QuoteFocus | null>(null);

export function useQuoteFocus(): QuoteFocus | null {
  return useContext(QuoteFocusContext);
}

export function useFocusedQuote(): { focused: FocusedQuote | null; api: QuoteFocus } {
  const [focused, setFocused] = useState<FocusedQuote | null>(null);
  const api = useMemo<QuoteFocus>(
    () => ({
      focused: focused?.quote ?? null,
      focus: (quote) => setFocused((current) => ({ quote, turn: (current?.turn ?? 0) + 1 })),
    }),
    [focused],
  );
  return { focused, api };
}
