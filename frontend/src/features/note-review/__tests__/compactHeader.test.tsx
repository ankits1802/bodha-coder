import { fireEvent, render, screen } from "@testing-library/react";
import { useRef } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { NoteHeader } from "@/lib/api/types";
import { CompactReviewHeader } from "../components/CompactReviewHeader";
import { COMPACT_AFTER, compactAfterScroll, PANE, useCompactHeader } from "../useCompactHeader";
import { noteDetail } from "./fixtures";

const LONG = { scrollHeight: 1000, clientHeight: 400 };
const SCROLLED = { atTop: false, room: 172 };
const NAME = "Synthetic Patient 47";

function Harness() {
  const top = useRef<HTMLDivElement>(null);
  const panes = useRef<HTMLDivElement>(null);
  const header = useCompactHeader(panes, top);
  return (
    <>
      <div ref={top}>
        {header.compact ? (
          <button type="button" onClick={header.expand}>
            Show note details
          </button>
        ) : (
          <div>
            <h1 tabIndex={-1}>{NAME}</h1>
            <button type="button">Void note</button>
          </div>
        )}
      </div>
      <div ref={panes}>
        <div data-testid="note" {...PANE}>
          <div data-testid="pdf" data-pdf-pages="" />
        </div>
        <div data-testid="findings" {...PANE}>
          <div data-testid="comment" />
        </div>
      </div>
    </>
  );
}

function scroll(testId: string, scrollTop: number, sizes: { scrollHeight: number; clientHeight: number } = LONG): void {
  const element = screen.getByTestId(testId);
  for (const [name, value] of Object.entries({ ...sizes, scrollTop })) Object.defineProperty(element, name, { configurable: true, value });
  fireEvent.scroll(element);
}

function folded(): boolean {
  return screen.queryByRole("button", { name: "Show note details" }) !== null;
}

function screenWide(wide: boolean): void {
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: wide && query === "(min-width: 64rem)", media: query }));
}

describe("when the note header folds", () => {
  it("folds past the first lines when the pane keeps more room to scroll than the whole header takes", () => {
    expect(compactAfterScroll({ scrollTop: COMPACT_AFTER + 1, ...LONG }, false, SCROLLED)).toBe(true);
    expect(compactAfterScroll({ scrollTop: COMPACT_AFTER, ...LONG }, false, SCROLLED)).toBe(false);
    expect(compactAfterScroll({ scrollTop: 100, scrollHeight: 572, clientHeight: 400 }, false, SCROLLED)).toBe(false);
    expect(compactAfterScroll({ scrollTop: 100, scrollHeight: 573, clientHeight: 400 }, false, SCROLLED)).toBe(true);
  });

  it("stays folded until every pane is back at the top", () => {
    expect(compactAfterScroll({ scrollTop: 10, ...LONG }, true, SCROLLED)).toBe(true);
    expect(compactAfterScroll({ scrollTop: 0, ...LONG }, true, SCROLLED)).toBe(true);
    expect(compactAfterScroll({ scrollTop: 0, scrollHeight: 400, clientHeight: 400 }, true, SCROLLED)).toBe(true);
    expect(compactAfterScroll({ scrollTop: 0, scrollHeight: 400, clientHeight: 400 }, true, { atTop: true, room: 172 })).toBe(false);
  });
});

describe("the note header folds while a pane scrolls", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    screenWide(true);
  });

  it("folds when either pane or the PDF pages scroll down and unfolds once both panes are at the top", () => {
    render(<Harness />);
    scroll("note", 300);
    expect(folded()).toBe(true);
    scroll("findings", 10);
    scroll("findings", 0);
    expect(folded()).toBe(true);
    scroll("note", 0);
    expect(folded()).toBe(false);
    scroll("pdf", 120);
    expect(folded()).toBe(true);
    scroll("pdf", 0);
    expect(folded()).toBe(false);
  });

  it("ignores a scroller inside a pane, such as a comment box reaching its top", () => {
    render(<Harness />);
    scroll("comment", 300);
    expect(folded()).toBe(false);
    scroll("findings", 200);
    scroll("comment", 0);
    expect(folded()).toBe(true);
  });

  it("stays whole on a narrow screen, where the page scrolls as one, and while a header control has the focus", () => {
    screenWide(false);
    render(<Harness />);
    scroll("note", 120);
    expect(folded()).toBe(false);
    screenWide(true);
    screen.getByRole("button", { name: "Void note" }).focus();
    scroll("note", 140);
    expect(folded()).toBe(false);
  });

  it("unfolds on Show note details, takes the focus to the patient's name and folds again on the next scroll", () => {
    render(<Harness />);
    scroll("findings", 120);
    fireEvent.click(screen.getByRole("button", { name: "Show note details" }));
    expect(screen.getByRole("heading", { name: NAME })).toHaveFocus();
    scroll("findings", 160);
    expect(folded()).toBe(true);
  });
});

describe("the folded note header", () => {
  const note = {
    ...noteDetail([]).note,
    status: "approved",
    patient_name: NAME,
    patient_age: 76,
    patient_sex: "Male",
    visit_type: "Established patient",
  } as NoteHeader;

  it("keeps the patient's name as the heading on one line with age, sex and visit type, and the status banner under it", () => {
    const onExpand = vi.fn();
    render(<CompactReviewHeader note={note} emAction={null} banner={<p>Voided</p>} onExpand={onExpand} />);
    expect(screen.getByRole("heading", { level: 1, name: NAME })).toBeInTheDocument();
    expect(screen.getByText("76, Male · Established patient")).toBeInTheDocument();
    expect(screen.getByText("Voided")).toBeInTheDocument();
    const show = screen.getByRole("button", { name: "Show note details" });
    expect(show).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(show);
    expect(onExpand).toHaveBeenCalledTimes(1);
  });
});
