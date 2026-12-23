import { describe, expect, it } from "vitest";
import type { ProjectRule } from "@/lib/api/types";
import { codeList, editable, ruleChips, ruleTitle, savedParams } from "../ruleWords";

function rule(id: string, kind: ProjectRule["kind"], params: ProjectRule["params"]): ProjectRule {
  return { id, kind, params, source: "Look for system wise ROS and physical exam", status: "approved", hits: 0, unchecked: 0, part_of: [], practice_rule_id: null, preset_rule: null };
}

const ROS_QUESTION = "Is the review of systems missing or not documented system by system?";
const THIN_QUESTION = "Does the physical exam cover fewer than four body systems?";
const ROS = rule("ros", "custom", { question: ROS_QUESTION, codes: [] });
const THIN = rule("thin", "custom", { question: THIN_QUESTION, codes: ["99214", "99215"] });
const HIGH = rule("high", "billed_code_in", { codes: ["99309", "99310"] });
const SIGNATURE = rule("signature", "required_element_absent", { element: "signature" });
const LEGACY = rule("legacy", "all_of", { rule_ids: ["signature", "high"] });
const ALL = [ROS, THIN, HIGH, SIGNATURE, LEGACY];

describe("project rule words", () => {
  it.each([
    [ROS, ROS_QUESTION],
    [THIN, THIN_QUESTION],
    [HIGH, "Billed 99309 or 99310"],
    [SIGNATURE, "Signature is missing"],
    [LEGACY, "All of 2 rules"],
  ])("names %s.kind in words", (subject, title) => {
    expect(ruleTitle(subject)).toBe(title);
  });

  it("chips name the billed codes a question is scoped to, and a combined rule lists its parts", () => {
    expect(ruleChips(ROS, ALL)).toEqual([]);
    expect(ruleChips(THIN, ALL)).toEqual(["Billed codes: 99214, 99215"]);
    expect(ruleChips(HIGH, ALL)).toEqual(["Billed codes: 99309, 99310"]);
    expect(ruleChips(SIGNATURE, ALL)).toEqual(["Required element", "Signature absent"]);
    expect(ruleChips(LEGACY, ALL)).toEqual(["Signature is missing", "Billed 99309 or 99310"]);
  });

  it("offers Edit on every rule but a combined one", () => {
    expect(ALL.filter(editable).map((subject) => subject.id)).toEqual(["ros", "thin", "high", "signature"]);
  });

  it("reads billed codes split by commas or spaces, upper-cased and once each", () => {
    expect(codeList(" 99214, 99215 g0438,99214 ")).toEqual(["99214", "99215", "G0438"]);
    expect(codeList("99213\n99214\t99215\r\n99216")).toEqual(["99213", "99214", "99215", "99216"]);
    expect(codeList("")).toEqual([]);
  });

  it("saves a question with its codes, and billed codes alone for a billed rule", () => {
    expect(savedParams(THIN, { question: THIN_QUESTION }, "99213")).toEqual({ question: THIN_QUESTION, codes: ["99213"] });
    expect(savedParams(ROS, { question: ROS_QUESTION }, "")).toEqual({ question: ROS_QUESTION, codes: [] });
    expect(savedParams(HIGH, {}, "99310")).toEqual({ codes: ["99310"] });
    expect(savedParams(SIGNATURE, { element: "plan" }, "")).toEqual({ element: "plan" });
  });
});
