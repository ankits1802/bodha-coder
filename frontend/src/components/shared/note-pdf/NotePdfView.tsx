"use client";

import { useEffect, useMemo, useState } from "react";
import type { MarkHandler } from "@/components/shared/highlightMarks";
import type { LoadScanWords, PageText } from "@/components/shared/pdf-view/pdfFile";
import { PAGE_GUTTER, PdfDocument } from "@/components/shared/pdf-view/PdfDocument";
import { hasTextLayer, placeMarks, quotePlacement, type MarkBox } from "@/components/shared/pdf-view/pdfMarks";
import { PdfToolbar } from "@/components/shared/pdf-view/PdfToolbar";
import { canvasTextMeasure } from "@/components/shared/pdf-view/textMeasure";
import { usePdfDocument, type LoadPdf, type LoadedPage, type UnreadScan } from "@/components/shared/pdf-view/usePdfDocument";
import { useZoom } from "@/components/shared/pdf-view/useZoom";
import { Button } from "@/components/ui/Button";
import { LoadingState } from "@/components/ui/LoadingState";
import type { Mark } from "@/lib/highlight";
import { NOTE_PDF_TEXT } from "./strings";
import { UnplacedQuotes } from "./UnplacedQuotes";

interface PdfMarkingProps {
  marks: Mark[];
  sources: readonly string[];
  focusTurn: number;
  openPending: boolean;
  onMark?: MarkHandler;
  onQuote: (quote: string) => void;
  onFocusMissed: () => void;
  onOpenPdf: () => void;
}

interface NotePdfViewProps extends PdfMarkingProps {
  load: LoadPdf;
  loadWords?: LoadScanWords;
  onFailed: () => void;
}

interface NotePdfPagesProps extends PdfMarkingProps {
  pages: readonly LoadedPage[];
  texts: readonly PageText[] | null;
  unread: UnreadScan | null;
  openedAt: number;
}

const STATUS_LINE = "m-0 border-b border-hairline px-5 py-2.5 text-subhead text-secondary";

interface Marking {
  scan: boolean;
  boxes: MarkBox[][];
  unplaced: string[];
  partial: number;
}

const NO_BOXES: MarkBox[][] = [];

function widestPage(pages: readonly LoadedPage[]): number {
  return Math.max(0, ...pages.map((page) => page.frame.width));
}

function useMarking(texts: readonly PageText[] | null, marks: Mark[], sources: readonly string[]): Marking | null {
  const measure = useMemo(() => canvasTextMeasure(), []);
  return useMemo(() => {
    if (!texts) return null;
    if (!hasTextLayer(texts)) return { scan: true, boxes: texts.map(() => []), unplaced: [], partial: 0 };
    const { unplaced, partial } = quotePlacement(texts, marks, sources);
    return { scan: false, boxes: placeMarks(texts, marks, sources, measure), unplaced, partial: partial.length };
  }, [texts, marks, sources, measure]);
}

function useMissedFocus(marking: Marking | null, turn: number, openedAt: number, onMissed: () => void): void {
  useEffect(() => {
    if (!marking || turn <= openedAt) return;
    if (!marking.boxes.some((page) => page.some((box) => box.focused))) onMissed();
  }, [marking, turn, openedAt, onMissed]);
}

function NotePdfPages({ pages, texts, unread, openedAt, ...props }: NotePdfPagesProps) {
  const { marks, sources, focusTurn, openPending, onMark, onQuote, onFocusMissed, onOpenPdf } = props;
  const zoom = useZoom(widestPage(pages), PAGE_GUTTER);
  const [page, setPage] = useState(1);
  const marking = useMarking(texts, marks, sources);
  useMissedFocus(marking, focusTurn, openedAt, onFocusMissed);
  return (
    <>
      <PdfToolbar zoom={zoom} page={page} pageCount={pages.length}>
        <Button size="sm" pending={openPending} onClick={onOpenPdf}>
          {NOTE_PDF_TEXT.pdf.openInNewTab}
        </Button>
      </PdfToolbar>
      {unread ? (
        <p role="status" className={STATUS_LINE}>
          {NOTE_PDF_TEXT.pdf.unread(unread)}
        </p>
      ) : null}
      {marking?.scan ? (
        <p role="status" className={STATUS_LINE}>
          {NOTE_PDF_TEXT.pdf.scan}
        </p>
      ) : (
        <UnplacedQuotes quotes={marking?.unplaced ?? []} partial={marking?.partial ?? 0} onQuote={onQuote} />
      )}
      <PdfDocument
        pages={pages}
        boxes={marking?.boxes ?? NO_BOXES}
        zoom={zoom}
        label={NOTE_PDF_TEXT.pdf.pages}
        focusTurn={focusTurn}
        onPage={setPage}
        onMark={onMark}
      />
    </>
  );
}

export function NotePdfView({ load, loadWords, onFailed, ...props }: NotePdfViewProps) {
  const pdf = usePdfDocument(load, { words: loadWords });
  const [openedAt] = useState(props.focusTurn);
  const failed = pdf.status === "failed";

  useEffect(() => {
    if (failed) onFailed();
  }, [failed, onFailed]);

  if (pdf.status === "loading") return <LoadingState label={NOTE_PDF_TEXT.pdf.loading} />;
  if (pdf.status === "failed") return null;
  return <NotePdfPages pages={pdf.pages} texts={pdf.texts} unread={pdf.unread} openedAt={openedAt} {...props} />;
}
