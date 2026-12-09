import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { fakePdf, SPLIT_NOTE, SPLIT_QUOTE, TWO_COLUMNS } from "@/components/shared/pdf-view/__tests__/fakePdf";
import { openPdf } from "@/components/shared/pdf-view/pdfjs";
import type { Mark } from "@/lib/highlight";
import { NotePdfView } from "../NotePdfView";

vi.mock("@/components/shared/pdf-view/pdfjs", () => ({ openPdf: vi.fn() }));

const KNEE = "Knee pain on both sides";
const NOTE = [`${SPLIT_NOTE} ${KNEE}.`];
const MARKS: Mark[] = [
  { quote: SPLIT_QUOTE, tone: "ok", keys: ["dx:I10"] },
  { quote: KNEE, tone: "warn", keys: ["cdiq-1"] },
];

function renderView() {
  vi.mocked(openPdf).mockImplementation(fakePdf([TWO_COLUMNS]).open);
  const onMark = vi.fn();
  const load = async () => new ArrayBuffer(8);
  render(
    <NotePdfView
      load={load}
      marks={MARKS}
      sources={NOTE}
      focusTurn={0}
      openPending={false}
      onMark={onMark}
      onQuote={vi.fn()}
      onFocusMissed={vi.fn()}
      onOpenPdf={vi.fn()}
      onFailed={vi.fn()}
    />,
  );
  return { onMark, user: userEvent.setup() };
}

describe("a quote the PDF holds only in parts", () => {
  it("draws each part as a button named as part of the quote that opens the quote's findings", async () => {
    const { onMark, user } = renderView();

    const first = await screen.findByRole("button", { name: "continue lisinopril 20 mg daily, part of the quote" });
    expect(screen.getByRole("button", { name: "and recheck blood pressure in two weeks, part of the quote" })).toBeInTheDocument();

    await user.click(first);

    expect(onMark).toHaveBeenLastCalledWith(["dx:I10"], first);
  });

  it("lists only the quote with no part on the page, and counts the one placed in part", async () => {
    renderView();

    const missing = await screen.findByRole("region", { name: "1 quote could not be placed on the PDF and 1 was placed in part" });

    expect(missing).toHaveTextContent(KNEE);
    expect(missing).not.toHaveTextContent(SPLIT_QUOTE);
  });
});
