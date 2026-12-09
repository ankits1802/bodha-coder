import type { MissingKind } from "@/lib/api/types";
import { RESPOND_TEXT } from "./strings";

const WORDS = RESPOND_TEXT.missing;

export function missingLines(group: MissingKind): string[] {
  if (group.kind === "visit_level") {
    const lines = group.elements.map((element) => WORDS.elements[element]);
    return group.count > group.elements.length ? [...lines, WORDS.levelSupport] : lines;
  }
  if (group.kind === "medical_necessity") return [WORDS.conditions(group.count)];
  if (group.kind === "diagnosis") return [WORDS.diagnoses(group.count)];
  return [WORDS.questions(group.count)];
}
