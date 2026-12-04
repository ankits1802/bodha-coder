import { describe, expect, it } from "vitest";
import { askBody, initialDrafts, isAskValid, questionCount, quoteChoices } from "../askRequest";
import { finding } from "./fixtures";

const STAGE = finding({ kind: "cdi_query", key: "cdiq-1", action: "ask", code_before: null, choice: "ask", title: "What stage is the kidney disease?" });
const OPTIONS = { channel: "email" as const, hold: true };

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
});
