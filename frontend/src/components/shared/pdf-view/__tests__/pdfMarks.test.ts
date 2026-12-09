import { describe, expect, it, vi } from "vitest";
import type { Mark } from "@/lib/highlight";
import { hasTextLayer, pdfText, placeMarks, quotePlacement, type MarkBox } from "../pdfMarks";
import { page, run, SPLIT_NOTE, SPLIT_QUOTE, TWO_COLUMNS } from "./fakePdf";

interface Place {
  left: number;
  top: number;
  width: number;
  height: number;
}

function expectPlaced(box: MarkBox | undefined, place: Place): void {
  expect(box).toBeDefined();
  expect(box?.left).toBeCloseTo(place.left, 6);
  expect(box?.top).toBeCloseTo(place.top, 6);
  expect(box?.width).toBeCloseTo(place.width, 6);
  expect(box?.height).toBeCloseTo(place.height, 6);
}

const mark = (quote: string, keys: string[] = ["dx:I10"]): Mark => ({ quote, tone: "ok", keys });
const NO_SOURCES: readonly string[] = [];

describe("pdfText", () => {
  it("joins the runs, breaks lines where the PDF does and ends every page with a break", () => {
    const pages = [page(run("A", 0, 700, { endsLine: true }), run("B", 0, 690)), page(run("C", 0, 700))];
    expect(pdfText(pages)).toBe("A\nB\nC\n");
  });
});

describe("placeMarks", () => {
  it("draws a quote inside a run over its characters, from just below the baseline to the ascent", () => {
    const [boxes] = placeMarks([page(run("Hypertension above goal", 100, 700))], [mark("above goal")], NO_SOURCES);
    expect(boxes).toHaveLength(1);
    expectPlaced(boxes?.[0], { left: 230 / 600, top: 92 / 800, width: 100 / 600, height: 10 / 800 });
    expect(boxes?.[0]).toMatchObject({ first: true, part: false, text: "above goal", tone: "ok", focused: false, keys: ["dx:I10"] });
  });

  it("uses the same matching as the text view: case, spacing and punctuation fold", () => {
    const [boxes] = placeMarks([page(run("BP: Blood   Pressure, 150/90", 50, 500))], [mark("blood pressure 150/90")], NO_SOURCES);
    expect(boxes).toHaveLength(1);
    expect(boxes?.[0]?.text).toBe("Blood Pressure, 150/90");
  });

  it("draws one box per line for a quote that wraps, and only the first opens from the keyboard", () => {
    const pages = [page(run("Plan: increase", 50, 700, { endsLine: true }), run("metformin today", 50, 686))];
    const [boxes] = placeMarks(pages, [mark("increase metformin")], NO_SOURCES);
    expect(boxes).toHaveLength(2);
    expectPlaced(boxes?.[0], { left: 110 / 600, top: 92 / 800, width: 80 / 600, height: 10 / 800 });
    expectPlaced(boxes?.[1], { left: 50 / 600, top: 106 / 800, width: 90 / 600, height: 10 / 800 });
    expect(boxes?.map((box) => [box.first, box.highlight, box.text])).toEqual([
      [true, 0, "increase metformin"],
      [false, 0, "increase metformin"],
    ]);
  });

  it("places a quote that a page break splits on both pages", () => {
    const pages = [page(run("chronic kidney", 50, 60, { endsLine: true })), page(run("disease stage 3", 50, 740))];
    const [first, second] = placeMarks(pages, [mark("kidney disease")], NO_SOURCES);
    expectPlaced(first?.[0], { left: 130 / 600, top: 732 / 800, width: 60 / 600, height: 10 / 800 });
    expectPlaced(second?.[0], { left: 50 / 600, top: 52 / 800, width: 70 / 600, height: 10 / 800 });
    expect([first?.[0]?.first, second?.[0]?.first]).toEqual([true, false]);
  });

  it("joins the runs of one line into one box, so the underline is continuous", () => {
    const pages = [page(run("blood", 100, 500), run(" ", 150, 500), run("pressure", 160, 500))];
    const [boxes] = placeMarks(pages, [mark("blood pressure")], NO_SOURCES);
    expect(boxes).toHaveLength(1);
    expectPlaced(boxes?.[0], { left: 100 / 600, top: 292 / 800, width: 140 / 600, height: 10 / 800 });
  });

  it("never matches across a missing space, as the text view does not", () => {
    const pages = [page(run("blood", 100, 500), run("pressure", 160, 500))];
    expect(placeMarks(pages, [mark("blood pressure")], NO_SOURCES)).toEqual([[]]);
  });

  it("joins a word hyphenated at the end of a line", () => {
    const pages = [page(run("Patient is hyper-", 50, 700, { endsLine: true }), run("tension prone today", 50, 686))];
    const [boxes] = placeMarks(pages, [mark("hypertension prone")], NO_SOURCES);
    expect(boxes).toHaveLength(2);
    expectPlaced(boxes?.[0], { left: 160 / 600, top: 92 / 800, width: 60 / 600, height: 10 / 800 });
    expectPlaced(boxes?.[1], { left: 50 / 600, top: 106 / 800, width: 130 / 600, height: 10 / 800 });
    expect(boxes?.[0]?.text).toBe("hyper- tension prone");
  });

  it("follows the page's rotation", () => {
    const turned = { width: 800, height: 600, transform: [0, 1, 1, 0, 0, 0] };
    const [boxes] = placeMarks([{ frame: turned, runs: [run("Hypertension above goal", 100, 700)] }], [mark("above goal")], NO_SOURCES);
    expectPlaced(boxes?.[0], { left: 698 / 800, top: 230 / 600, width: 10 / 800, height: 100 / 600 });
  });

  it("merges overlapping quotes into one highlight that keeps every finding", () => {
    const marks: Mark[] = [
      { quote: "blood pressure", tone: "ok", keys: ["dx:I10"] },
      { quote: "pressure 150/90", tone: "warn", keys: ["cdiq-1"] },
    ];
    const [boxes] = placeMarks([page(run("blood pressure 150/90 today", 100, 500))], marks, NO_SOURCES);
    expect(boxes?.map((box) => [box.text, box.tone, box.keys])).toEqual([["blood pressure", "ok", ["dx:I10", "cdiq-1"]]]);
  });

  it("lets the focused quote win an overlap and marks it", () => {
    const marks: Mark[] = [
      { quote: "blood pressure", tone: "ok", keys: ["dx:I10"] },
      { quote: "pressure 150/90", tone: "warn", keys: ["cdiq-1"] },
      { quote: "150/90", tone: "ok", focused: true },
    ];
    const [boxes] = placeMarks([page(run("blood pressure 150/90 today", 100, 500))], marks, NO_SOURCES);
    expect(boxes?.map((box) => [box.text, box.focused, box.keys])).toEqual([
      ["blood pressure", false, ["dx:I10", "cdiq-1"]],
      ["150/90", true, ["cdiq-1"]],
    ]);
  });

  it("skips runs without width or size", () => {
    const flat = { ...run("above goal", 100, 700), width: 0 };
    expect(placeMarks([page(flat)], [mark("above goal")], NO_SOURCES)).toEqual([[]]);
  });
});

