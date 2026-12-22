export const CSS_PIXELS_PER_POINT = 96 / 72;
export const ZOOM_STEPS: readonly number[] = [25, 50, 75, 100, 125, 150, 200, 300, 400];
export const MAX_CANVAS_PIXELS = 16_777_216;
const ACTUAL_SIZE = 100;
const STEP_TOLERANCE = 0.5;

export type ZoomChoice = { kind: "fit" } | { kind: "percent"; percent: number };

export function fitPercent(available: number, pageWidth: number): number {
  if (available <= 0 || pageWidth <= 0) return ACTUAL_SIZE;
  return (available / (pageWidth * CSS_PIXELS_PER_POINT)) * 100;
}

export function scaleAt(percent: number): number {
  return (percent / 100) * CSS_PIXELS_PER_POINT;
}

export function largerStep(percent: number): number | null {
  return ZOOM_STEPS.find((step) => step > percent + STEP_TOLERANCE) ?? null;
}

export function smallerStep(percent: number): number | null {
  return ZOOM_STEPS.findLast((step) => step < percent - STEP_TOLERANCE) ?? null;
}

export function clampPercent(percent: number): number {
  return Math.min(Math.max(percent, ZOOM_STEPS[0] ?? percent), ZOOM_STEPS.at(-1) ?? percent);
}

export function pageSize(frame: { width: number; height: number }, scale: number): { width: number; height: number } {
  return { width: Math.round(frame.width * scale), height: Math.round(frame.height * scale) };
}

export function outputScale(width: number, height: number, pixelRatio: number): number {
  const area = width * height;
  if (area <= 0) return pixelRatio;
  return Math.min(pixelRatio, Math.sqrt(MAX_CANVAS_PIXELS / area));
}

export function pageAtLine(tops: readonly number[], line: number): number {
  const index = tops.findLastIndex((top) => top <= line);
  return Math.max(index, 0) + 1;
}
