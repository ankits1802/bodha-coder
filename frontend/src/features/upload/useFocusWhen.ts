"use client";

import { useEffect, useRef, type RefObject } from "react";

export function useFocusWhen<T extends HTMLElement>(shown: unknown): RefObject<T | null> {
  const target = useRef<T>(null);
  useEffect(() => {
    if (shown) target.current?.focus();
  }, [shown]);
  return target;
}
