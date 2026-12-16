import { describe, expect, it } from "vitest";
import { isBlocking, isFixedInBilledCodes, needsDecision, reviewGroups, supportedToAccept, type ReviewCategory } from "../reviewList";
import { historyChanges, reviewView, tabChanges } from "../reviewView";
import { ADD_ON, ALL, LOWER, MATCHES, MISMATCH, NEW_DX, NOTE_CODE, REMOVAL, SUPPORTED, UNCONFIRMED } from "./reviewSet";
import { finding, noteDetail } from "./fixtures";

const keys = (category: ReviewCategory, lane = "coder") =>
  reviewGroups(noteDetail(ALL, { note: { lane } as never }))[category].map((row) => row.finding.key);

describe("review groups", () => {
  it("keeps every change to a billed code with the visit level and only the codes documented and not billed under documented, what stops approval first, then by dollar size", () => {
    expect(keys("changes")).toEqual(["mod:25", "dx:R69", "em"]);
    expect(keys("documented")).toEqual(["addon:96127", "dx:E11.65"]);
  });

  it("keeps a billed code Bodha would remove and the visit code the note states with the visit level, and leaves the documented addition to CDI", () => {
    const groups = reviewGroups(noteDetail(MISMATCH));
    expect(groups.changes.map((row) => row.finding.key)).toEqual(["em", "dx:E11.9", "note_code"]);
    expect(groups.documented.map((row) => row.finding.key)).toEqual(["dx:I10"]);
  });

  it("sends only an unconfirmed billed code other than the visit level to the billed codes to be fixed", () => {
    expect([UNCONFIRMED, NOTE_CODE, REMOVAL, { ...LOWER, action: "review" as const }].map(isFixedInBilledCodes)).toEqual([true, false, false, false]);
  });

  it("orders audit risks by severity before the audit's own findings, and a critical risk first while compliance holds the note", () => {
    expect(keys("audit")).toEqual(["risk-1", "risk-2", "finding:0"]);
    const audit = reviewGroups(noteDetail(ALL, { note: { lane: "compliance" } as never })).audit;
    expect(audit.map((row) => [row.finding.key, row.blocking])).toEqual([
      ["risk-1", true],
      ["risk-2", false],
      ["finding:0", false],
    ]);
  });

  it("keeps questions and suspected conditions in their own groups", () => {
    expect(keys("questions")).toEqual(["cdiq-1"]);
    expect(keys("hcc")).toEqual(["hcc:18"]);
  });

  it("folds the findings that only confirm the bill into one supported group", () => {
    const groups = reviewGroups(noteDetail(ALL));
    expect(groups.supported.map((item) => item.key)).toEqual(["dx:I10", "em-office"]);
    expect(supportedToAccept(groups).map((item) => item.key)).toEqual(["dx:I10", "em-office"]);
    const decided = reviewGroups(noteDetail([{ ...SUPPORTED, decided: true }, MATCHES]));
    expect(supportedToAccept(decided).map((item) => item.key)).toEqual(["em-office"]);
  });

  it("sets suggested wording under the finding it rewords", () => {
    const rows = reviewGroups(noteDetail(ALL)).documented;
    expect(rows.find((row) => row.finding.key === "dx:E11.65")?.wording.map((gap) => gap.key)).toEqual(["gap-1"]);
  });

  it("asks for a decision on anything blocking and on a change nobody has decided yet, documented or not", () => {
    const groups = reviewGroups(noteDetail([LOWER, { ...ADD_ON, decided: true }, NEW_DX]));
    expect([...groups.changes, ...groups.documented].map((row) => [row.finding.key, needsDecision(row)])).toEqual([
      ["em", true],
      ["addon:96127", false],
      ["dx:E11.65", true],
    ]);
    const blocked = reviewGroups(noteDetail([{ ...ADD_ON, decided: true, decide_again: true }])).documented;
    expect(blocked.map(needsDecision)).toEqual([true]);
  });

  it("asks nothing of a change left undecided on a note that is no longer open for decisions", () => {
    const approved = reviewGroups(noteDetail([LOWER, NEW_DX], { note: { lane: "coder", status: "approved" } as never }));
    expect([...approved.changes, ...approved.documented].map(needsDecision)).toEqual([false, false]);
  });
});

