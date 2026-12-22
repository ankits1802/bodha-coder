"use client";

import { useCallback, useState } from "react";
import { clampPercent, fitPercent, largerStep, scaleAt, smallerStep, type ZoomChoice } from "./zoom";

export interface Zoom {
  percent: number;
  scale: number;
  fitted: boolean;
  zoomIn: (() => void) | null;
  zoomOut: (() => void) | null;
  fitWidth: () => void;
  zoomTo: (percent: number) => void;
  measure: (node: HTMLElement) => (() => void) | undefined;
}

export function useZoom(pageWidth: number, gutter: number): Zoom {
  const [choice, setChoice] = useState<ZoomChoice>({ kind: "fit" });
  const [available, setAvailable] = useState(0);
  const measure = useCallback(
    (node: HTMLElement) => {
      const update = () => {
        if (node.clientWidth > 0) setAvailable(node.clientWidth - gutter);
      };
      update();
      if (typeof ResizeObserver === "undefined") return undefined;
      const observer = new ResizeObserver(update);
      observer.observe(node);
      return () => observer.disconnect();
    },
    [gutter],
  );
  const percent = choice.kind === "fit" ? fitPercent(available, pageWidth) : choice.percent;
  const larger = largerStep(percent);
  const smaller = smallerStep(percent);
  return {
    percent,
    scale: scaleAt(percent),
    fitted: choice.kind === "fit",
    zoomIn: larger === null ? null : () => setChoice({ kind: "percent", percent: larger }),
    zoomOut: smaller === null ? null : () => setChoice({ kind: "percent", percent: smaller }),
    fitWidth: () => setChoice({ kind: "fit" }),
    zoomTo: (next) => setChoice({ kind: "percent", percent: clampPercent(next) }),
    measure,
  };
}
