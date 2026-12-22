import { isTouchScreen } from "@/lib/media";

export const FLOAT_GAP = 4;
export const FLOAT_EDGE = 8;

export interface Anchor {
  top: number;
  bottom: number;
  left: number;
  right: number;
}

export interface Viewport {
  width: number;
  height: number;
}

export type FloatAlign = "auto" | "end";

export interface FloatingStyle {
  top?: number;
  bottom?: number;
  left?: number;
  right?: number;
  maxHeight: number;
  maxWidth: number;
}

const ROW_HEIGHT = 36;
const TOUCH_ROW_HEIGHT = 44;

export function rowHeight(): number {
  return isTouchScreen() ? TOUCH_ROW_HEIGHT : ROW_HEIGHT;
}

function verticalStyle(anchor: Anchor, viewport: Viewport, height: number): Pick<FloatingStyle, "top" | "bottom" | "maxHeight"> {
  const below = viewport.height - anchor.bottom - FLOAT_GAP - FLOAT_EDGE;
  const above = anchor.top - FLOAT_GAP - FLOAT_EDGE;
  if (below >= height || below >= above) {
    const top = Math.max(anchor.bottom + FLOAT_GAP, FLOAT_EDGE);
    return { top, maxHeight: Math.max(viewport.height - top - FLOAT_EDGE, 0) };
  }
  const bottom = Math.max(viewport.height - anchor.top + FLOAT_GAP, FLOAT_EDGE);
  return { bottom, maxHeight: Math.max(viewport.height - bottom - FLOAT_EDGE, 0) };
}

function shiftedStyle(anchor: Anchor, viewport: Viewport, width: number): Pick<FloatingStyle, "left" | "maxWidth"> {
  const furthest = Math.max(viewport.width - FLOAT_EDGE - width, FLOAT_EDGE);
  return { left: Math.min(Math.max(anchor.left, FLOAT_EDGE), furthest), maxWidth: viewport.width - 2 * FLOAT_EDGE };
}

export function floatingStyle(anchor: Anchor, viewport: Viewport, height: number, align: FloatAlign = "auto", width?: number): FloatingStyle {
  const vertical = verticalStyle(anchor, viewport, height);
  if (width !== undefined) return { ...vertical, ...shiftedStyle(anchor, viewport, width) };
  const startRoom = viewport.width - anchor.left - FLOAT_EDGE;
  const endRoom = anchor.right - FLOAT_EDGE;
  const horizontal =
    align === "auto" && startRoom >= endRoom
      ? { left: Math.max(anchor.left, FLOAT_EDGE), maxWidth: startRoom }
      : { right: Math.max(viewport.width - anchor.right, FLOAT_EDGE), maxWidth: endRoom };
  return { ...vertical, ...horizontal };
}
