"use client";

import { useState } from "react";
import type { UploadEntry } from "../uploadEntries";

export interface RemovedParts {
  parts: UploadEntry[];
  add: (entry: UploadEntry, listed: readonly UploadEntry[]) => void;
  forget: (sourceId: string) => void;
  clear: () => void;
}

export function useRemovedParts(): RemovedParts {
  const [parts, setParts] = useState<UploadEntry[]>([]);

  function forget(sourceId: string): void {
    setParts((current) => current.filter((entry) => entry.part?.sourceId !== sourceId));
  }

  function add(entry: UploadEntry, listed: readonly UploadEntry[]): void {
    const sourceId = entry.part?.sourceId;
    if (sourceId === undefined) return;
    const others = listed.some((other) => other.id !== entry.id && other.part?.sourceId === sourceId);
    if (others) setParts((current) => [...current, entry]);
    else forget(sourceId);
  }

  return { parts, add, forget, clear: () => setParts([]) };
}
