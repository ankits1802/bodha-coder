import { describe, expect, it } from "vitest";
import { openQuestions } from "@/components/shared/noteQuestions";
import { highlightTone, marksFor, patternSource } from "../findings";
import { finding } from "./fixtures";

describe("highlightTone", () => {
  it("marks supported and accepted changes green", () => {
    expect(highlightTone({ kind: "diagnosis", action: "keep" })).toBe("ok");
    expect(highlightTone({ kind: "diagnosis", action: "add" })).toBe("ok");
    expect(highlightTone({ kind: "em", action: "lower" })).toBe("ok");
    expect(highlightTone({ kind: "em", action: "raise" })).toBe("ok");
    expect(highlightTone({ kind: "diagnosis", action: "replace" })).toBe("ok");
  });

  it("marks what needs detail orange", () => {
    expect(highlightTone({ kind: "diagnosis", action: "ask" })).toBe("warn");
    expect(highlightTone({ kind: "code_review", action: "review" })).toBe("warn");
    expect(highlightTone({ kind: "cdi_gap", action: "info" })).toBe("warn");
  });

  it("marks what is not supported red", () => {
    expect(highlightTone({ kind: "diagnosis", action: "remove" })).toBe("bad");
  });

  it("does not highlight audit notes or findings that do not apply", () => {
    expect(highlightTone({ kind: "audit_risk", action: "info" })).toBeNull();
    expect(highlightTone({ kind: "em", action: "not_applicable" })).toBeNull();
  });
});

describe("marksFor", () => {
  const findings = [
    finding({ key: "em", action: "keep", evidence: ["Hypertension, above goal"] }),
    finding({ key: "dx:N18.30", action: "ask", evidence: ["CKD, stable", "eGFR 38"] }),
    finding({ key: "risk-1", kind: "audit_risk", action: "info", evidence: ["ignored"] }),
  ];

  it("turns every evidence quote into a mark with the finding tone and the finding it leads to", () => {
    expect(marksFor(findings)).toEqual([
      { quote: "Hypertension, above goal", tone: "ok", keys: ["em"] },
      { quote: "CKD, stable", tone: "warn", keys: ["dx:N18.30"] },
      { quote: "eGFR 38", tone: "warn", keys: ["dx:N18.30"] },
    ]);
  });

  it("underlines only what the findings panel shows, so every highlight has its entry", () => {
    expect(marksFor(findings, new Set(["dx:N18.30"])).map((mark) => mark.quote)).toEqual(["CKD, stable", "eGFR 38"]);
  });
});

describe("copied text", () => {
  const passage = "Advanced dementia with dependence in all activities of daily living, continue current care";
  const copied = finding({
    key: "copied_text:same_passage:41",
    kind: "audit_risk",
    action: "info",
    severity: "High",
    evidence: [passage],
    detail: { source: "copied_text", signal: "same_passage", cluster_id: 41 },
  });

  it("knows a copied-text audit risk by its source", () => {
    expect(patternSource(copied)).toBe("copied_text");
    expect(patternSource(finding({ key: "risk-1", kind: "audit_risk", action: "info" }))).toBeNull();
    expect(patternSource(finding({ kind: "diagnosis", detail: { source: "copied_text" } }))).toBeNull();
  });

  it("highlights the copied passage in the note as needing a look", () => {
    const other = finding({ key: "risk-1", kind: "audit_risk", action: "info", evidence: ["ignored"] });
    expect(marksFor([copied, other])).toEqual([{ quote: passage, tone: "warn", keys: ["copied_text:same_passage:41"] }]);
  });
});

describe("repeat visits", () => {
  const plan = "Dizziness without vertigo, continue meclizine as needed and return if symptoms worsen";
  const repeat = finding({
    key: "repeat_visit:R42",
    kind: "audit_risk",
    action: "info",
    severity: "Medium",
    title: "Seen 3 times in 7 days for R42 with the same plan",
    evidence: [plan],
    detail: { source: "repeat_visit", code: "R42", days: 7, seen: 3 },
  });

  it("knows a repeat-visit audit risk by its source and only as an audit risk", () => {
    expect(patternSource(repeat)).toBe("repeat_visit");
    expect(patternSource(finding({ kind: "cdi_gap", detail: { source: "repeat_visit" } }))).toBeNull();
  });

  it("highlights the unchanged plan in the note as needing a look", () => {
    expect(marksFor([repeat])).toEqual([{ quote: plan, tone: "warn", keys: ["repeat_visit:R42"] }]);
  });
});

describe("outside AI tool", () => {
  const header = "https://chatgpt.com/c/6751a2b3 1/2";
  const drafted = finding({
    key: "outside_ai",
    kind: "audit_risk",
    action: "info",
    severity: "High",
    title: "Signs this note was drafted in an outside AI tool",
    evidence: [header],
    detail: { source: "outside_ai", signals: ["header_footer"], chatbots: ["ChatGPT"] },
  });

  it("knows an outside AI audit risk by its source and only as an audit risk", () => {
    expect(patternSource(drafted)).toBe("outside_ai");
    expect(patternSource(finding({ kind: "cdi_gap", detail: { source: "outside_ai" } }))).toBeNull();
  });

  it("highlights the lines that gave it away as needing a look", () => {
    expect(marksFor([drafted])).toEqual([{ quote: header, tone: "warn", keys: ["outside_ai"] }]);
  });
});

describe("openQuestions", () => {
  it("keeps only question findings still set to ask", () => {
    const asked = finding({ key: "dx:N18.30", action: "ask", choice: "ask" });
    const query = finding({ key: "cdiq-1", kind: "cdi_query", action: "ask", choice: "ask", code_before: null });
    const skipped = finding({ key: "cdiq-2", kind: "cdi_query", action: "ask", choice: "skip", code_before: null });
    const kept = finding({ key: "dx:E11.9", action: "ask", choice: "keep" });
    expect(openQuestions([asked, query, skipped, kept]).map((item) => item.key)).toEqual(["dx:N18.30", "cdiq-1"]);
  });
});
