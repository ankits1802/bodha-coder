"use client";

import { useCallback, useEffect, useState } from "react";

export type MarkUnfinished = (key: string, unfinished: boolean) => void;

export interface UnfinishedParts {
  any: boolean;
  mark: MarkUnfinished;
}

export function useUnfinishedParts(): UnfinishedParts {
  const [parts, setParts] = useState<readonly string[]>([]);
  const mark = useCallback((key: string, unfinished: boolean) => {
    setParts((current) => {
      const others = current.filter((part) => part !== key);
      return unfinished ? [...others, key] : others;
    });
  }, []);
  return { any: parts.length > 0, mark };
}

export function useUnfinished(mark: MarkUnfinished, key: string, unfinished: boolean): void {
  useEffect(() => {
    if (!unfinished) return;
    mark(key, true);
    return () => mark(key, false);
  }, [mark, key, unfinished]);
}
