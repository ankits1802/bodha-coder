import type { UnreadScan } from "@/components/shared/pdf-view/usePdfDocument";
import { formatCount } from "@/lib/format";
import { pageRanges } from "./pageRanges";

function unreadLine({ count, pages }: UnreadScan): string {
  if (pages.length === 1) return `Scanned page ${pages[0]} not read for highlights`;
  if (pages.length > 1) return `Scanned pages ${pageRanges(pages)} not read for highlights`;
  return count === 1 ? "1 scanned page not read for highlights" : `${formatCount(count)} scanned pages not read for highlights`;
}

function unplacedHeading(count: number, partial: number): string {
  const one = count === 1;
  if (partial === 0) return one ? "1 quote could not be placed on the PDF" : `${count} quotes could not be placed on the PDF`;
  if (partial === 1) return one ? "1 quote could not be placed on the PDF and 1 was placed in part" : `${count} quotes could not be placed on the PDF and 1 was placed in part`;
  return one ? `1 quote could not be placed on the PDF and ${partial} were placed in part` : `${count} quotes could not be placed on the PDF and ${partial} were placed in part`;
}

export const NOTE_PDF_TEXT = {
  noteView: { label: "Note view", text: "Text", pdf: "PDF" },
  pdf: {
    pages: "PDF pages",
    loading: "Loading the PDF",
    openInNewTab: "Open in new tab",
    failed: "The PDF could not be shown.",
    scan: "This PDF is a scan, so highlights show in Text view",
    unread: unreadLine,
    unplaced: unplacedHeading,
    showAll: (count: number) => `Show all ${count}`,
    showFewer: "Show fewer",
  },
} as const;
