"use client";

import { useEffect, useRef } from "react";

export const ANCHOR_SETTLE_MS = 400;

function reach(anchor: string): void {
  document.getElementById(anchor)?.scrollIntoView({ block: "start", behavior: "auto" });
}

export function useAnchor(anchor: string | null, onReached: () => void): void {
  const reached = useRef(onReached);

  useEffect(() => {
    reached.current = onReached;
  }, [onReached]);

  useEffect(() => {
    if (anchor === null) return;
    let settle: number | undefined;
    const frame = window.requestAnimationFrame(() => {
      reach(anchor);
      settle = window.setTimeout(() => {
        reach(anchor);
        reached.current();
      }, ANCHOR_SETTLE_MS);
    });
    return () => {
      window.cancelAnimationFrame(frame);
      if (settle !== undefined) window.clearTimeout(settle);
    };
  }, [anchor]);
}
