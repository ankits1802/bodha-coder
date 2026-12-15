import { fireEvent, render, screen } from "@testing-library/react";
import { useRef } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { NoteHeader } from "@/lib/api/types";
import { CompactReviewHeader } from "../components/CompactReviewHeader";
import { COMPACT_AFTER, COMPACT_ROOM, compactAfterScroll, useCompactHeader } from "../useCompactHeader";
import { noteDetail } from "./fixtures";

const LONG = { scrollHeight: 1000, clientHeight: 400 };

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
          <h1 tabIndex={-1}>Synthetic Patient 47</h1>
        )}
      </div>
      <div ref={panes}>
        <div data-testid="pane" />
        <div data-testid="table" />
      </div>
    </>
  );
}

function scroll(element: HTMLElement, scrollTop: number, sizes: { scrollHeight: number; clientHeight: number } = LONG): void {
  for (const [name, value] of Object.entries({ ...sizes, scrollTop })) Object.defineProperty(element, name, { configurable: true, value });
  fireEvent.scroll(element);
}

function screenWide(wide: boolean): void {
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: wide && query === "(min-width: 64rem)", media: query }));
}

describe("the note header folds while a pane scrolls", () => {
  beforeEach(() => {
    vi.unstubAllGlobals();
    screenWide(true);
  });

  it("folds past the first lines of a long pane, stays folded on the way up and unfolds at the top", () => {
    expect(compactAfterScroll({ scrollTop: COMPACT_AFTER + 1, ...LONG }, false)).toBe(true);
    expect(compactAfterScroll({ scrollTop: COMPACT_AFTER, ...LONG }, false)).toBe(false);
    expect(compactAfterScroll({ scrollTop: 10, ...LONG }, true)).toBe(true);
    expect(compactAfterScroll({ scrollTop: 0, ...LONG }, true)).toBe(false);
  });

  it("never folds for a pane too short to keep scrolling once the header is folded, and ignores what does not scroll down", () => {
    expect(compactAfterScroll({ scrollTop: 100, scrollHeight: 400 + COMPACT_ROOM, clientHeight: 400 }, false)).toBe(false);
    expect(compactAfterScroll({ scrollTop: 0, scrollHeight: 400, clientHeight: 400 }, true)).toBe(true);
    expect(compactAfterScroll({ scrollTop: 0, scrollHeight: 400, clientHeight: 400 }, false)).toBe(false);
  });

  it("folds when either pane scrolls and a table scrolled sideways changes nothing", () => {
    render(<Harness />);
    scroll(screen.getByTestId("pane"), 120);
    expect(screen.getByRole("button", { name: "Show note details" })).toBeInTheDocument();
    scroll(screen.getByTestId("table"), 0, { scrollHeight: 300, clientHeight: 300 });
    expect(screen.getByRole("button", { name: "Show note details" })).toBeInTheDocument();
    scroll(screen.getByTestId("pane"), 0);
    expect(screen.getByRole("heading", { name: "Synthetic Patient 47" })).toBeInTheDocument();
  });

  it("stays whole on a narrow screen, where the page scrolls as one, and while the focus is in the header", () => {
    screenWide(false);
    render(<Harness />);
    scroll(screen.getByTestId("pane"), 120);
    expect(screen.getByRole("heading", { name: "Synthetic Patient 47" })).toBeInTheDocument();
    screenWide(true);
    screen.getByRole("heading", { name: "Synthetic Patient 47" }).focus();
    scroll(screen.getByTestId("pane"), 140);
    expect(screen.getByRole("heading", { name: "Synthetic Patient 47" })).toBeInTheDocument();
  });

  it("unfolds on Show note details and takes the focus to the patient's name", () => {
    render(<Harness />);
    scroll(screen.getByTestId("pane"), 120);
    fireEvent.click(screen.getByRole("button", { name: "Show note details" }));
    expect(screen.getByRole("heading", { name: "Synthetic Patient 47" })).toHaveFocus();
  });
});

describe("the folded note header", () => {
  const note = {
    ...noteDetail([]).note,
    status: "approved",
    patient_name: "Synthetic Patient 47",
    patient_age: 76,
    patient_sex: "Male",
    visit_type: "Established patient",
  } as NoteHeader;

  it("keeps the patient's name as the heading on one line with age, sex and visit type, and the status banner under it", () => {
    const onExpand = vi.fn();
    render(<CompactReviewHeader note={note} emAction={null} banner={<p>Voided</p>} onExpand={onExpand} />);
    expect(screen.getByRole("heading", { level: 1, name: "Synthetic Patient 47" })).toBeInTheDocument();
    expect(screen.getByText("76, Male · Established patient")).toBeInTheDocument();
    expect(screen.getByText("Voided")).toBeInTheDocument();
    const show = screen.getByRole("button", { name: "Show note details" });
    expect(show).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(show);
    expect(onExpand).toHaveBeenCalledTimes(1);
  });
});
