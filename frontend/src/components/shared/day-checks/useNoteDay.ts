"use client";

import { useRemote, type Remote } from "@/hooks/useRemote";
import { getNoteDay } from "@/lib/api/defensibility";
import type { NoteDay } from "@/lib/api/types";

export function useNoteDay(noteId: string): Remote<NoteDay> {
  return useRemote(`note-day:${noteId}`, () => getNoteDay(noteId));
}
