"use client";

import { useEffect, type RefObject } from "react";

const PROPERTY = "--keyboard";

export function useKeyboardInset(ref: RefObject<HTMLElement | null>, active: boolean): void {
  useEffect(() => {
    const view = window.visualViewport;
    const element = ref.current;
    if (!active || !view || !element) return;
    const measure = () => {
      const covered = Math.max(window.innerHeight - view.height - view.offsetTop, 0);
      element.style.setProperty(PROPERTY, `${Math.round(covered)}px`);
    };
    measure();
    view.addEventListener("resize", measure);
    view.addEventListener("scroll", measure);
    return () => {
      view.removeEventListener("resize", measure);
      view.removeEventListener("scroll", measure);
    };
  }, [ref, active]);
}
