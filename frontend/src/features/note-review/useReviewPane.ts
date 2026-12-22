"use client";

import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { isWideScreen } from "@/lib/media";
import type { QuoteFocus } from "./quoteFocus";

export type ReviewPane = "note" | "findings";

interface Place {
  top: number;
  focus: HTMLElement | null;
}

export interface ReviewPanes {
  pane: ReviewPane;
  canReturn: boolean;
  choose: (pane: ReviewPane) => void;
  toFindings: () => void;
  goBack: () => void;
  quotes: QuoteFocus;
}

function placeNow(): Place {
  const focus = document.activeElement;
  return { top: document.documentElement.scrollTop, focus: focus instanceof HTMLElement ? focus : null };
}

export function useReviewPane(quotes: QuoteFocus): ReviewPanes {
  const [pane, setPane] = useState<ReviewPane>("findings");
  const [finding, setFinding] = useState<Place | null>(null);
  const left = useRef<Partial<Record<ReviewPane, number>>>({});
  const restore = useRef<Place | null>(null);

  useLayoutEffect(() => {
    const place = restore.current;
    restore.current = null;
    if (!place) return;
    document.documentElement.scrollTop = place.top;
    place.focus?.focus({ preventScroll: true });
  }, [pane]);

  function choose(next: ReviewPane): void {
    if (next === pane) return;
    left.current[pane] = document.documentElement.scrollTop;
    restore.current = { top: left.current[next] ?? 0, focus: null };
    setFinding(null);
    setPane(next);
  }

  function goBack(): void {
    restore.current = finding;
    setFinding(null);
    setPane("findings");
  }

  const watched = useMemo<QuoteFocus>(
    () => ({
      focused: quotes.focused,
      focus: (quote) => {
        if (pane === "findings" && !isWideScreen()) {
          setFinding(placeNow());
          setPane("note");
        }
        quotes.focus(quote);
      },
    }),
    [quotes, pane],
  );

  function toFindings(): void {
    setFinding(null);
    setPane("findings");
  }

  return { pane, canReturn: finding !== null && pane === "note", choose, toFindings, goBack, quotes: watched };
}
