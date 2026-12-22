"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import { isLowTablet, isWideScreen } from "@/lib/media";

export const COMPACT_AFTER = 24;
export const PANE = { "data-review-pane": "" } as const;
const PANE_SCROLLERS = "[data-review-pane], [data-review-pane] [data-pdf-pages]";

type PaneScroll = Pick<HTMLElement, "scrollTop" | "scrollHeight" | "clientHeight">;

export interface PanesNow {
  atTop: boolean;
  room: number;
}

export function compactAfterScroll(pane: PaneScroll, compact: boolean, panes: PanesNow): boolean {
  if (panes.atTop) return false;
  if (compact) return true;
  return pane.scrollTop > COMPACT_AFTER && pane.scrollHeight - pane.clientHeight > panes.room;
}

function panesNow(root: HTMLElement, header: HTMLElement | null): PanesNow {
  const atTop = [...root.querySelectorAll<HTMLElement>(PANE_SCROLLERS)].every((pane) => pane.scrollTop <= 0);
  return { atTop, room: header?.firstElementChild?.getBoundingClientRect().height ?? 0 };
}

function controlFocusedIn(header: HTMLElement | null): boolean {
  const focused = document.activeElement;
  return Boolean(header?.contains(focused)) && !(focused instanceof HTMLHeadingElement);
}

export function useCompactHeader(panes: RefObject<HTMLElement | null>, header: RefObject<HTMLElement | null>) {
  const [compact, setCompact] = useState(isLowTablet);
  const focusHeading = useRef(false);

  useEffect(() => {
    const root = panes.current;
    if (!root) return;
    const scrolled = (event: Event) => {
      const pane = event.target;
      if (!(pane instanceof HTMLElement) || !pane.matches(PANE_SCROLLERS) || !isWideScreen() || isLowTablet() || controlFocusedIn(header.current)) return;
      const now = panesNow(root, header.current);
      setCompact((was) => compactAfterScroll(pane, was, now));
    };
    root.addEventListener("scroll", scrolled, { capture: true, passive: true });
    return () => root.removeEventListener("scroll", scrolled, { capture: true });
  }, [panes, header]);

  useEffect(() => {
    if (compact || !focusHeading.current) return;
    focusHeading.current = false;
    header.current?.querySelector<HTMLElement>("h1")?.focus();
  }, [compact, header]);

  function expand(): void {
    focusHeading.current = true;
    setCompact(false);
  }

  return { compact, expand };
}
