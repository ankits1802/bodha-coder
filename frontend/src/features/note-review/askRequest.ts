import type { AskBody, Channel, Finding } from "@/lib/api/types";
import { textValue } from "./findings";

export const MAX_WRITTEN = 5;

export interface QuestionDraft {
  include: boolean;
  text: string;
}

export interface WrittenDraft {
  id: string;
  text: string;
}

export function initialDrafts(questions: Finding[]): Record<string, QuestionDraft> {
  return Object.fromEntries(
    questions.map((finding) => {
      const text = finding.kind === "diagnosis" ? (textValue(finding.reasoning) ?? finding.title) : finding.title;
      return [finding.key, { include: true, text }];
    }),
  );
}

export function askBody(
  questions: Finding[],
  drafts: Record<string, QuestionDraft>,
  written: WrittenDraft[],
  options: { channel: Channel; hold: boolean },
): AskBody {
  const chosen = questions.filter((finding) => drafts[finding.key]?.include);
  return {
    questions: chosen.map((finding) => ({ key: finding.key, text: drafts[finding.key]?.text.trim() ?? "" })),
    written: written.map((draft) => draft.text.trim()),
    channel: options.channel,
    hold: options.hold,
  };
}

export function questionCount(body: AskBody): number {
  return (body.questions ?? []).length + (body.written ?? []).length;
}

export function isAskValid(body: AskBody): boolean {
  const texts = [...(body.questions ?? []).map((question) => question.text), ...(body.written ?? [])];
  return texts.length > 0 && texts.every((text) => text !== "");
}
