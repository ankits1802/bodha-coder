"use client";

import { useEffect, useRef, type RefObject } from "react";
import { prefersReducedMotion } from "@/lib/media";

export function opensAtOnce(): boolean {
  return prefersReducedMotion() || typeof IntersectionObserver === "undefined";
}

export function useOpenOnView<T extends Element>(watching: boolean, onSeen: () => void): RefObject<T | null> {
  const ref = useRef<T>(null);
  useEffect(() => {
    const element = ref.current;
    if (!watching || element === null || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) onSeen();
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [watching, onSeen]);
  return ref;
}
