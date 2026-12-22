"use client";

import { useCallback, useRef } from "react";
import type { MarkHandler } from "../highlightMarks";
import type { MarkBox } from "./pdfMarks";
import { PAGES_ATTRIBUTE } from "./PdfMarkLayer";
import { PdfPage } from "./PdfPage";
import type { LoadedPage } from "./usePdfDocument";
import { useCurrentPage, useFocusedMark, useNearPages } from "./usePageTracking";
import { usePinchZoom, type TouchZoom } from "./usePinchZoom";
import type { Zoom } from "./useZoom";

export const PAGE_GUTTER = 32;

interface PdfDocumentProps {
  pages: readonly LoadedPage[];
  boxes: readonly (readonly MarkBox[])[];
  zoom: Pick<Zoom, "scale" | "measure"> & TouchZoom;
  label: string;
  focusTurn: number;
  onPage: (page: number) => void;
  onMark?: MarkHandler;
}

export function PdfDocument({ pages, boxes, zoom, label, focusTurn, onPage, onMark }: PdfDocumentProps) {
  const scroller = useRef<HTMLDivElement | null>(null);
  const near = useNearPages(scroller, pages.length);
  const { measure } = zoom;
  const attach = useCallback(
    (node: HTMLDivElement) => {
      scroller.current = node;
      const release = measure(node);
      return () => {
        scroller.current = null;
        release?.();
      };
    },
    [measure],
  );
  useCurrentPage(scroller, onPage);
  usePinchZoom(scroller, zoom);
  useFocusedMark(scroller, focusTurn, boxes.some((page) => page.some((box) => box.focused)));

  return (
    <div
      ref={attach}
      role="region"
      aria-label={label}
      tabIndex={0}
      {...{ [PAGES_ATTRIBUTE]: "" }}
      className="max-h-[calc(100dvh-13rem)] min-h-80 touch-pan-x touch-pan-y overflow-auto max-lg:max-h-[calc(100dvh-19rem)] short:max-h-[calc(100dvh-6.5rem)] short:min-h-0 bg-page px-4 py-4 [scrollbar-gutter:stable] focus-visible:outline-offset-[-2px]"
    >
      <div className="flex w-max min-w-full flex-col items-center gap-4">
        {pages.map((page, index) => (
          <PdfPage
            key={index}
            page={page}
            number={index + 1}
            count={pages.length}
            scale={zoom.scale}
            near={near.has(index + 1)}
            boxes={boxes[index] ?? []}
            onMark={onMark}
          />
        ))}
      </div>
    </div>
  );
}
