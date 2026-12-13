"use client";

import { useLayoutEffect, useRef, useState, type RefObject } from "react";

export interface ScrollEdges {
  start: boolean;
  end: boolean;
}

export type PinnedEdge = "start" | "end";

const NONE: ScrollEdges = { start: false, end: false };
const SLACK = 1;

export function edgesOf(box: Pick<HTMLElement, "scrollWidth" | "clientWidth" | "scrollLeft">): ScrollEdges {
  const hidden = box.scrollWidth - box.clientWidth;
  if (hidden <= SLACK) return NONE;
  return { start: box.scrollLeft > SLACK, end: box.scrollLeft < hidden - SLACK };
}

export function isScrolling(edges: ScrollEdges): boolean {
  return edges.start || edges.end;
}

export function hiddenEdges(edges: ScrollEdges, pinned?: PinnedEdge): ScrollEdges {
  return { start: edges.start && pinned !== "start", end: edges.end && pinned !== "end" };
}

export function fadeClass(edges: ScrollEdges): string {
  if (edges.start && edges.end) return "fade-x";
  if (edges.start) return "fade-start";
  return edges.end ? "fade-end" : "";
}

export function pinnedShadow(edges: ScrollEdges, pinned?: PinnedEdge): string {
  if (pinned === "end" && edges.end) return "pinned-shadow-end";
  return pinned === "start" && edges.start ? "pinned-shadow-start" : "";
}

export function useScrollEdges<T extends HTMLElement>(): [RefObject<T | null>, ScrollEdges] {
  const ref = useRef<T>(null);
  const [edges, setEdges] = useState<ScrollEdges>(NONE);

  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return;
    const measure = () =>
      setEdges((current) => {
        const next = edgesOf(element);
        return next.start === current.start && next.end === current.end ? current : next;
      });
    measure();
    element.addEventListener("scroll", measure, { passive: true });
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
    observer?.observe(element);
    for (const child of element.children) observer?.observe(child);
    return () => {
      element.removeEventListener("scroll", measure);
      observer?.disconnect();
    };
  }, []);

  return [ref, edges];
}
