import { finding } from "./fixtures";

export const ROWS = [
  { element: "problems", needed: "Moderate", shown: "Moderate", met: true, quotes: ["Hypertension, stable", "continue metoprolol 25 mg twice daily"] },
  { element: "data", needed: "Moderate", shown: "Straightforward", met: false, quotes: [] },
  { element: "risk", needed: "Moderate", shown: "Low", met: false, quotes: ["continue metoprolol 25 mg twice daily"] },
  { element: "time", needed: 30, shown: null, met: false, quotes: [] },
];

export const UPCODED = finding({
  kind: "em",
  key: "em",
  action: "lower",
  code_before: "99309",
  code_after: "99308",
  reasoning: "Billed 99309; the note supports 99308 because the verified decision making is Low.",
  detail: {
    verdict: "upcoded",
    levels: ROWS,
    gaps: [
      { elements: ["data"], needs: ["three unique tests"] },
      { elements: ["risk"], needs: ["prescription drug management", "its effect assessed"] },
      { elements: ["time"], needs: ["a total time of 30 minutes or more on the date of service"] },
    ],
    evidence_items: [
      { element: "risk", kind: "prescription_drug", label: "metoprolol", quotes: [], level: "Low", counted: true, why: "no_effect_assessed" },
      { element: "data", kind: "external_note", label: "Nursing notes", quotes: [], level: null, counted: false, why: "internal_record" },
      { element: "problems", kind: "stable_chronic", label: "Hypertension", quotes: [], level: "Moderate", counted: true, why: null },
    ],
    unverified: [{ element: "data", item: "CBC", field: "quote", quote: "CBC reviewed, normal" }],
    raise_blocked: null,
    raise_target: null,
    raise_capped: false,
    model_code: "99309",
    rail: "mdm",
  },
});

export const DOWNCODED = finding({
  kind: "em",
  key: "em",
  action: "raise",
  code_before: "99308",
  code_after: "99309",
  reasoning: "Billed 99308; the note supports 99309 because problems and risk are Moderate.",
  detail: { verdict: "downcoded", levels: ROWS, gaps: [], evidence_items: [], unverified: [], raise_target: "99310", raise_blocked: null, raise_capped: true },
});
