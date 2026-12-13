import { describe, expect, it } from "vitest";
import { decisionOrder } from "../decisionFlow";
import { reviewGroups } from "../reviewList";
import { blockerCounts, blockers, decisionSections, shownTabs, tabCounts, tabEntries, tabItems, tabRows } from "../reviewTabs";
import { finding, noteDetail } from "./fixtures";
import { ALL, LOWER, QUERY } from "./reviewSet";

const MEAT = finding({ key: "dx:E78.5", title: "Hyperlipidemia", detail: { meat: "Assessed, statin continued.", status: "supported" } });
const READ = { analysis: { status: "succeeded", cdi: { overallCDIScore: 92, codeLinkingOpportunities: [{ diagnosis: "E11.65 with N18.30", relatedFindings: "", suggestion: "Link them" }] }, audit: { overallComplianceScore: 93.6 } } as never };

describe("what each tab holds", () => {
  const groups = reviewGroups(noteDetail(ALL));

  it("moves through the changes on the overview, the suspected conditions on CDI and the questions on To fix", () => {
    expect(decisionOrder(tabRows(groups, "overview"))).toEqual(["mod:25", "em", "addon:96127", "dx:E11.65"]);
    expect(decisionOrder(tabRows(groups, "cdi"))).toEqual(["hcc:18"]);
    expect(decisionOrder(tabRows(groups, "fix"))).toEqual(["cdiq-1"]);
    expect(tabRows(groups, "audit").map((row) => row.finding.key)).toEqual(["risk-1", "risk-2", "finding:0"]);
  });

  it("leads every highlight on the overview to its row and the section that holds it", () => {
    const entries = tabEntries(noteDetail(ALL), groups, "overview");
    expect(entries.get("em")).toEqual({ row: "em", section: "changes" });
    expect(entries.get("gap-1")).toEqual({ row: "dx:E11.65", section: "changes" });
    expect(entries.get("em-office")).toEqual({ row: "evidence:em-office", section: "evidence" });
    expect(entries.has("hcc:18")).toBe(false);
    expect(entries.has("dx:I10")).toBe(false);
    expect(entries.has("cdiq-1")).toBe(false);
    expect(entries.has("risk-1")).toBe(false);
  });

  it("leads the highlights of To fix to the question and to the item each finding feeds", () => {
    const fixes = [{ key: "gap-2", group: "specificity", text: "Asthma without its severity", finding_key: "gap-2", asked: false, left_out: false }] as const;
    const detail = noteDetail(ALL, { fixes: [...fixes] });
    const entries = tabEntries(detail, reviewGroups(detail), "fix");
    expect(entries.get("cdiq-1")).toEqual({ row: "cdiq-1", section: null });
    expect(entries.get("gap-2")).toEqual({ row: "fix:gap-2", section: null });
    expect(entries.has("em")).toBe(false);
  });

  it("gives each audit risk and specificity gap its own row to open, and leaves the MEAT rows open", () => {
    const detail = noteDetail([...ALL, MEAT]);
    const audit = tabEntries(detail, reviewGroups(detail), "audit");
    expect(audit.get("risk-1")).toEqual({ row: "risk-1", section: "risk-1" });
    const cdi = tabEntries(detail, reviewGroups(detail), "cdi");
    expect(cdi.get("gap-2")).toEqual({ row: "gap-2", section: "gap-2" });
    expect(cdi.get("dx:E78.5")).toEqual({ row: "dx:E78.5", section: null });
    expect(cdi.get("hcc:18")).toEqual({ row: "hcc:18", section: "hcc" });
    expect(cdi.get("dx:I10")).toEqual({ row: "dx:I10", section: "supported" });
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
  it("shows the CDI and audit scores and counts everything to fix", () => {
    const detail = noteDetail(ALL, READ);
    expect(tabCounts(detail, reviewGroups(detail))).toEqual({ overview: null, cdi: 92, audit: 94, fix: 1 });
  });

  it("shows a tab only when it has something, or when it is the one chosen", () => {
    const detail = noteDetail([LOWER]);
    expect(shownTabs(detail, reviewGroups(detail), "overview")).toEqual(["overview", "cdi"]);
    expect(shownTabs(detail, reviewGroups(detail), "audit")).toEqual(["overview", "cdi", "audit"]);
    const full = noteDetail(ALL);
    expect(shownTabs(full, reviewGroups(full), "overview")).toEqual(["overview", "cdi", "audit", "fix"]);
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
      ["cdiq-2", "questions", "fix", null],
    ]);
    expect(blockerCounts(blockers(groups))).toEqual({ overview: 2, cdi: 0, audit: 1, fix: 1 });
  });

  it("puts a dot on each tab that holds one, named by how many", () => {
    const items = tabItems(detail, groups, "overview");
    expect(items.map((item) => [item.value, item.attention])).toEqual([
      ["overview", "2 need a decision"],
      ["cdi", null],
      ["audit", "1 needs a decision"],
      ["fix", "1 needs a decision"],
    ]);
    expect(items.find((item) => item.value === "fix")?.count).toBe(2);
  });

  it("colours the Audit readiness dot bad while a critical risk holds the note, as the header and the score say, and names it Audit on a phone", () => {
    const items = tabItems(detail, groups, "overview");
    expect(items.map((item) => [item.value, item.attentionTone])).toEqual([
      ["overview", "warn"],
      ["cdi", "warn"],
      ["audit", "bad"],
      ["fix", "warn"],
    ]);
    expect(items.find((item) => item.value === "audit")?.short).toBe("Audit");
    const coder = noteDetail(ALL);
    expect(tabItems(coder, reviewGroups(coder), "overview").find((item) => item.value === "audit")?.attentionTone).toBe("warn");
  });

  it("lists nothing when no item holds approval", () => {
    expect(blockers(reviewGroups(noteDetail([LOWER, QUERY])))).toEqual([]);
  });
});
