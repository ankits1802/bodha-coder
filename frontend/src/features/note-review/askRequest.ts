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
  fixKey?: string;
  detail?: string;
}

export interface AskDraft {
  drafts: Record<string, QuestionDraft>;
  written: WrittenDraft[];
}

type WrittenItem = string | WrittenQuestionInput;

export interface AskOptions {
  channel: Channel;
  hold: boolean;
  prefilled?: readonly FixItem[];
}

function fixDraft(item: FixItem): WrittenDraft {
  const draft = { id: `fix-${item.key}`, text: item.text, fixKey: item.key };
  return item.provider_detail ? { ...draft, detail: item.provider_detail } : draft;
}

export function askKey(noteId: string, questions: readonly Finding[], fixes: readonly FixItem[]): string {
  return JSON.stringify([noteId, questions.map((finding) => [finding.key, finding.title]), fixes.map((item) => [item.key, item.text])]);
}

export function initialWritten(questions: Finding[], fixes: readonly FixItem[]): WrittenDraft[] {
  if (fixes.length > 0) return fixes.slice(0, MAX_WRITTEN).map(fixDraft);
  return questions.length === 0 ? [{ id: "written-0", text: "" }] : [];
}

export function heldBack(fixes: readonly FixItem[]): number {
  return Math.max(0, fixes.length - MAX_WRITTEN);
}

export function initialDrafts(questions: Finding[]): Record<string, QuestionDraft> {
  return Object.fromEntries(
    questions.map((finding) => {
      const text = finding.kind === "diagnosis" ? (textValue(finding.reasoning) ?? finding.title) : finding.title;
      return [finding.key, { include: true, text }];
    }),
  );
}

export function askBody(questions: Finding[], drafts: Record<string, QuestionDraft>, written: WrittenDraft[], options: AskOptions): AskBody {
  const chosen = questions.filter((finding) => drafts[finding.key]?.include);
  const kept = new Set(written.flatMap((draft) => (draft.fixKey ? [draft.fixKey] : [])));
  const removed = (options.prefilled ?? []).slice(0, MAX_WRITTEN).filter((item) => !kept.has(item.key));
  return {
    questions: chosen.map((finding) => ({ key: finding.key, text: drafts[finding.key]?.text.trim() ?? "" })),
    written: written.map(writtenItem),
    ...(removed.length > 0 ? { left_out: removed.map((item) => item.key) } : {}),
    channel: options.channel,
    hold: options.hold,
  };
}

function writtenItem(draft: WrittenDraft): WrittenItem {
  const text = draft.text.trim();
  const quote = draft.quote?.trim();
  if (!quote && !draft.fixKey) return text;
  return { text, ...(quote ? { quote } : {}), ...(draft.fixKey ? { fix_key: draft.fixKey } : {}) };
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
