import { vi } from "vitest";
import { fakePdf, page, run, type FakePdf } from "@/components/shared/pdf-view/__tests__/fakePdf";
import type { PageText } from "@/components/shared/pdf-view/pdfFile";
import { openPdf } from "@/components/shared/pdf-view/pdfjs";
import { getNoteDocumentFile } from "@/lib/api/notes";
import type { NoteText } from "@/lib/api/types";
import { NotePanel } from "../components/NotePanel";
import { QuoteFocusContext, useFocusedQuote } from "../quoteFocus";
import type { ShownEntry } from "../reviewList";
import { finding } from "./fixtures";

export const TEXT = {
  revision: 1,
  source: "document",
  text: "Hypertension, blood pressure 150/90 today. Knee pain on both sides.",
  created_at: "2026-11-25T09:00:00Z",
} as NoteText;

export const ADDENDUM = { revision: 2, source: "addendum", text: "Stage 3 confirmed.", created_at: "2026-11-27T09:00:00Z" } as NoteText;

const PDF_PAGE = page(run("Hypertension, blood pressure 150/90 today.", 50, 700));
const PRESSURE = finding({ key: "dx:I10", action: "keep", title: "Hypertension", reasoning: "Monitored with vitals", evidence: ["blood pressure 150/90"] });
const KNEE = finding({ key: "cdiq-1", kind: "cdi_query", action: "ask", title: "Which knee", evidence: ["Knee pain on both sides"] });
const SHOWN = new Map<string, ShownEntry>([
  ["dx:I10", { row: "dx:I10", supported: true }],
  ["cdiq-1", { row: "cdiq-1", supported: false }],
]);

export const FOCUS_PRESSURE = "Focus the pressure quote";

export function withPdf(pages: PageText[] = [PDF_PAGE]): FakePdf {
  const pdf = fakePdf(pages);
  vi.mocked(openPdf).mockImplementation(pdf.open);
  vi.mocked(getNoteDocumentFile).mockResolvedValue(new ArrayBuffer(8));
  return pdf;
}

export function Review({ texts = [TEXT], onShow = vi.fn() }: { texts?: NoteText[]; onShow?: (entry: ShownEntry) => void }) {
  const quotes = useFocusedQuote();
  return (
    <QuoteFocusContext value={quotes.api}>
      <button type="button" onClick={() => quotes.api.focus("blood pressure 150/90")}>
        {FOCUS_PRESSURE}
      </button>
      <NotePanel
        texts={texts}
        findings={[PRESSURE, KNEE]}
        pdf={{ noteId: "note-1", openPending: false, onOpen: vi.fn() }}
        focused={quotes.focused}
        shown={SHOWN}
        onShow={onShow}
      />
    </QuoteFocusContext>
  );
}
