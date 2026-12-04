import { describe, expect, it } from "vitest";
import type { AddendumQuestion } from "@/lib/api/types";
import {
  draftBody,
  isComplete,
  isOpenQuestion,
  openAnswer,
  previewBody,
  previewHeader,
  signItems,
  storedDraft,
  toAnswers,
  type Drafts,
} from "../answers";
import { providerRequest } from "./requestFixture";

const stage: AddendumQuestion = {
  key: "cdiq-1",
  text: "What stage is the chronic kidney disease?",
  context: ["CKD, stable"],
  options: ["Stage 3a", "Stage 3b", "Other"],
};

const cause: AddendumQuestion = {
  key: "cdiq-2",
  text: "Is the kidney disease due to the diabetes?",
  context: [],
  options: ["Yes", "No", "Clinically undetermined", "Other"],
};

const questions = [stage, cause];
const PREVIEW = "Late entry by Elena Varga, MD on 4 Dec 2026 for the visit of 25 Nov 2026:\nCKD: Stage 3b.\nCause: Yes.";

describe("answers to one request", () => {
  it("is complete only when every question has a choice and Other has words", () => {
    expect(isComplete(questions, { "cdiq-1": { choice: "Stage 3b", comment: "" } })).toBe(false);
    const drafts: Drafts = { "cdiq-1": { choice: "Other", comment: "  " }, "cdiq-2": { choice: "Yes", comment: "" } };
    expect(isComplete(questions, drafts)).toBe(false);
    expect(isComplete(questions, { ...drafts, "cdiq-1": { choice: "Other", comment: "Stage 4" } })).toBe(true);
  });

  it("sends every question in order, trimmed, with an empty choice for one not answered yet", () => {
    expect(toAnswers(questions, { "cdiq-2": { choice: "Yes", comment: "  biopsy  " } })).toEqual([
      { key: "cdiq-1", choice: "", comment: null },
      { key: "cdiq-2", choice: "Yes", comment: "biopsy" },
    ]);
  });

  it("treats a lone Other as an answer in the provider's own words", () => {
    expect(isOpenQuestion({ ...stage, options: ["Other"] })).toBe(true);
    expect(openAnswer("Stage 4")).toEqual({ choice: "Other", comment: "Stage 4" });
    expect(openAnswer("   ")).toEqual({ choice: null, comment: "   " });
  });

  it("picks up the answers and wording saved on the server", () => {
    const request = providerRequest({
      questions,
      draft: { answers: [{ key: "cdiq-1", choice: "Stage 3a", comment: null }, { key: "cdiq-2", choice: "", comment: null }], wording: "Own words." },
    });
    expect(storedDraft(request)).toEqual({
      answers: { "cdiq-1": { choice: "Stage 3a", comment: "" }, "cdiq-2": { choice: null, comment: "" } },
      wording: "Own words.",
    });
  });

  it("signs each request with its answers and keeps only real edits to the wording", () => {
    const first = providerRequest({ id: "r-1", questions: [stage] });
    const second = providerRequest({ id: "r-2", questions: [cause] });
    const drafts = {
      "r-1": { answers: { "cdiq-1": { choice: "Stage 3b", comment: "" } }, wording: "   " },
      "r-2": { answers: { "cdiq-2": { choice: "No", comment: "" } }, wording: "Not due to diabetes." },
    };
    expect(signItems([first, second], drafts)).toEqual([
      { request_id: "r-1", answers: [{ key: "cdiq-1", choice: "Stage 3b", comment: null }], wording: null },
      { request_id: "r-2", answers: [{ key: "cdiq-2", choice: "No", comment: null }], wording: "Not due to diabetes." },
    ]);
    expect(draftBody([stage], drafts["r-1"]).wording).toBeNull();
  });

  it("splits the server's preview into its late-entry line and the provider's statements", () => {
    expect(previewHeader(PREVIEW)).toBe("Late entry by Elena Varga, MD on 4 Dec 2026 for the visit of 25 Nov 2026:");
    expect(previewBody(PREVIEW)).toBe("CKD: Stage 3b.\nCause: Yes.");
    expect(previewBody(null)).toBe("");
  });
});
