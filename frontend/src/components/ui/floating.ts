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

export function floatingStyle(anchor: Anchor, viewport: Viewport, height: number, align: FloatAlign = "auto"): FloatingStyle {
  const vertical = verticalStyle(anchor, viewport, height);
  const startRoom = viewport.width - anchor.left - FLOAT_EDGE;
  const endRoom = anchor.right - FLOAT_EDGE;
  const horizontal =
    align === "auto" && startRoom >= endRoom
      ? { left: Math.max(anchor.left, FLOAT_EDGE), maxWidth: startRoom }
      : { right: Math.max(viewport.width - anchor.right, FLOAT_EDGE), maxWidth: endRoom };
  return { ...vertical, ...horizontal };
}

const ROW_HEIGHT = 36;
const TOUCH_ROW_HEIGHT = 44;
const TOUCH = "(pointer: coarse)";

export function rowHeight(): number {
  return typeof window.matchMedia === "function" && window.matchMedia(TOUCH).matches ? TOUCH_ROW_HEIGHT : ROW_HEIGHT;
}
