"use client";

import { useEffect, useEffectEvent, type RefObject } from "react";
import type { Zoom } from "./useZoom";
import { clampPercent } from "./zoom";

export type TouchZoom = Pick<Zoom, "percent" | "fitted" | "zoomTo" | "fitWidth">;

interface Point {
  x: number;
  y: number;
}

interface Pinch extends Point {
  distance: number;
  ratio: number;
}

const DOUBLE_TAP_MS = 300;
const DOUBLE_TAP_REACH = 24;
const CLOSE_READING = 200;

function pointIn(node: HTMLElement, touch: Touch): Point {
  const box = node.getBoundingClientRect();
  return { x: touch.clientX - box.left, y: touch.clientY - box.top };
}

function pinchIn(node: HTMLElement, touches: TouchList): Pinch | null {
  const [first, second] = [touches[0], touches[1]];
  if (touches.length !== 2 || !first || !second) return null;
  const [a, b] = [pointIn(node, first), pointIn(node, second)];
  return { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, distance: Math.hypot(a.x - b.x, a.y - b.y), ratio: 1 };
}

function preview(node: HTMLElement, pinch: Pinch | null): void {
  const content = node.firstElementChild;
  if (!(content instanceof HTMLElement)) return;
  content.style.transformOrigin = pinch ? `${node.scrollLeft + pinch.x}px ${node.scrollTop + pinch.y}px` : "";
  content.style.transform = pinch ? `scale(${pinch.ratio})` : "";
}

function keepPoint(node: HTMLElement, point: Point, ratio: number): void {
  const left = (node.scrollLeft + point.x) * ratio - point.x;
  const top = (node.scrollTop + point.y) * ratio - point.y;
  requestAnimationFrame(() => {
    node.scrollLeft = left;
    node.scrollTop = top;
  });
}

function near(a: Point, b: Point): boolean {
  return Math.hypot(a.x - b.x, a.y - b.y) <= DOUBLE_TAP_REACH;
}

export function usePinchZoom(scroller: RefObject<HTMLElement | null>, zoom: TouchZoom): void {
  const settle = useEffectEvent((node: HTMLElement, point: Point, ratio: number) => {
    const percent = clampPercent(zoom.percent * ratio);
    keepPoint(node, point, percent / zoom.percent);
    zoom.zoomTo(percent);
  });
  const doubleTap = useEffectEvent((node: HTMLElement, point: Point) => {
    if (zoom.fitted) settle(node, point, CLOSE_READING / zoom.percent);
    else zoom.fitWidth();
  });

  useEffect(() => {
    const node = scroller.current;
    if (!node) return;
    let pinch: Pinch | null = null;
    let tap: (Point & { at: number }) | null = null;
    const start = (event: TouchEvent) => {
      pinch = pinchIn(node, event.touches);
      if (pinch) tap = null;
    };
    const move = (event: TouchEvent) => {
      const now = pinch && pinchIn(node, event.touches);
      if (!pinch || !now) return;
      event.preventDefault();
      pinch.ratio = now.distance / Math.max(pinch.distance, 1);
      preview(node, pinch);
    };
    const end = (event: TouchEvent) => {
      const touch = event.changedTouches[0];
      if (pinch) {
        preview(node, null);
        settle(node, pinch, pinch.ratio);
        pinch = null;
        return;
      }
      if (!touch || event.touches.length > 0) return;
      const point = pointIn(node, touch);
      const again = tap !== null && event.timeStamp - tap.at < DOUBLE_TAP_MS && near(tap, point);
      tap = again ? null : { ...point, at: event.timeStamp };
      if (again) doubleTap(node, point);
    };
    const cancel = () => {
      preview(node, null);
      pinch = null;
    };
    node.addEventListener("touchstart", start, { passive: true });
    node.addEventListener("touchmove", move, { passive: false });
    node.addEventListener("touchend", end);
    node.addEventListener("touchcancel", cancel);
    return () => {
      node.removeEventListener("touchstart", start);
      node.removeEventListener("touchmove", move);
      node.removeEventListener("touchend", end);
      node.removeEventListener("touchcancel", cancel);
    };
  }, [scroller]);
}
