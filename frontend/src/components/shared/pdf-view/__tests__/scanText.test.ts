import { describe, expect, it } from "vitest";
import type { Mark } from "@/lib/highlight";
import type { ScanPage, ScanWord } from "../pdfFile";
import { hasTextLayer, pdfText, placeMarks, quotePlacement, type MarkBox } from "../pdfMarks";
import { needsScanWords, withScanWords } from "../scanText";
import { page, run } from "./fakePdf";

const BLOOD: ScanWord = { text: "Blood", left: 0.1, top: 0.2, width: 0.08, height: 0.02 };
const PRESSURE: ScanWord = { text: "pressure", left: 0.19, top: 0.2, width: 0.12, height: 0.02 };
const READING: ScanWord = { text: "150/90", left: 0.1, top: 0.23, width: 0.09, height: 0.02 };
const SCANNED: ScanPage = { page: 1, lines: [[BLOOD, PRESSURE], [READING]] };
const OWN_TEXT = "Assessment and plan: type 2 diabetes with hyperglycemia, increase metformin; hypertension above goal, add amlodipine.";

const mark = (quote: string): Mark => ({ quote, tone: "ok", keys: ["dx:I10"] });
const word = (text: string, left: number, top: number, width: number): ScanWord => ({ text, left, top, width, height: 0.02 });

function expectAt(box: MarkBox | undefined, left: number, top: number, width: number, height: number): void {
  expect(box?.left).toBeCloseTo(left, 6);
  expect(box?.top).toBeCloseTo(top, 6);
  expect(box?.width).toBeCloseTo(width, 6);
  expect(box?.height).toBeCloseTo(height, 6);
}

describe("withScanWords", () => {
  it("reads a scanned page's words in order, a space between words and a break after each line", () => {
    expect(pdfText(withScanWords([page()], [SCANNED]))).toBe("Blood pressure\n150/90\n\n");
  });

  it("draws a quote over the words on the scanned page, one box per line, at the place the words were read", () => {
    const [boxes] = placeMarks(withScanWords([page()], [SCANNED]), [mark("blood pressure 150/90")], []);

    expect(boxes).toHaveLength(2);
    expectAt(boxes?.[0], 0.1, 0.2, 0.21, 0.02);
    expectAt(boxes?.[1], 0.1, 0.23, 0.09, 0.02);
    expect(boxes?.map((box) => [box.first, box.text])).toEqual([
      [true, "Blood pressure 150/90"],
      [false, "Blood pressure 150/90"],
    ]);
  });

  it("places part of a word's line by the word, so a quote inside a line starts at its first word", () => {
    const [boxes] = placeMarks(withScanWords([page()], [SCANNED]), [mark("pressure")], []);

    expect(boxes).toHaveLength(1);
    expectAt(boxes?.[0], 0.19, 0.2, 0.12, 0.02);
  });

  it("lists a quote the note holds but the scanned words do not as not placed", () => {
    const texts = withScanWords([page()], [SCANNED]);
    const sources = ["Blood pressure 150/90. Knee pain on both sides."];

    expect(quotePlacement(texts, [mark("blood pressure 150/90"), mark("Knee pain on both sides")], sources)).toEqual({
      unplaced: ["Knee pain on both sides"],
      partial: [],
    });
  });

  it("draws the parts of a quote whose words two columns of a scanned page split, as on a page with its own text", () => {
    const quote = "continue lisinopril 20 mg daily and recheck in two weeks";
    const columns: ScanPage = {
      page: 1,
      lines: [
        [word("Continue", 0.1, 0.2, 0.1), word("lisinopril", 0.21, 0.2, 0.1), word("20", 0.32, 0.2, 0.02), word("mg", 0.35, 0.2, 0.03), word("daily", 0.39, 0.2, 0.05)],
        [word("BP", 0.6, 0.2, 0.03), word("150/90", 0.64, 0.2, 0.06)],
        [word("and", 0.1, 0.23, 0.04), word("recheck", 0.15, 0.23, 0.08), word("in", 0.24, 0.23, 0.02), word("two", 0.27, 0.23, 0.03), word("weeks", 0.31, 0.23, 0.06)],
        [word("Pulse", 0.6, 0.23, 0.05), word("88", 0.66, 0.23, 0.02)],
      ],
    };
    const texts = withScanWords([page()], [columns]);
    const sources = [`${quote}. BP 150/90. Pulse 88.`];

    const [boxes] = placeMarks(texts, [mark(quote)], sources);

    expect(boxes?.map((box) => [box.text, box.part, box.first])).toEqual([
      ["Continue lisinopril 20 mg daily", true, true],
      ["and recheck in two weeks", true, true],
    ]);
    expectAt(boxes?.[0], 0.1, 0.2, 0.34, 0.02);
    expectAt(boxes?.[1], 0.1, 0.23, 0.27, 0.02);
    expect(quotePlacement(texts, [mark(quote)], sources)).toEqual({ unplaced: [], partial: [quote] });
  });

  it("keeps a page's own text when it has a text layer, and a scanned page Bodha has not read", () => {
    const own = page(run(OWN_TEXT, 50, 700));
    const unread = page();
    const texts = withScanWords([own, unread], [{ ...SCANNED, page: 1 }, { page: 2, lines: [] }]);

    expect(texts[0]).toBe(own);
    expect(texts[1]).toBe(unread);
    expect(hasTextLayer([unread])).toBe(false);
  });

  it("gives the scanned words to the page they were read from", () => {
    const texts = withScanWords([page(run(OWN_TEXT, 50, 700)), page()], [{ ...SCANNED, page: 2 }]);

    expect(pdfText(texts)).toBe(`${OWN_TEXT}\nBlood pressure\n150/90\n\n`);
  });
});

describe("needsScanWords", () => {
  it("asks for words only when some page has under 100 characters of its own text", () => {
    expect(needsScanWords([page(run(OWN_TEXT, 50, 700))])).toBe(false);
    expect(needsScanWords([page(run(OWN_TEXT, 50, 700)), page(run("Signed by Dr. Lee", 50, 700))])).toBe(true);
    expect(needsScanWords([page()])).toBe(true);
  });
});
