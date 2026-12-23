import { screen } from "@testing-library/react";
import type { ProjectRule, ProjectRules } from "@/lib/api/types";
import type { SpeechRecognizer } from "../useDictation";

export const REQUEST = "Look for phone calls billed as visits. Note how long each call lasted.";
const CHECKED = { unchecked: 0, part_of: [], practice_rule_id: null, preset_rule: null };
export const HIGH: ProjectRule = { id: "rule-1", kind: "billed_code_in", params: { codes: ["99310"] }, source: "Look for phone calls billed as visits.", status: "proposed", hits: 0, ...CHECKED };
export const PROPOSED: ProjectRules = { rules: [HIGH], approved: 0, proposed: 1, pending: false };
export const APPROVED: ProjectRules = { rules: [{ ...HIGH, status: "approved", hits: 12 }], approved: 1, proposed: 0, pending: false };
export const SIGNATURE: ProjectRule = { ...HIGH, id: "rule-2", kind: "required_element_absent", params: { element: "signature" } };
export const COMBINED: ProjectRule = { ...HIGH, id: "rule-3", kind: "all_of", params: { rule_ids: ["rule-1", "rule-2"] } };
export const ROS_QUESTION = "Is the review of systems missing or not documented system by system?";
export const QUESTION: ProjectRule = { ...HIGH, id: "rule-4", kind: "custom", params: { question: ROS_QUESTION, codes: ["99310"] } };
export const NO_RULES: ProjectRules = { rules: [], approved: 0, proposed: 0, pending: false };

export const recognizers: SpeechRecognizer[] = [];

export class FakeRecognizer {
  continuous = false;
  interimResults = false;
  lang = "";
  onresult = null;
  onend = null;
  onerror = null;
  constructor() {
    recognizers.push(this as unknown as SpeechRecognizer);
  }
  start() {}
  stop() {}
}

export function allowSpeech(): void {
  recognizers.length = 0;
  (window as unknown as Record<string, unknown>).webkitSpeechRecognition = FakeRecognizer;
}

export function forgetSpeech(): void {
  delete (window as unknown as Record<string, unknown>).webkitSpeechRecognition;
}

export function rowOf(title: string): HTMLElement {
  const row = screen.getAllByText(title)[0]?.closest("li");
  if (!row) throw new Error(`no row for ${title}`);
  return row;
}
