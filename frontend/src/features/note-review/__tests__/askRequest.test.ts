import { describe, expect, it } from "vitest";
import type { FixItem } from "@/lib/api/types";
import { MAX_WRITTEN, askBody, heldBack, initialDrafts, initialWritten, isAskValid, questionCount, quoteChoices } from "../askRequest";
import { finding } from "./fixtures";

const STAGE = finding({ kind: "cdi_query", key: "cdiq-1", action: "ask", code_before: null, choice: "ask", title: "What stage is the kidney disease?" });
const OPTIONS = { channel: "email" as const, hold: true };
const GAP: FixItem = { key: "gap-1", group: "specificity", text: "Anxiety without its type", finding_key: "gap-1", asked: false, left_out: false };

describe("the ask request", () => {
  it("sends the ticked questions with their wording and the written ones trimmed, counting both", () => {
    const drafts = initialDrafts([STAGE]);
    const body = askBody([STAGE], drafts, [{ id: "w1", text: "  Please document the cause.  " }], OPTIONS);
    expect(body).toEqual({
      questions: [{ key: "cdiq-1", text: "What stage is the kidney disease?" }],
      written: ["Please document the cause."],
      channel: "email",
      hold: true,
    });
    expect(questionCount(body)).toBe(2);
    expect(isAskValid(body)).toBe(true);
  });

  it("sends written questions alone when Bodha has none, and refuses an empty one or nothing at all", () => {
    expect(isAskValid(askBody([], {}, [{ id: "w1", text: "Please document the cause." }], OPTIONS))).toBe(true);
    expect(isAskValid(askBody([], {}, [{ id: "w1", text: "   " }], OPTIONS))).toBe(false);
    const unticked = { "cdiq-1": { include: false, text: "What stage?" } };
    expect(isAskValid(askBody([STAGE], unticked, [], OPTIONS))).toBe(false);
  });

  it("sends a written question with its quote from the note, and offers each quote of the findings once", () => {
    const body = askBody([], {}, [{ id: "w1", text: "Please document the stage.", quote: "  eGFR 38  " }], OPTIONS);
    expect(body.written).toEqual([{ text: "Please document the stage.", quote: "eGFR 38" }]);
    expect(isAskValid(body)).toBe(true);
    const quoted = finding({ ...STAGE, evidence: ["eGFR 38", " CKD, stable "] });
    expect(quoteChoices([quoted, { ...quoted, key: "cdiq-2" }])).toEqual(["eGFR 38", "CKD, stable"]);
  });

  it("starts the written questions from what is to fix, else one empty question when Bodha asks nothing", () => {
    expect(initialWritten([STAGE], [GAP])).toEqual([{ id: "fix-gap-1", text: "Anxiety without its type", fixKey: "gap-1" }]);
    expect(initialWritten([], [])).toEqual([{ id: "written-0", text: "" }]);
    expect(initialWritten([STAGE], [])).toEqual([]);
  });

  it("carries the weakness the provider may read under an item, and never one kept for the coder", () => {
    const necessity = { ...GAP, key: "necessity", group: "necessity", text: "Please document the reason for this visit." } as const;
    const weak = "Vital signs are missing despite the diagnoses.";
    expect(initialWritten([], [{ ...necessity, detail: weak, provider_detail: weak }])).toEqual([
      { id: "fix-necessity", text: "Please document the reason for this visit.", fixKey: "necessity", detail: weak },
    ]);
    expect(initialWritten([], [{ ...necessity, detail: "The claim cannot be defended.", provider_detail: null }])).toEqual([
      { id: "fix-necessity", text: "Please document the reason for this visit.", fixKey: "necessity" },
    ]);
    const body = askBody([], {}, initialWritten([], [{ ...necessity, detail: weak, provider_detail: weak }]), OPTIONS);
    expect(body.written).toEqual([{ text: "Please document the reason for this visit.", fix_key: "necessity" }]);
  });

  it("prefills at most ten items to fix and says how many wait", () => {
    const fixes = Array.from({ length: 13 }, (_, index) => ({ ...GAP, key: `gap-${index}` }));
    expect(initialWritten([], fixes)).toHaveLength(MAX_WRITTEN);
    expect(heldBack(fixes)).toBe(3);
    expect(heldBack(fixes.slice(0, 4))).toBe(0);
  });

  it("sends an item to fix with its key even in edited words, and leaves out an item removed from the dialog", () => {
    const signature = { ...GAP, key: "required:Provider signature", group: "missing", text: "Please document the provider signature." } as const;
    const written = initialWritten([], [GAP, signature]).slice(0, 1).map((draft) => ({ ...draft, text: "Please document the anxiety's type." }));
    const body = askBody([], {}, written, { ...OPTIONS, prefilled: [GAP, signature] });
    expect(body.written).toEqual([{ text: "Please document the anxiety's type.", fix_key: "gap-1" }]);
    expect(body.left_out).toEqual(["required:Provider signature"]);
    expect(askBody([], {}, initialWritten([], [GAP]), { ...OPTIONS, prefilled: [GAP] }).left_out).toBeUndefined();
  });

  it("refuses more written questions than the server takes", () => {
    const many = Array.from({ length: MAX_WRITTEN + 1 }, (_, index) => ({ id: `w${index}`, text: `Please document item ${index}.` }));
    expect(isAskValid(askBody([], {}, many.slice(0, MAX_WRITTEN), OPTIONS))).toBe(true);
    expect(isAskValid(askBody([], {}, many, OPTIONS))).toBe(false);
  });
});
