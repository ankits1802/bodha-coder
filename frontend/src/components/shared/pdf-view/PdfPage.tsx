"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { MarkHandler } from "../highlightMarks";
import type { PdfPageSource } from "./pdfFile";
import type { MarkBox } from "./pdfMarks";
import { PdfMarkLayer } from "./PdfMarkLayer";
import { PDF_VIEW_TEXT } from "./strings";
import type { LoadedPage } from "./usePdfDocument";
import { outputScale, pageSize } from "./zoom";

interface PdfPageProps {
  page: LoadedPage;
  number: number;
  count: number;
  scale: number;
  near: boolean;
  boxes: readonly MarkBox[];
  onMark?: MarkHandler;
}

interface CanvasProps {
  source: PdfPageSource;
  scale: number;
  near: boolean;
  label: string;
  onDrawn: (drawn: boolean) => void;
}

function PageCanvas({ source, scale, near, label, onDrawn }: CanvasProps) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const holding = useRef(false);
  const { width, height } = pageSize(source.frame, scale);

  useEffect(() => {
    const element = canvas.current;
    if (!element) return;
    if (!near) {
      element.width = 0;
      element.height = 0;
      if (holding.current) source.release();
      holding.current = false;
      return;
    }
    const ratio = outputScale(width, height, window.devicePixelRatio || 1);
    element.width = Math.floor(width * ratio);
    element.height = Math.floor(height * ratio);
    holding.current = true;
    const render = source.render(element, scale * ratio);
    render.done.then(
      () => onDrawn(true),
      () => onDrawn(false),
    );
    return () => render.cancel();
  }, [source, scale, near, width, height, onDrawn]);

  return <canvas ref={canvas} role="img" aria-label={label} className="absolute inset-0 size-full" />;
}

export function PdfPage({ page, number, count, scale, near, boxes, onMark }: PdfPageProps) {
  const [failed, setFailed] = useState(false);
  const drawn = useCallback((done: boolean) => setFailed(!done), []);
  const label = PDF_VIEW_TEXT.page(number, count);
  return (
    <div data-page={number} className="relative flex-none bg-paper shadow-panel" style={pageSize(page.frame, scale)}>
      {page.source ? <PageCanvas source={page.source} scale={scale} near={near} label={label} onDrawn={drawn} /> : null}
      {failed || !page.source ? (
        <p className="absolute inset-x-0 top-6 m-0 text-center text-subhead text-ink-soft">{PDF_VIEW_TEXT.pageFailed}</p>
      ) : null}
      <PdfMarkLayer boxes={boxes} onMark={onMark} />
    </div>
  );
}
