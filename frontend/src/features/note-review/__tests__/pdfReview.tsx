import { vi } from "vitest";
import { fakePdf, page, run, type FakePdf, type FakePdfOptions } from "@/components/shared/pdf-view/__tests__/fakePdf";
import type { PageText } from "@/components/shared/pdf-view/pdfFile";
import { openPdf } from "@/components/shared/pdf-view/pdfjs";
import { getNoteDocumentFile, getNoteDocumentWords } from "@/lib/api/notes";
import type { DocumentWords, NoteText } from "@/lib/api/types";
import { NotePanel } from "../components/NotePanel";
import { QuoteFocusContext, useFocusedQuote } from "../quoteFocus";
import type { ShownEntry } from "../reviewTabs";
import { finding } from "./fixtures";

export const TEXT = {
  revision: 1,
  source: "document",
  text: "Hypertension, blood pressure 150/90 today. Knee pain on both sides.",
  created_at: "2026-11-25T09:00:00Z",
} as NoteText;

export const ADDENDUM = { revision: 2, source: "addendum", text: "Stage 3 confirmed.", created_at: "2026-11-27T09:00:00Z" } as NoteText;

const PLAN = "Plan: continue lisinopril 20 mg daily and recheck blood pressure in two weeks.";
export const PDF_PAGE = page(run("Hypertension, blood pressure 150/90 today.", 50, 700, { endsLine: true }), run(PLAN, 50, 686));
export const WRAPPED_PAGE = page(run("Hypertension, blood pressure", 50, 700, { endsLine: true }), run(`150/90 today. ${PLAN}`, 50, 686));
const CHARACTER_WIDTH = 0.008;
const WORD_SPACE = 0.01;

function scannedLine(sentence: string, line: number): DocumentWords["pages"][number]["lines"][number] {
  const words = sentence.split(" ");
  const lefts = words.map((_, index) => 0.08 + words.slice(0, index).reduce((sum, word) => sum + word.length * CHARACTER_WIDTH + WORD_SPACE, 0));
  return words.map((text, index) => ({ text, left: lefts[index] ?? 0, top: 0.1 + line * 0.03, width: text.length * CHARACTER_WIDTH, height: 0.02 }));
}

export const SCANNED_WORDS: DocumentWords = {
  state: "read",
  pages: [{ page: 1, lines: ["Hypertension, blood pressure 150/90 today.", PLAN].map(scannedLine) }],
  unread: 0,
  unread_pages: [],
};
const PRESSURE = finding({ key: "dx:I10", action: "keep", title: "Hypertension", reasoning: "Monitored with vitals", evidence: ["blood pressure 150/90"] });
const KNEE = finding({ key: "cdiq-1", kind: "cdi_query", action: "ask", title: "Which knee", evidence: ["Knee pain on both sides"] });
const SHOWN = new Map<string, ShownEntry>([
  ["dx:I10", { row: "dx:I10", section: "supported" }],
  ["cdiq-1", { row: "cdiq-1", section: null }],
]);

export const PRESSURE_QUOTE = "blood pressure 150/90";
export const KNEE_QUOTE = "Knee pain on both sides";
export const focusLabel = (quote: string): string => `Focus ${quote}`;
export const FOCUS_PRESSURE = focusLabel(PRESSURE_QUOTE);

export function withPdf(pages: PageText[] = [PDF_PAGE], options: FakePdfOptions = {}): FakePdf {
  const pdf = fakePdf(pages, options);
  vi.mocked(openPdf).mockImplementation(pdf.open);
  vi.mocked(getNoteDocumentFile).mockResolvedValue(new ArrayBuffer(8));
  vi.mocked(getNoteDocumentWords).mockResolvedValue({ state: "waiting", pages: [], unread: 0, unread_pages: [] });
  return pdf;
}

interface ReviewProps {
  texts?: NoteText[];
  focusable?: string[];
  onShow?: (entry: ShownEntry) => void;
}

export function Review({ texts = [TEXT], focusable = [PRESSURE_QUOTE], onShow = vi.fn() }: ReviewProps) {
  const quotes = useFocusedQuote();
  return (
    <QuoteFocusContext value={quotes.api}>
      {focusable.map((quote) => (
        <button key={quote} type="button" onClick={() => quotes.api.focus(quote)}>
          {focusLabel(quote)}
        </button>
      ))}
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
