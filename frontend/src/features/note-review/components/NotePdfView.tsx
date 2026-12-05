"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import type { MarkHandler } from "@/components/shared/highlightMarks";
import { PAGE_GUTTER, PdfDocument } from "@/components/shared/pdf-view/PdfDocument";
import { hasTextLayer, placeMarks, unplacedQuotes } from "@/components/shared/pdf-view/pdfMarks";
import { PdfToolbar } from "@/components/shared/pdf-view/PdfToolbar";
import { usePdfDocument, type LoadedPage } from "@/components/shared/pdf-view/usePdfDocument";
import { useZoom } from "@/components/shared/pdf-view/useZoom";
import { Button } from "@/components/ui/Button";
import { LoadingState } from "@/components/ui/LoadingState";
import { getNoteDocumentFile } from "@/lib/api/notes";
import type { Mark } from "@/lib/highlight";
import { REVIEW_TEXT } from "../strings";
import { UnplacedQuotes } from "./UnplacedQuotes";

interface PdfMarkingProps {
  marks: Mark[];
  sources: readonly string[];
  focusTurn: number;
  openPending: boolean;
  onMark?: MarkHandler;
  onQuote: (quote: string) => void;
  onOpenPdf: () => void;
}

interface NotePdfViewProps extends PdfMarkingProps {
  noteId: string;
  onFailed: () => void;
}

function widestPage(pages: readonly LoadedPage[]): number {
  return Math.max(0, ...pages.map((page) => page.text.frame.width));
}

function NotePdfPages({ pages, ...props }: PdfMarkingProps & { pages: readonly LoadedPage[] }) {
  const { marks, sources, focusTurn, openPending, onMark, onQuote, onOpenPdf } = props;
  const zoom = useZoom(widestPage(pages), PAGE_GUTTER);
  const [page, setPage] = useState(1);
  const texts = useMemo(() => pages.map((loaded) => loaded.text), [pages]);
  const scan = useMemo(() => !hasTextLayer(texts), [texts]);
  const boxes = useMemo(() => placeMarks(texts, marks), [texts, marks]);
  const unplaced = useMemo(() => (scan ? [] : unplacedQuotes(texts, marks, sources)), [scan, texts, marks, sources]);
  return (
    <>
      <PdfToolbar zoom={zoom} page={page} pageCount={pages.length}>
        <Button size="sm" pending={openPending} onClick={onOpenPdf}>
          {REVIEW_TEXT.pdf.openInNewTab}
        </Button>
      </PdfToolbar>
      {scan ? (
        <p role="status" className="m-0 border-b border-hairline px-5 py-2.5 text-subhead text-secondary">
          {REVIEW_TEXT.pdf.scan}
        </p>
      ) : (
        <UnplacedQuotes quotes={unplaced} onQuote={onQuote} />
      )}
      <PdfDocument pages={pages} boxes={boxes} zoom={zoom} label={REVIEW_TEXT.pdf.pages} focusTurn={focusTurn} onPage={setPage} onMark={onMark} />
    </>
  );
}

export function NotePdfView({ noteId, onFailed, ...props }: NotePdfViewProps) {
  const load = useCallback(() => getNoteDocumentFile(noteId), [noteId]);
  const pdf = usePdfDocument(load);
  const failed = pdf.status === "failed";

  useEffect(() => {
    if (failed) onFailed();
  }, [failed, onFailed]);

  if (pdf.status === "loading") return <LoadingState label={REVIEW_TEXT.pdf.loading} />;
  if (pdf.status === "failed") return null;
  return <NotePdfPages pages={pdf.pages} {...props} />;
}
