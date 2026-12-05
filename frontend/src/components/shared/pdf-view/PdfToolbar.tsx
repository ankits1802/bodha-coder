import type { ReactNode } from "react";
import { Button } from "@/components/ui/Button";
import { PDF_VIEW_TEXT } from "./strings";
import type { Zoom } from "./useZoom";

interface PdfToolbarProps {
  zoom: Zoom;
  page: number;
  pageCount: number;
  children?: ReactNode;
}

export function PdfToolbar({ zoom, page, pageCount, children }: PdfToolbarProps) {
  return (
    <div role="group" aria-label={PDF_VIEW_TEXT.controls} className="flex flex-wrap items-center gap-1.5 border-b border-hairline px-5 py-2">
      <Button variant="plain" size="sm" aria-label={PDF_VIEW_TEXT.zoomOut} disabled={!zoom.zoomOut} onClick={zoom.zoomOut ?? undefined}>
        <span aria-hidden="true">−</span>
      </Button>
      <output className="min-w-12 text-center text-subhead tabular-nums">{PDF_VIEW_TEXT.percent(Math.round(zoom.percent))}</output>
      <Button variant="plain" size="sm" aria-label={PDF_VIEW_TEXT.zoomIn} disabled={!zoom.zoomIn} onClick={zoom.zoomIn ?? undefined}>
        <span aria-hidden="true">+</span>
      </Button>
      <Button variant={zoom.fitted ? "secondary" : "plain"} size="sm" aria-pressed={zoom.fitted} onClick={zoom.fitWidth}>
        {PDF_VIEW_TEXT.fitWidth}
      </Button>
      <span className="ml-2 text-subhead text-secondary tabular-nums">{PDF_VIEW_TEXT.page(page, pageCount)}</span>
      {children ? <div className="ml-auto flex flex-wrap items-center gap-2">{children}</div> : null}
    </div>
  );
}
