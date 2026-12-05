import type { MeasureText } from "./pdfMarks";

const MEASURE_PIXELS = 100;
const FALLBACK_FONT = "sans-serif";

export function canvasTextMeasure(): MeasureText | undefined {
  if (typeof OffscreenCanvas === "undefined") return undefined;
  const context = new OffscreenCanvas(1, 1).getContext("2d");
  if (!context) return undefined;
  let current = "";
  return (text, font) => {
    const wanted = `${MEASURE_PIXELS}px ${font || FALLBACK_FONT}`;
    if (wanted !== current) {
      context.font = wanted;
      current = wanted;
    }
    return context.measureText(text).width;
  };
}
