"use client";

import { loadRemote } from "@/hooks/remoteCache";
import { useWhileReading } from "@/hooks/useWhileReading";
import { getNoteState } from "@/lib/api/notes";
import type { NoteStatus } from "@/lib/api/types";

const READING: readonly NoteStatus[] = ["queued", "reading"];

export function useReadingNote(noteId: string, status: NoteStatus | null, reload: () => void): void {
  useWhileReading(status !== null && READING.includes(status), () => {
    loadRemote(`note-state:${noteId}`, () => getNoteState(noteId), 0, false).then(
      (state) => {
        if (!READING.includes(state.status)) reload();
      },
      () => undefined,
    );
  });
}