describe("a visit level Bodha could not confirm", () => {
  const visit = finding({ kind: "em", key: "em", action: "review", code_before: "99309", code_after: null, allowed: ["keep"] });
  const detail = noteDetail([visit]);

  it("stops approval until the coder keeps the billed level with a reason", () => {
    expect(isBlocking(visit, detail)).toBe(true);
    expect(isBlocking({ ...visit, choice: "keep", override: null }, detail)).toBe(true);
    expect(isBlocking({ ...visit, choice: "keep", override: { reason: "documentation", note: null } }, detail)).toBe(false);
  });

  it("keeps any other unconfirmed billed code blocking even with a reason", () => {
    const code = finding({ key: "dx:R69", action: "review", code_before: "R69", allowed: ["keep"] });
    expect(isBlocking({ ...code, choice: "keep", override: { reason: "documentation", note: null } }, detail)).toBe(true);
  });

  it("lets a billed code CMS does not list for the date be kept with a reason", () => {
    const code = finding({ kind: "code_review", key: "cpt:99999", action: "review", code_before: "99999", choice: "accept", allowed: ["keep"], detail: { keep_with_reason: true } });
    expect(isBlocking(code, detail)).toBe(true);
    expect(isBlocking({ ...code, choice: "keep", override: { reason: "documentation", note: null } }, detail)).toBe(false);
  });
});

describe("tabs in the address", () => {
  const view = (filter: string | null, tab: string | null, history: string | null = null) => reviewView({ filter, tab, history });

  it("reads the tab and opens old tab links on the nearest tab", () => {
    expect(view(null, "cdi")).toEqual({ tab: "cdi", history: false });
    expect(view(null, "fix").tab).toBe("fix");
    expect(view(null, "questions").tab).toBe("fix");
    expect(view(null, "codes").tab).toBe("overview");
    expect(view(null, "wording").tab).toBe("cdi");
    expect(view(null, "hcc").tab).toBe("cdi");
    expect(view(null, "history")).toEqual({ tab: "overview", history: true });
    expect(view(null, null, "1")).toEqual({ tab: "overview", history: true });
  });

  it("opens an Audit readiness link, and an old risk link, on the Audit readiness tab", () => {
    expect(view(null, "audit")).toEqual({ tab: "audit", history: false });
    expect(view(null, "risk")).toEqual({ tab: "audit", history: false });
    expect(view("audit", null)).toEqual({ tab: "audit", history: false });
    expect(view("risk", null)).toEqual({ tab: "audit", history: false });
    expect(view("audit", "cdi")).toEqual({ tab: "cdi", history: false });
  });

  it("opens old filter links on the nearest tab", () => {
    expect(view("all", null).tab).toBe("overview");
    expect(view("questions", null).tab).toBe("fix");
    expect(view("changes", null).tab).toBe("overview");
    expect(view("hcc", null).tab).toBe("cdi");
    expect(view("guidance", null).tab).toBe("cdi");
    expect(view("nonsense", "nonsense")).toEqual({ tab: "overview", history: false });
  });

  it("writes the tab and the drawer back without the old filter", () => {
    const fromFilter = view("guidance", null);
    expect(tabChanges(fromFilter, "overview")).toEqual({ tab: null, filter: null, history: null });
    expect(tabChanges(view(null, null, "1"), "fix")).toEqual({ tab: "fix", filter: null, history: "1" });
    expect(tabChanges(view(null, "audit"), "overview")).toEqual({ tab: null, filter: null, history: null });
    expect(historyChanges(fromFilter, true)).toEqual({ tab: "cdi", filter: null, history: "1" });
    expect(historyChanges(view(null, "history"), false)).toEqual({ tab: null, filter: null, history: null });
  });
});
