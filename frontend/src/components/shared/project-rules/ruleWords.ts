import type { ProjectRule, RuleParams } from "@/lib/api/types";
import { RULE_TEXT } from "./strings";

const words = RULE_TEXT;

export type DescribedRule = Pick<ProjectRule, "kind" | "params">;

function inWords(names: readonly string[]): string {
  if (names.length <= 1) return names.join("");
  return `${names.slice(0, -1).join(", ")} or ${names.at(-1)}`;
}

export function ruleTitle(rule: DescribedRule): string {
  const { params } = rule;
  switch (rule.kind) {
    case "custom":
      return params.question ?? "";
    case "billed_code_in":
      return words.kinds.billed_code_in(inWords(params.codes ?? []));
    case "required_element_absent":
      return words.kinds.required_element_absent(params.element ? words.elements[params.element] : "");
    case "all_of":
      return words.kinds.all_of((params.rule_ids ?? []).length);
  }
}

export function ruleChips(rule: DescribedRule, others: readonly ProjectRule[]): string[] {
  const { params } = rule;
  switch (rule.kind) {
    case "custom":
      return params.codes && params.codes.length > 0 ? [words.chips.billed(params.codes.join(", "))] : [];
    case "billed_code_in":
      return [words.chips.billed((params.codes ?? []).join(", "))];
    case "required_element_absent":
      return params.element ? [words.chips.element, words.chips.absent(words.elements[params.element])] : [words.chips.element];
    case "all_of":
      return (params.rule_ids ?? []).flatMap((id) => others.filter((other) => other.id === id).map(ruleTitle));
  }
}

export function editable(rule: ProjectRule): boolean {
  return rule.kind !== "all_of";
}

const LINE_BREAKS: readonly string[] = ["\r\n", "\n", "\r", "\t"];

export function onOneLine(text: string): string {
  return LINE_BREAKS.reduce((line, mark) => line.replaceAll(mark, " "), text);
}

export function codeList(text: string): string[] {
  const listed = onOneLine(text).split(",").flatMap((piece) => piece.split(" "));
  return [...new Set(listed.map((code) => code.trim().toUpperCase()).filter((code) => code.length > 0))];
}

export function savedParams(rule: DescribedRule, params: RuleParams, codes: string): RuleParams {
  if (rule.kind === "billed_code_in") return { codes: codeList(codes) };
  if (rule.kind === "custom") return { question: params.question ?? "", codes: codeList(codes) };
  return params;
}
