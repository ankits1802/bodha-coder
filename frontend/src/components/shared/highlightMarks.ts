import type { KeyboardEvent } from "react";
import type { HighlightTone } from "@/lib/highlight";

export type MarkHandler = (keys: string[], element: HTMLElement, opener?: HTMLElement) => void;

export const HIGHLIGHT_TONES: Record<HighlightTone, string> = {
  ok: "hl-ok",
  warn: "hl-warn",
  bad: "hl-bad",
};

export const FOCUSED_HIGHLIGHT = "hl-focus";

export const HIGHLIGHT_OPENER =
  "cursor-pointer scroll-mt-16 scroll-mb-32 rounded-[3px] focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus";

export const FOCUSED_ON_PAPER = "rounded-[2px] outline-2 outline-offset-1 outline-ink";

export const OPENER_ON_PAPER =
  "cursor-pointer scroll-mt-16 scroll-mb-32 rounded-[3px] focus-visible:outline-2 focus-visible:outline-dashed focus-visible:outline-offset-3 focus-visible:outline-ink";

export function opensOnKey(open: (element: HTMLElement) => void): (event: KeyboardEvent<HTMLElement>) => void {
  return (event) => {
    if (event.key !== "Enter" && event.key !== " ") return;
    event.preventDefault();
    open(event.currentTarget);
  };
}
