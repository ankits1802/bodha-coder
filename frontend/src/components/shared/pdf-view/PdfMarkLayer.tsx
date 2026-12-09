import type { CSSProperties, MouseEvent } from "react";
import type { HighlightTone } from "@/lib/highlight";
import { FOCUSED_ON_PAPER, HIGHLIGHT_TONES, OPENER_ON_PAPER, opensOnKey, type MarkHandler } from "../highlightMarks";
import type { MarkBox } from "./pdfMarks";
import { PDF_VIEW_TEXT } from "./strings";

export const PAGES_ATTRIBUTE = "data-pdf-pages";

const PART_EDGES: Record<HighlightTone, string> = {
  ok: "[border-top:1.5px_dashed_var(--color-ok)]",
  warn: "[border-top:1.5px_dashed_var(--color-warn)]",
  bad: "[border-top:1.5px_dashed_var(--color-bad)]",
};

interface PdfMarkLayerProps {
  boxes: readonly MarkBox[];
  onMark?: MarkHandler;
}

function percent(value: number): string {
  return `${value * 100}%`;
}

function placement(box: MarkBox): CSSProperties {
  return { left: percent(box.left), top: percent(box.top), width: percent(box.width), height: percent(box.height) };
}

function startOf(element: HTMLElement, highlight: number): HTMLElement {
  const start = element.closest(`[${PAGES_ATTRIBUTE}]`)?.querySelector(`[data-highlight-start="${highlight}"]`);
  return start instanceof HTMLElement ? start : element;
}

function MarkRect({ box, onMark }: { box: MarkBox; onMark?: MarkHandler }) {
  const tone = `absolute ${HIGHLIGHT_TONES[box.tone]} ${box.part ? PART_EDGES[box.tone] : ""} ${box.focused ? FOCUSED_ON_PAPER : ""}`;
  const shared = { style: placement(box), "data-focused": box.focused ? "" : undefined };
  if (!onMark || box.keys.length === 0) return <span aria-hidden="true" className={tone} {...shared} />;
  const open = (element: HTMLElement) => onMark(box.keys, element);
  if (!box.first) {
    const openHere = (event: MouseEvent<HTMLSpanElement>) => onMark(box.keys, event.currentTarget, startOf(event.currentTarget, box.highlight));
    return <span aria-hidden="true" className={`${tone} cursor-pointer`} onClick={openHere} {...shared} />;
  }
  return (
    <span
      role="button"
      tabIndex={0}
      aria-haspopup="dialog"
      aria-label={box.part ? PDF_VIEW_TEXT.partOfQuote(box.text) : box.text}
      data-highlight-start={box.highlight}
      className={`${tone} ${OPENER_ON_PAPER}`}
      onClick={(event) => open(event.currentTarget)}
      onKeyDown={opensOnKey(open)}
      {...shared}
    />
  );
}

export function PdfMarkLayer({ boxes, onMark }: PdfMarkLayerProps) {
  if (boxes.length === 0) return null;
  return (
    <div className="absolute inset-0">
      {boxes.map((box) => (
        <MarkRect key={box.key} box={box} onMark={onMark} />
      ))}
    </div>
  );
}
