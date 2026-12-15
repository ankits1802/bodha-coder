import { describe, expect, it } from "vitest";
import { decisionOrder } from "../decisionFlow";
import { sectionsToOpen } from "../fixSections";
import { reviewGroups } from "../reviewList";
import { blockerCounts, blockers, decisionSections, shownTabs, tabCounts, tabEntries, tabItems, tabRows } from "../reviewTabs";
import { finding, noteDetail } from "./fixtures";
import { ALL, LOWER, MISMATCH, NEW_DX, QUERY, SUSPECTED, UNCONFIRMED } from "./reviewSet";

const MEAT = finding({ key: "dx:E78.5", title: "Hyperlipidemia", detail: { meat: "Assessed, statin continued.", status: "supported" } });
const READ = { analysis: { status: "succeeded", cdi: { overallCDIScore: 92, codeLinkingOpportunities: [{ diagnosis: "E11.65 with N18.30", relatedFindings: "", suggestion: "Link them" }] }, audit: { overallComplianceScore: 93.6 } } as never };

describe("what each tab holds", () => {
  const groups = reviewGroups(noteDetail(ALL));

  it("moves through the changes to billed codes on the overview, the codes documented and not billed and the suspected conditions on CDI and the questions on To fix", () => {
    expect(decisionOrder(tabRows(groups, "overview"))).toEqual(["mod:25", "em"]);
    expect(tabRows(groups, "overview").map((row) => row.finding.key)).toEqual(["mod:25", "dx:R69", "em", "risk-1", "risk-2", "finding:0"]);
    expect(decisionOrder(tabRows(groups, "cdi"))).toEqual(["addon:96127", "dx:E11.65", "hcc:18"]);
    expect(decisionOrder(tabRows(groups, "fix"))).toEqual(["cdiq-1"]);
  });

  it("stops on a billed code Bodha would remove before Approve, on the overview where the visit level is decided", () => {
    const mismatch = reviewGroups(noteDetail(MISMATCH));
    expect(decisionOrder(tabRows(mismatch, "overview"))).toEqual(["em", "dx:E11.9"]);
    expect(tabRows(mismatch, "overview").map((row) => row.finding.key)).toEqual(["em", "dx:E11.9", "note_code"]);
    expect(decisionOrder(tabRows(mismatch, "cdi"))).toEqual(["dx:I10"]);
  });

  it("opens every To fix section at once when a row of To fix is revealed, and only its own row elsewhere", () => {
    expect(sectionsToOpen("to-fix:questions")).toEqual(["to-fix:missing", "to-fix:necessity", "to-fix:specificity", "to-fix:finding", "to-fix:notes", "to-fix:questions"]);
    expect(sectionsToOpen("risk-1")).toEqual(["risk-1"]);
    expect(sectionsToOpen(null)).toEqual([]);
  });

  it("leads every highlight on the overview to its row, the audit findings included", () => {
    const entries = tabEntries(noteDetail(ALL), groups, "overview");
    expect(entries.get("em")).toEqual({ row: "em", section: null });
    expect(entries.get("mod:25")).toEqual({ row: "mod:25", section: null });
    expect(entries.get("dx:R69")).toEqual({ row: "dx:R69", section: null });
    expect(entries.get("em-office")).toEqual({ row: "evidence:em-office", section: "evidence" });
    expect(entries.get("risk-1")).toEqual({ row: "risk-1", section: "risk-1" });
    expect(entries.get("finding:0")).toEqual({ row: "finding:0", section: "finding:0" });
    expect(entries.has("dx:E11.65")).toBe(false);
    expect(entries.has("gap-1")).toBe(false);
    expect(entries.has("hcc:18")).toBe(false);
    expect(entries.has("dx:I10")).toBe(false);
    expect(entries.has("cdiq-1")).toBe(false);
  });

  it("leads the highlights of To fix to the question and to the item each finding feeds, in the section that holds it", () => {
    const fixes = [{ key: "gap-2", group: "specificity", text: "Asthma without its severity", finding_key: "gap-2", asked: false, left_out: false }] as const;
    const detail = noteDetail(ALL, { fixes: [...fixes] });
    const entries = tabEntries(detail, reviewGroups(detail), "fix");
    expect(entries.get("cdiq-1")).toEqual({ row: "cdiq-1", section: "to-fix:questions" });
    expect(entries.get("gap-2")).toEqual({ row: "fix:gap-2", section: "to-fix:specificity" });
    expect(entries.has("em")).toBe(false);
  });

  it("gives each specificity gap its own row to open on CDI, with the documented codes and the MEAT rows open", () => {
    const detail = noteDetail([...ALL, MEAT]);
    const cdi = tabEntries(detail, reviewGroups(detail), "cdi");
    expect(cdi.get("gap-2")).toEqual({ row: "gap-2", section: "gap-2" });
    expect(cdi.get("gap-1")).toEqual({ row: "gap-1", section: "gap-1" });
    expect(cdi.get("dx:E11.65")).toEqual({ row: "dx:E11.65", section: null });
    expect(cdi.get("addon:96127")).toEqual({ row: "addon:96127", section: null });
    expect(cdi.has("mod:25")).toBe(false);
    expect(cdi.get("dx:E78.5")).toEqual({ row: "dx:E78.5", section: null });
    expect(cdi.get("hcc:18")).toEqual({ row: "hcc:18", section: "hcc" });
    expect(cdi.get("dx:I10")).toEqual({ row: "dx:I10", section: "supported" });
    expect(cdi.has("em")).toBe(false);
    expect(cdi.has("risk-1")).toBe(false);
  });

  it("opens the folded rows that need a decision", () => {
    expect([...decisionSections(groups)]).toEqual([]);
    const compliance = reviewGroups(noteDetail(ALL, { note: { lane: "compliance" } as never }));
    expect([...decisionSections(compliance)]).toEqual(["risk-1"]);
    const held = reviewGroups(noteDetail([{ ...QUERY, decide_again: true }, { ...SUSPECTED, decide_again: true }]));
    expect([...decisionSections(held)]).toEqual(["hcc", "to-fix:questions"]);
  });
});

