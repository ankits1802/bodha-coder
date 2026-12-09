import { describe, expect, it } from "vitest";
import { containsQuote, foldedWords, highlightSegments, markedRanges, markedRangesFrom, quoteFinder, quoteSpans, type Mark } from "@/lib/highlight";

describe("containsQuote", () => {
  it("finds a quote verbatim after folding case and whitespace", () => {
    expect(containsQuote("Assessment:\n  Hypertension above goal.", "hypertension ABOVE goal")).toBe(true);
    expect(containsQuote("Hypertension above goal.", "Hypertension at goal")).toBe(false);
    expect(containsQuote("Hypertension", "   ")).toBe(false);
  });

  it("folds compatibility forms as the backend's NFKC does: ligatures, full-width digits and accents typed in two parts", () => {
    expect(containsQuote("Patient ﬁnished the course.", "finished the course")).toBe(true);
    expect(containsQuote("BP １５０/９０ today", "BP 150/90")).toBe(true);
    expect(containsQuote("Café au lait spots", "café au lait")).toBe(true);
    expect(highlightSegments("Patient ﬁnished the course.", [{ quote: "finished", tone: "ok" }])).toEqual([
      { text: "Patient ", tone: null },
      { text: "ﬁnished", tone: "ok" },
      { text: " the course.", tone: null },
    ]);
  });

  it("answers the same from a finder that folds the text once for many quotes", () => {
    const found = quoteFinder("Assessment:\n  Hypertension above goal.");
    expect(found("hypertension ABOVE goal")).toBe(true);
    expect(found("Hypertension at goal")).toBe(false);
    expect(found("   ")).toBe(false);
  });
});

describe("highlightSegments", () => {
  it("marks an exact quote and keeps the surrounding text", () => {
    const text = "BP 148/88. eGFR 38, creatinine 1.5.";

    expect(highlightSegments(text, [{ quote: "eGFR 38", tone: "warn" }])).toEqual([
      { text: "BP 148/88. ", tone: null },
      { text: "eGFR 38", tone: "warn" },
      { text: ", creatinine 1.5.", tone: null },
    ]);
  });

  it("ignores case and runs of whitespace but never matches approximately", () => {
    const text = "eGFR  38,\ncreatinine 1.5.";

    expect(highlightSegments(text, [{ quote: "egfr 38, creatinine", tone: "warn" }])).toEqual([
      { text: "eGFR  38,\ncreatinine", tone: "warn" },
      { text: " 1.5.", tone: null },
    ]);
    expect(highlightSegments(text, [{ quote: "eGFR 39", tone: "warn" }])).toEqual([{ text, tone: null }]);
    expect(highlightSegments(text, [{ quote: "eGFR38", tone: "warn" }])).toEqual([{ text, tone: null }]);
  });

  it("marks every occurrence of a quote", () => {
    expect(highlightSegments("CKD, stable. CKD stage?", [{ quote: "CKD", tone: "bad" }])).toEqual([
      { text: "CKD", tone: "bad" },
      { text: ", stable. ", tone: null },
      { text: "CKD", tone: "bad" },
      { text: " stage?", tone: null },
    ]);
  });

  it("keeps the earlier quote when two quotes overlap", () => {
    const marks = [
      { quote: "diabetes with hyperglycemia", tone: "warn" as const },
      { quote: "Type 2 diabetes", tone: "ok" as const },
    ];

    expect(highlightSegments("Type 2 diabetes with hyperglycemia", marks)).toEqual([
      { text: "Type 2 diabetes", tone: "ok" },
      { text: " with hyperglycemia", tone: null },
    ]);
  });

  it("joins a word hyphenated across a line end, as the backend's quote check does", () => {
    const text = "Patient is hyper-\n  tension prone. Plan: follow-up in 2 weeks.";

    expect(containsQuote(text, "is hypertension prone")).toBe(true);
    expect(containsQuote(text, "follow up in 2 weeks")).toBe(true);
    expect(highlightSegments(text, [{ quote: "hypertension prone", tone: "ok" }])).toEqual([
      { text: "Patient is ", tone: null },
      { text: "hyper-\n  tension prone", tone: "ok" },
      { text: ". Plan: follow-up in 2 weeks.", tone: null },
    ]);
  });

  it("treats punctuation like whitespace, so a quote that differs only in punctuation is found", () => {
    const text = "Plan: follow-up in 2 weeks; BP 148/88.";

    expect(containsQuote(text, "follow up in 2 weeks")).toBe(true);
    expect(containsQuote(text, "BP 148 88")).toBe(true);
    expect(containsQuote(text, "followup in 2 weeks")).toBe(false);
    expect(highlightSegments(text, [{ quote: "BP 148 88", tone: "ok" }])).toEqual([
      { text: "Plan: follow-up in 2 weeks; ", tone: null },
      { text: "BP 148/88", tone: "ok" },
      { text: ".", tone: null },
    ]);
    expect(highlightSegments(text, [{ quote: "(BP 148/88.)", tone: "ok" }])).toEqual([
      { text: "Plan: follow-up in 2 weeks; ", tone: null },
      { text: "BP 148/88", tone: "ok" },
      { text: ".", tone: null },
    ]);
    expect(highlightSegments(text, [{ quote: "BP 148/88.", tone: "ok" }])).toEqual([
      { text: "Plan: follow-up in 2 weeks; ", tone: null },
      { text: "BP 148/88.", tone: "ok" },
    ]);
  });

  it("marks a focused quote over an evidence quote that overlaps it", () => {
    const text = "Hypertension above goal, start amlodipine 5 mg daily.";
    const marks = [
      { quote: "Hypertension above goal, start amlodipine", tone: "ok" as const },
      { quote: "start amlodipine 5 mg daily", tone: "ok" as const, focused: true },
    ];

    expect(highlightSegments(text, marks)).toEqual([
      { text: "Hypertension above goal, ", tone: null },
      { text: "start amlodipine 5 mg daily", tone: "ok", focused: true },
      { text: ".", tone: null },
    ]);
  });

  it("ignores blank quotes and trims quote whitespace", () => {
    expect(highlightSegments("Hypertension", [{ quote: "   ", tone: "ok" }])).toEqual([{ text: "Hypertension", tone: null }]);
    expect(highlightSegments("Hypertension", [{ quote: " Hypertension ", tone: "ok" }])).toEqual([
      { text: "Hypertension", tone: "ok" },
    ]);
  });

  it("keeps every finding behind a highlight, even when two quotes overlap", () => {
    const text = "Blood pressure 150/90 on losartan 50 mg daily.";
    const segments = highlightSegments(text, [
      { quote: "Blood pressure 150/90", tone: "ok", keys: ["em"] },
      { quote: "150/90 on losartan", tone: "warn", keys: ["icd:I10"] },
    ]);
    const marked = segments.filter((segment) => segment.tone !== null);
    expect(marked).toEqual([{ text: "Blood pressure 150/90", tone: "ok", keys: ["em", "icd:I10"] }]);
  });
});

