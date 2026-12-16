"use client";

import { useEffect, useEffectEvent, useState } from "react";
import type { QueryChanges } from "@/hooks/useQueryParams";

export const SEARCH_PAUSE_MS = 300;

export function useActivitySearch(applied: string, update: (changes: QueryChanges) => void): [string, (search: string) => void] {
  const [search, setSearch] = useState(applied);
  const apply = useEffectEvent((wanted: string) => update({ q: wanted || null, offset: null }));

  useEffect(() => {
    const wanted = search.trim();
    if (wanted === applied) return;
    const timer = setTimeout(() => apply(wanted), SEARCH_PAUSE_MS);
    return () => clearTimeout(timer);
  }, [search, applied]);

  return [search, setSearch];
}
