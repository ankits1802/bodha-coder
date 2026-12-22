"use client";

import { useEffect, useState, type RefObject } from "react";
import { prefersReducedMotion } from "@/lib/media";
import { pageAtLine } from "./zoom";

const NEAR_MARGIN = "100% 0px";
const PAGE_SELECTOR = "[data-page]";

function pageNumberOf(element: Element): number {
  return element instanceof HTMLElement ? Number(element.dataset.page ?? 0) : 0;
}

function everyPage(count: number): ReadonlySet<number> {
  return new Set(Array.from({ length: count }, (_, index) => index + 1));
}

function nearAfter(current: ReadonlySet<number>, entries: IntersectionObserverEntry[]): ReadonlySet<number> {
  const next = new Set(current);
  for (const entry of entries) {
    const page = pageNumberOf(entry.target);
    if (entry.isIntersecting) next.add(page);
    else next.delete(page);
  }
  return next;
}

interface NearOptions {
  within?: "container" | "viewport";
  arranged?: string;
}

export function useNearPages(root: RefObject<HTMLElement | null>, count: number, { within = "container", arranged = "" }: NearOptions = {}): ReadonlySet<number> {
  const [near, setNear] = useState<ReadonlySet<number>>(() =>
    typeof IntersectionObserver === "undefined" ? everyPage(count) : new Set([1]),
  );
  useEffect(() => {
    const container = root.current;
    if (!container || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver((entries) => setNear((current) => nearAfter(current, entries)), {
      root: within === "container" ? container : null,
      rootMargin: NEAR_MARGIN,
    });
    container.querySelectorAll(PAGE_SELECTOR).forEach((page) => observer.observe(page));
    return () => observer.disconnect();
  }, [root, count, within, arranged]);
  return near;
}

export function useCurrentPage(root: RefObject<HTMLElement | null>, onPage: (page: number) => void): void {
  useEffect(() => {
    const container = root.current;
    if (!container) return;
    let frame = 0;
    const measure = () => {
      frame = 0;
      const line = container.getBoundingClientRect().top + container.clientHeight / 2;
      const tops = [...container.querySelectorAll(PAGE_SELECTOR)].map((page) => page.getBoundingClientRect().top);
      onPage(pageAtLine(tops, line));
    };
    const onScroll = () => {
      if (frame === 0) frame = requestAnimationFrame(measure);
    };
    measure();
    container.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      container.removeEventListener("scroll", onScroll);
      cancelAnimationFrame(frame);
    };
  }, [root, onPage]);
}

export function useFocusedMark(root: RefObject<HTMLElement | null>, turn: number, placed: boolean): void {
  useEffect(() => {
    if (turn === 0 || !placed) return;
    const mark = root.current?.querySelector("[data-focused]");
    if (!mark || typeof mark.scrollIntoView !== "function") return;
    mark.scrollIntoView({ block: "center", behavior: prefersReducedMotion() ? "auto" : "smooth" });
  }, [root, turn, placed]);
}
