"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import { isWideScreen } from "@/lib/media";

export const COMPACT_AFTER = 24;
export const COMPACT_ROOM = 240;

type PaneScroll = Pick<HTMLElement, "scrollTop" | "scrollHeight" | "clientHeight">;

export function compactAfterScroll(pane: PaneScroll, compact: boolean): boolean {
  const range = pane.scrollHeight - pane.clientHeight;
  if (range <= 0) return compact;
  if (pane.scrollTop <= 0) return false;
  return compact || (pane.scrollTop > COMPACT_AFTER && range > COMPACT_ROOM);
}

export function useCompactHeader(panes: RefObject<HTMLElement | null>, header: RefObject<HTMLElement | null>) {
  const [compact, setCompact] = useState(false);
  const focusHeading = useRef(false);

  useEffect(() => {
    const root = panes.current;
    if (!root) return;
    const scrolled = (event: Event) => {
      const pane = event.target;
      if (!(pane instanceof HTMLElement) || !isWideScreen() || header.current?.contains(document.activeElement)) return;
      setCompact((now) => compactAfterScroll(pane, now));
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