describe("the tab row", () => {
  it("shows the CDI score, the audit score rounded and counts everything to fix", () => {
    const detail = noteDetail(ALL, READ);
    expect(tabCounts(detail, reviewGroups(detail))).toEqual({ overview: null, cdi: 92, audit: 94, fix: 1 });
  });

  it("shows Audit readiness as its own tab when the note has audit findings or checks, or when it is the one chosen", () => {
    const plain = noteDetail([LOWER]);
    expect(shownTabs(plain, reviewGroups(plain), "audit")).toEqual(["overview", "cdi", "audit"]);
    const full = noteDetail(ALL);
    expect(shownTabs(full, reviewGroups(full), "overview")).toEqual(["overview", "cdi", "audit", "fix"]);
  });

  it("shows To fix only when it has something for the provider, or when it is the one chosen", () => {
    const detail = noteDetail([LOWER]);
    expect(shownTabs(detail, reviewGroups(detail), "overview")).toEqual(["overview", "cdi"]);
    expect(shownTabs(detail, reviewGroups(detail), "fix")).toEqual(["overview", "cdi", "fix"]);
    const taught = noteDetail([LOWER, MEAT]);
    expect(shownTabs(taught, reviewGroups(taught), "overview")).toEqual(["overview", "cdi", "fix"]);
  });
});

describe("what needs a decision", () => {
  const returned = { ...QUERY, key: "cdiq-2", title: "Laterality of the fracture", decide_again: true };
  const detail = noteDetail([...ALL, returned], { note: { ...noteDetail([]).note, lane: "compliance" } });
  const groups = reviewGroups(detail);

  it("lists each item that holds approval and each code change still undecided, with the tab, the row and the section that hold it, in the order of the tabs", () => {
    expect(blockers(groups).map(({ key, row, place, tab, section }) => [key, row, place, tab, section])).toEqual([
      ["mod:25", "mod:25", "changes", "overview", null],
      ["em", "em", "changes", "overview", null],
      ["risk-1", "risk-1", "audit", "overview", "risk-1"],
      ["addon:96127", "addon:96127", "documented", "cdi", null],
      ["dx:E11.65", "dx:E11.65", "documented", "cdi", null],
      ["dx:R69", "billed-codes", "billed", "cdi", "billed"],
      ["cdiq-2", "cdiq-2", "questions", "fix", "to-fix:questions"],
    ]);
    expect(blockerCounts(blockers(groups))).toEqual({ overview: 3, cdi: 3, audit: 1, fix: 1 });
  });

  it("sends an unconfirmed billed code to Billed codes on CDI, the only place that clears it", () => {
    const [unconfirmed] = blockers(reviewGroups(noteDetail([UNCONFIRMED])));
    expect(unconfirmed).toEqual({ key: "dx:R69", row: "billed-codes", title: "Hypertension", place: "billed", tab: "cdi", section: "billed" });
  });

  it("lists a removal and a documented addition the coder has not decided, so neither is approved unseen by default", () => {
    const mismatch = noteDetail(MISMATCH);
    const items = blockers(reviewGroups(mismatch));
    expect(items.map(({ key, place, tab }) => [key, place, tab])).toEqual([
      ["em", "changes", "overview"],
      ["dx:E11.9", "changes", "overview"],
      ["dx:I10", "documented", "cdi"],
    ]);
    expect(tabItems(mismatch, reviewGroups(mismatch), "overview").map((item) => [item.value, item.attention])).toEqual([
      ["overview", "2 need a decision"],
      ["cdi", "1 needs a decision"],
    ]);
    const decided = noteDetail(MISMATCH.map((item) => ({ ...item, decided: true })));
    expect(blockers(reviewGroups(decided))).toEqual([]);
  });

  it("puts a dot on each tab that holds one, named by how many", () => {
    const items = tabItems(detail, groups, "overview");
    expect(items.map((item) => [item.value, item.attention])).toEqual([
      ["overview", "3 need a decision"],
      ["cdi", "3 need a decision"],
      ["audit", "1 needs a decision"],
      ["fix", "1 needs a decision"],
    ]);
    expect(items.find((item) => item.value === "fix")?.count).toBe(2);
  });

  it("colours the Overview and Audit readiness dots bad while a critical risk holds the note, as the header and the score say", () => {
    const items = tabItems(detail, groups, "overview");
    expect(items.map((item) => [item.value, item.attentionTone])).toEqual([
      ["overview", "bad"],
      ["cdi", "warn"],
      ["audit", "bad"],
      ["fix", "warn"],
    ]);
    expect(items.map((item) => item.short)).toEqual(["Overview", "CDI", "Audit", "To fix"]);
    const coder = noteDetail(ALL);
    expect(tabItems(coder, reviewGroups(coder), "overview").find((item) => item.value === "overview")?.attentionTone).toBe("warn");
  });

  it("lists nothing when every change is decided and no item holds approval", () => {
    expect(blockers(reviewGroups(noteDetail([{ ...LOWER, decided: true }, QUERY])))).toEqual([]);
  });

  it("lists nothing left undecided on a note already approved", () => {
    const approved = noteDetail([LOWER, NEW_DX], { note: { ...noteDetail([]).note, status: "approved" } });
    expect(blockers(reviewGroups(approved))).toEqual([]);
  });
});
