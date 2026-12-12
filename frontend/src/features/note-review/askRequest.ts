import type { AskBody, Channel, Finding, FixItem, WrittenQuestionInput } from "@/lib/api/types";
import { textValue } from "./findings";

export const MAX_WRITTEN = 10;

export interface QuestionDraft {
  include: boolean;
  text: string;
}

export interface WrittenDraft {
  id: string;
  text: string;
  quote?: string | null;
}

type WrittenItem = string | WrittenQuestionInput;

export function initialWritten(questions: Finding[], fixes: FixItem[]): WrittenDraft[] {
  if (fixes.length > 0) return fixes.map((item) => ({ id: `fix-${item.key}`, text: item.text }));
  return questions.length === 0 ? [{ id: "written-0", text: "" }] : [];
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
    written: written.map(writtenItem),
    channel: options.channel,
    hold: options.hold,
  };
}

function writtenItem(draft: WrittenDraft): WrittenItem {
  const text = draft.text.trim();
  const quote = draft.quote?.trim();
  return quote ? { text, quote } : text;
}

function writtenText(item: WrittenItem): string {
  return typeof item === "string" ? item : item.text;
}

export function quoteChoices(findings: Finding[]): string[] {
  return [...new Set(findings.flatMap((finding) => finding.evidence).map((quote) => quote.trim()).filter(Boolean))];
}

export function questionCount(body: AskBody): number {
  return (body.questions ?? []).length + (body.written ?? []).length;
}

export function isAskValid(body: AskBody): boolean {
  const texts = [...(body.questions ?? []).map((question) => question.text), ...(body.written ?? []).map(writtenText)];
  return texts.length > 0 && texts.every((text) => text !== "") && (body.written ?? []).length <= MAX_WRITTEN;
}
