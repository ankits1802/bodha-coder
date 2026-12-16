import { describe, expect, it } from "vitest";
import type { ProjectRule } from "@/lib/api/types";
import { editable, ruleChips, ruleTitle } from "../ruleWords";

function rule(id: string, kind: ProjectRule["kind"], params: ProjectRule["params"]): ProjectRule {
  return { id, kind, params, source: "Look for phone visits.", status: "approved", hits: 0, unchecked: 0, part_of: [], practice_rule_id: null };
}

const ROS = rule("ros", "ros_minimal", {});
const FEW = rule("few", "exam_systems_below", { count: 3 });
const HEART = rule("heart", "exam_vitals_only", { systems: ["cardiovascular", "respiratory"] });
const HIGH = rule("high", "billed_code_in", { codes: ["99309", "99310"] });
const SIGNATURE = rule("signature", "required_element_absent", { element: "signature" });
const PHONE = rule("phone", "all_of", { rule_ids: ["ros", "few", "high"] });
const ALL = [ROS, FEW, HEART, HIGH, SIGNATURE, PHONE];

describe("project rule words", () => {
  it.each([
    [ROS, "Review of systems names one system or none"],
    [FEW, "Exam covers fewer than 3 organ systems"],
    [HEART, "Cardiovascular or Respiratory exam is vital signs only"],
    [HIGH, "Billed 99309 or 99310"],
    [SIGNATURE, "Signature is missing"],
    [PHONE, "All of 3 rules"],
  ])("names %s.kind in words", (subject, title) => {
    expect(ruleTitle(subject)).toBe(title);
  });

  it("chips say what each rule reads, and a combined rule lists its parts", () => {
    expect(ruleChips(ROS, ALL)).toEqual(["Review of systems", "≤ 1 system"]);
    expect(ruleChips(FEW, ALL)).toEqual(["Physical examination", "Systems < 3"]);
    expect(ruleChips(HEART, ALL)).toEqual(["Physical examination", "Cardiovascular = vital signs only", "Respiratory = vital signs only"]);
    expect(ruleChips(HIGH, ALL)).toEqual(["Billed codes: 99309, 99310"]);
    expect(ruleChips(SIGNATURE, ALL)).toEqual(["Required element", "Signature absent"]);
    expect(ruleChips(PHONE, ALL)).toEqual(["Review of systems names one system or none", "Exam covers fewer than 3 organ systems", "Billed 99309 or 99310"]);
  });

  it("offers Edit only where a rule has settings", () => {
    expect(ALL.filter(editable).map((subject) => subject.id)).toEqual(["few", "heart", "high", "signature"]);
  });
});
