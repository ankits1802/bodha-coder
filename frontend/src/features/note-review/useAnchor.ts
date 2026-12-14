"use client";

import { useEffect } from "react";
import { prefersReducedMotion } from "@/lib/media";

export function useAnchor(anchor: string | null, onReached: () => void): void {
  useEffect(() => {
    if (anchor === null) return;
    const frame = window.requestAnimationFrame(() => {
      document.getElementById(anchor)?.scrollIntoView({ block: "start", behavior: prefersReducedMotion() ? "auto" : "smooth" });
      onReached();
    });
    return () => window.cancelAnimationFrame(frame);
  }, [anchor, onReached]);
}
