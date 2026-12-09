import { describe, expect, it } from "vitest";
import { decisionOrder } from "../decisionFlow";
import { reviewGroups } from "../reviewList";
import { blockerCounts, blockers, decisionSections, shownTabs, tabCounts, tabEntries, tabItems, tabRows } from "../reviewTabs";
import { finding, noteDetail } from "./fixtures";
import { ALL, LOWER, QUERY } from "./reviewSet";

const MEAT = finding({ key: "dx:E78.5", title: "Hyperlipidemia", detail: { meat: "Assessed, statin continued.", status: "supported" } });
const READ = { analysis: { status: "succeeded", cdi: { codeLinkingOpportunities: [{ diagnosis: "E11.65 with N18.30", relatedFindings: "", suggestion: "Link them" }] }, audit: { overallComplianceScore: 93.6 } } as never };

describe("what each tab holds", () => {
  const groups = reviewGroups(noteDetail(ALL));

  it("moves through the changes and suspected conditions on the overview, and through the questions on their tab", () => {
    expect(decisionOrder(tabRows(groups, "overview"))).toEqual(["mod:25", "em", "addon:96127", "dx:E11.65", "hcc:18"]);
    expect(decisionOrder(tabRows(groups, "questions"))).toEqual(["cdiq-1"]);
    expect(tabRows(groups, "audit").map((row) => row.finding.key)).toEqual(["risk-1", "risk-2", "finding:0"]);
    expect(tabRows(groups, "cdi")).toEqual([]);
  });

  it("leads every highlight on the overview to its row and the section that holds it", () => {
    const entries = tabEntries(noteDetail(ALL), groups, "overview");
    expect(entries.get("em")).toEqual({ row: "em", section: "changes" });
    expect(entries.get("gap-1")).toEqual({ row: "dx:E11.65", section: "changes" });
    expect(entries.get("hcc:18")).toEqual({ row: "hcc:18", section: "hcc" });
    expect(entries.get("dx:I10")).toEqual({ row: "dx:I10", section: "supported" });
    expect(entries.has("cdiq-1")).toBe(false);
    expect(entries.has("risk-1")).toBe(false);
  });

  it("gives each audit risk and specificity gap its own row to open, and leaves the MEAT rows open", () => {
    const detail = noteDetail([...ALL, MEAT]);
    const audit = tabEntries(detail, reviewGroups(detail), "audit");
    expect(audit.get("risk-1")).toEqual({ row: "risk-1", section: "risk-1" });
    const cdi = tabEntries(detail, reviewGroups(detail), "cdi");
    expect(cdi.get("gap-2")).toEqual({ row: "gap-2", section: "gap-2" });
    expect(cdi.get("dx:E78.5")).toEqual({ row: "dx:E78.5", section: null });
    expect(cdi.has("em")).toBe(false);
  });

  it("opens the sections that need a decision", () => {
    expect([...decisionSections(groups)]).toEqual(["changes"]);
    const compliance = reviewGroups(noteDetail(ALL, { note: { lane: "compliance" } as never }));
    expect([...decisionSections(compliance)]).toEqual(["changes", "risk-1"]);
    expect([...decisionSections(reviewGroups(noteDetail([{ ...LOWER, decided: true }])))]).toEqual([]);
  });
});

describe("the tab row", () => {
  it("counts the CDI items, shows the audit score and counts the questions", () => {
    const detail = noteDetail(ALL, READ);
    expect(tabCounts(detail, reviewGroups(detail))).toEqual({ overview: null, cdi: 3, audit: 94, questions: 1 });
  });

  it("shows a tab only when it has something, or when it is the one chosen", () => {
    const detail = noteDetail([LOWER]);
    expect(shownTabs(detail, reviewGroups(detail), "overview")).toEqual(["overview"]);
    expect(shownTabs(detail, reviewGroups(detail), "audit")).toEqual(["overview", "audit"]);
    const full = noteDetail(ALL);
    expect(shownTabs(full, reviewGroups(full), "overview")).toEqual(["overview", "cdi", "audit", "questions"]);
  });
});

describe("what holds approval", () => {
  const returned = { ...QUERY, key: "cdiq-2", title: "Laterality of the fracture", decide_again: true };
  const detail = noteDetail([...ALL, returned], { note: { lane: "compliance" } as never });
  const groups = reviewGroups(detail);

  it("lists each item that blocks approval with the tab and the section that hold it, in the order of the tabs", () => {
    expect(blockers(groups).map(({ key, category, tab, section }) => [key, category, tab, section])).toEqual([
      ["mod:25", "changes", "overview", "changes"],
      ["dx:R69", "changes", "overview", "changes"],
      ["risk-1", "audit", "audit", "risk-1"],
      ["cdiq-2", "questions", "questions", null],
    ]);
    expect(blockerCounts(blockers(groups))).toEqual({ overview: 2, cdi: 0, audit: 1, questions: 1 });
  });

  it("puts a dot on each tab that holds one, named by how many", () => {
    const items = tabItems(detail, groups, "overview");
    expect(items.map((item) => [item.value, item.attention])).toEqual([
      ["overview", "2 need a decision"],
      ["cdi", null],
      ["audit", "1 needs a decision"],
      ["questions", "1 needs a decision"],
    ]);
    expect(items.find((item) => item.value === "questions")?.count).toBe(2);
  });

  it("lists nothing when no item holds approval", () => {
    expect(blockers(reviewGroups(noteDetail([LOWER, QUERY])))).toEqual([]);
  });
});
