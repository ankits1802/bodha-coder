import type { ExamSystem, ProjectRule } from "@/lib/api/types";
import { RULE_TEXT } from "./strings";

const words = RULE_TEXT;

function systemNames(systems: readonly ExamSystem[]): string[] {
  return systems.map((system) => words.systems[system]);
}

function inWords(names: readonly string[]): string {
  if (names.length <= 1) return names.join("");
  return `${names.slice(0, -1).join(", ")} or ${names.at(-1)}`;
}

export function ruleTitle(rule: ProjectRule): string {
  const { params } = rule;
  switch (rule.kind) {
    case "ros_minimal":
      return words.kinds.ros_minimal;
    case "exam_systems_below":
      return words.kinds.exam_systems_below(params.count ?? 0);
    case "exam_vitals_only":
      return words.kinds.exam_vitals_only(inWords(systemNames(params.systems ?? [])));
    case "billed_code_in":
      return words.kinds.billed_code_in(inWords(params.codes ?? []));
    case "required_element_absent":
      return words.kinds.required_element_absent(params.element ? words.elements[params.element] : "");
    case "all_of":
      return words.kinds.all_of((params.rule_ids ?? []).length);
  }
}

export function ruleChips(rule: ProjectRule, others: readonly ProjectRule[]): string[] {
  const { params } = rule;
  switch (rule.kind) {
    case "ros_minimal":
      return [words.chips.ros, words.chips.rosShort];
    case "exam_systems_below":
      return [words.chips.exam, words.chips.below(params.count ?? 0)];
    case "exam_vitals_only":
      return [words.chips.exam, ...systemNames(params.systems ?? []).map(words.chips.vitalsOnly)];
    case "billed_code_in":
      return [words.chips.billed((params.codes ?? []).join(", "))];
    case "required_element_absent":
      return params.element ? [words.chips.element, words.chips.absent(words.elements[params.element])] : [words.chips.element];
    case "all_of":
      return (params.rule_ids ?? []).flatMap((id) => others.filter((other) => other.id === id).map(ruleTitle));
  }
}

export function editable(rule: ProjectRule): boolean {
  return rule.kind !== "ros_minimal" && rule.kind !== "all_of";
}
