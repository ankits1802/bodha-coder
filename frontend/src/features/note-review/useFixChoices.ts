"use client";

import { useState } from "react";
import { messageOf } from "@/lib/api/errors";
import { chooseFix } from "@/lib/api/notes";
import type { FixItem, NoteDetail } from "@/lib/api/types";
import { isLeftOut, type FixChoices } from "./fixChoices";

export function useFixChoices(noteId: string, onReplace: (detail: NoteDetail) => void): FixChoices {
  const [savingKey, setSavingKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function toggle(item: FixItem): Promise<void> {
    if (savingKey !== null) return;
    setSavingKey(item.key);
    setError(null);
    try {
      onReplace(await chooseFix(noteId, item.key, !isLeftOut(item)));
    } catch (caught: unknown) {
      setError(messageOf(caught));
    } finally {
      setSavingKey(null);
    }
  }

  return { savingKey, error, toggle: (item) => void toggle(item) };
}