describe("placeMarks with the run's font measured", () => {
  const narrow = new Set(["i", "l", "t", " "]);
  const glyphs = (text: string) => [...text].reduce((sum, char) => sum + (narrow.has(char) ? 1 : 2), 0);

  it("places the characters by their measured widths scaled to the run, not by even shares", () => {
    const measure = vi.fn(glyphs);
    const [boxes] = placeMarks([page(run("Hypertension above goal", 100, 700, { font: "serif" }))], [mark("above")], NO_SOURCES, measure);
    expect(boxes).toHaveLength(1);
    expectPlaced(boxes?.[0], { left: (100 + (230 * 23) / 41) / 600, top: 92 / 800, width: (230 * 10) / 41 / 600, height: 10 / 800 });
    expect(measure).toHaveBeenCalledWith("Hypertension above goal", "serif");
  });

  it("falls back to even shares when the measure has nothing to say", () => {
    const [boxes] = placeMarks([page(run("Hypertension above goal", 100, 700))], [mark("above goal")], NO_SOURCES, () => 0);
    expectPlaced(boxes?.[0], { left: 230 / 600, top: 92 / 800, width: 100 / 600, height: 10 / 800 });
  });
});

describe("hasTextLayer", () => {
  it("treats a PDF with under 100 characters of text as a scan, as the backend's text reader does", () => {
    expect(hasTextLayer([page(), page(run("   ", 0, 0))])).toBe(false);
    expect(hasTextLayer([page(), page(run("A1c 8.4", 0, 0))])).toBe(false);
    expect(hasTextLayer([page(run("x".repeat(99), 0, 0))])).toBe(false);
    expect(hasTextLayer([page(run("x".repeat(100), 0, 0))])).toBe(true);
    expect(hasTextLayer([page(run("x".repeat(50), 0, 0, { endsLine: true }), run("x".repeat(49), 0, 0))])).toBe(true);
  });
});

describe("quotePlacement", () => {
  it("lists once each quote the note text holds but the PDF does not", () => {
    const pages = [page(run("Blood pressure 150/90 today.", 50, 700))];
    const sources = ["Blood pressure 150/90 today. Knee pain on both sides."];
    const marks = [mark("blood pressure"), mark("Knee pain on both sides"), mark("Knee pain on both sides", ["cdiq-1"]), mark("not in the note")];
    expect(quotePlacement(pages, marks, sources)).toEqual({ unplaced: ["Knee pain on both sides"], partial: [] });
  });

  it("lists a quote whose words the PDF holds in runs no box can be drawn for", () => {
    const flat = { ...run("Knee pain on both sides", 50, 700, { endsLine: true }), width: 0 };
    const upright = { ...run("Left knee", 50, 600), transform: [0, 10, -10, 0, 50, 600], width: 0 };
    const pages = [page(run("Blood pressure 150/90 today.", 50, 720, { endsLine: true }), flat, upright)];
    const sources = ["Blood pressure 150/90 today. Knee pain on both sides. Left knee"];
    const marks = [mark("blood pressure"), mark("Knee pain on both sides"), mark("left knee")];
    expect(quotePlacement(pages, marks, sources)).toEqual({ unplaced: ["Knee pain on both sides", "left knee"], partial: [] });
  });
});