describe("quoteSpans", () => {
  it("gives the source offsets of every place a quote is found", () => {
    expect(quoteSpans("CKD, stable. CKD stage?")("ckd")).toEqual([
      { start: 0, end: 3 },
      { start: 13, end: 16 },
    ]);
    expect(quoteSpans("CKD, stable.")("eGFR")).toEqual([]);
  });
});

describe("markedRanges", () => {
  it("gives the source offsets of each kept highlight, the one matcher the text and PDF views share", () => {
    const text = "Blood pressure 150/90 on losartan 50 mg daily.";
    const ranges = markedRanges(text, [
      { quote: "Blood pressure 150/90", tone: "ok", keys: ["em"] },
      { quote: "150/90 on losartan", tone: "warn", keys: ["icd:I10"] },
      { quote: "50 mg daily", tone: "bad", focused: true },
    ]);

    expect(ranges).toEqual([
      { start: 0, end: 21, tone: "ok", focused: false, keys: ["em", "icd:I10"] },
      { start: 34, end: 45, tone: "bad", focused: true, keys: [] },
    ]);
  });
});

describe("markedRangesFrom", () => {
  it("resolves the spans a finder gives as markedRanges does: one highlight that keeps every finding", () => {
    const find = (quote: string) => (quote === "elsewhere" ? [] : [{ start: 2, end: 6 }]);
    const marks: Mark[] = [
      { quote: "first", tone: "ok", keys: ["a"] },
      { quote: "second", tone: "warn", keys: ["b"] },
      { quote: "elsewhere", tone: "bad", keys: ["c"] },
    ];

    expect(markedRangesFrom(find, marks)).toEqual([{ start: 2, end: 6, tone: "ok", focused: false, keys: ["a", "b"] }]);
  });
});

describe("foldedWords", () => {
  it("splits the folded text into words, each with the source characters it came from", () => {
    expect(foldedWords("BP: Blood   Pressure, 150/90")).toEqual([
      { word: "bp", start: 0, end: 2 },
      { word: "blood", start: 4, end: 9 },
      { word: "pressure", start: 12, end: 20 },
      { word: "150", start: 22, end: 25 },
      { word: "90", start: 26, end: 28 },
    ]);
  });

  it("joins a word hyphenated at the end of a line, as the quote matcher does", () => {
    expect(foldedWords("hyper-\ntension")).toEqual([{ word: "hypertension", start: 0, end: 14 }]);
  });

  it("finds no words in blank text", () => {
    expect(foldedWords(" \n ")).toEqual([]);
  });
});
