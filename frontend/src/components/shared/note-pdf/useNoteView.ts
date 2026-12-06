"use client";

import { useCallback, useState } from "react";

export type NoteView = "text" | "pdf";

export const NOTE_VIEW_KEY = "bodha.noteView";

function storedView(): NoteView {
  try {
    return typeof window !== "undefined" && window.localStorage.getItem(NOTE_VIEW_KEY) === "text" ? "text" : "pdf";
  } catch {
    return "pdf";
  }
}

function remember(view: NoteView): void {
  try {
    window.localStorage.setItem(NOTE_VIEW_KEY, view);
  } catch {
    return;
  }
}

export interface NoteViewChoice {
  view: NoteView;
  failed: boolean;
  choose: (view: NoteView) => void;
  showText: () => void;
  fail: () => void;
}

export function useNoteView(): NoteViewChoice {
  const [chosen, setChosen] = useState<NoteView>(storedView);
  const [textForNow, setTextForNow] = useState(false);
  const [failed, setFailed] = useState(false);
  const fail = useCallback(() => setFailed(true), []);
  const showText = useCallback(() => setTextForNow(true), []);
  const choose = useCallback((view: NoteView) => {
    remember(view);
    setChosen(view);
    setTextForNow(false);
    setFailed(false);
  }, []);
  return { view: failed || textForNow ? "text" : chosen, failed, choose, showText, fail };
}