describe("placeMarks with a quote the PDF holds only in parts", () => {
  const PLAN = SPLIT_QUOTE;
  const COLUMNS = TWO_COLUMNS;
  const NOTE = [SPLIT_NOTE];

  it("draws each run of the quote that two columns read across split, as a part of it", () => {
    const [boxes] = placeMarks([COLUMNS], [mark(PLAN)], NOTE);

    expect(boxes?.map((box) => [box.text, box.part, box.first, box.highlight, box.keys])).toEqual([
      ["continue lisinopril 20 mg daily", true, true, 0, ["dx:I10"]],
      ["and recheck blood pressure in two weeks", true, true, 1, ["dx:I10"]],
    ]);
    expectPlaced(boxes?.[0], { left: 110 / 600, top: 92 / 800, width: 310 / 600, height: 10 / 800 });
    expectPlaced(boxes?.[1], { left: 50 / 600, top: 106 / 800, width: 390 / 600, height: 10 / 800 });
    expect(quotePlacement([COLUMNS], [mark(PLAN)], NOTE)).toEqual({ unplaced: [], partial: [PLAN] });
  });

  it("draws the two parts of a quote that a page break with a footer and a header splits", () => {
    const quote = "Patient reports worsening pain in the left knee after a fall last week";
    const pages = [
      page(run("Patient reports worsening pain in the", 50, 60, { endsLine: true }), run("Page 1 of 2", 270, 30, { endsLine: true })),
      page(run("Riverside Clinic", 50, 770, { endsLine: true }), run("left knee after a fall last week.", 50, 740)),
    ];
    const [first, second] = placeMarks(pages, [mark(quote)], [`${quote}.`]);

    expect(first?.map((box) => [box.text, box.part, box.first])).toEqual([["Patient reports worsening pain in the", true, true]]);
    expect(second?.map((box) => [box.text, box.part, box.first])).toEqual([["left knee after a fall last week", true, true]]);
    expectPlaced(first?.[0], { left: 50 / 600, top: 732 / 800, width: 370 / 600, height: 10 / 800 });
    expectPlaced(second?.[0], { left: 50 / 600, top: 52 / 800, width: 320 / 600, height: 10 / 800 });
  });

  it("keeps a quote that shares only two words with the PDF off the page and in the list", () => {
    const pages = [page(run("Knee pain noted after the fall.", 50, 700))];
    const sources = ["Knee pain noted after the fall. Knee pain on both sides."];

    expect(placeMarks(pages, [mark("Knee pain on both sides")], sources)).toEqual([[]]);
    expect(quotePlacement(pages, [mark("Knee pain on both sides")], sources)).toEqual({ unplaced: ["Knee pain on both sides"], partial: [] });
  });

  it("draws parts only for a quote the note text holds", () => {
    expect(placeMarks([COLUMNS], [mark(PLAN)], NO_SOURCES)).toEqual([[]]);
    expect(quotePlacement([COLUMNS], [mark(PLAN)], NO_SOURCES)).toEqual({ unplaced: [], partial: [] });
  });

  it("never lets a part replace a quote placed whole: the whole one keeps the highlight and gains the part's findings", () => {
    const whole: Mark = { quote: "recheck blood pressure in two weeks", tone: "warn", keys: ["cdiq-1"] };
    const [boxes] = placeMarks([COLUMNS], [mark(PLAN), whole], NOTE);

    expect(boxes?.map((box) => [box.text, box.part, box.tone, box.keys])).toEqual([
      ["continue lisinopril 20 mg daily", true, "ok", ["dx:I10"]],
      ["recheck blood pressure in two weeks", false, "warn", ["cdiq-1", "dx:I10"]],
    ]);
    expectPlaced(boxes?.[1], { left: 90 / 600, top: 106 / 800, width: 350 / 600, height: 10 / 800 });
  });

  it("rings every part of the focused quote and keeps the findings on it", () => {
    const [boxes] = placeMarks([COLUMNS], [mark(PLAN), { quote: PLAN, tone: "ok", focused: true }], NOTE);

    expect(boxes?.map((box) => [box.text, box.focused, box.keys])).toEqual([
      ["continue lisinopril 20 mg daily", true, ["dx:I10"]],
      ["and recheck blood pressure in two weeks", true, ["dx:I10"]],
    ]);
  });

  it("draws the tone and findings of the marks given each time, though the matching of the same pages is kept", () => {
    const pages = [COLUMNS];
    placeMarks(pages, [mark(PLAN)], NOTE);
    const [boxes] = placeMarks(pages, [{ quote: PLAN, tone: "warn", keys: ["cdiq-1"] }], NOTE);

    expect(boxes?.map((box) => [box.tone, box.keys])).toEqual([
      ["warn", ["cdiq-1"]],
      ["warn", ["cdiq-1"]],
    ]);
  });
});
