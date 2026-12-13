import type { AddendumAnswer, AddendumQuestion, DraftBody, ProviderRequest, SignItemBody } from "@/lib/api/types";

export const OTHER_ANSWER = "Other";
export const NOT_APPLICABLE = "Doesn't apply";
const OPEN_OPTIONS: readonly string[] = [OTHER_ANSWER, NOT_APPLICABLE];

export interface AnswerDraft {
  choice: string | null;
  comment: string;
}

export type Drafts = Record<string, AnswerDraft>;

export interface RequestDraft {
  answers: Drafts;
  wording: string | null;
}

export type RequestDrafts = Record<string, RequestDraft>;

export const EMPTY_DRAFT: AnswerDraft = { choice: null, comment: "" };

export function draftFor(drafts: Drafts, key: string): AnswerDraft {
  return drafts[key] ?? EMPTY_DRAFT;
}

export function isOpenQuestion(question: AddendumQuestion): boolean {
  return question.options.includes(OTHER_ANSWER) && question.options.every((option) => OPEN_OPTIONS.includes(option));
}

export function offersNotApplicable(question: AddendumQuestion): boolean {
  return question.options.includes(NOT_APPLICABLE);
}

export function isNotApplicable(draft: AnswerDraft): boolean {
  return draft.choice === NOT_APPLICABLE;
}

export function openAnswer(comment: string, draft: AnswerDraft = EMPTY_DRAFT): AnswerDraft {
  if (isNotApplicable(draft)) return { choice: NOT_APPLICABLE, comment };
  return { choice: comment.trim() ? OTHER_ANSWER : null, comment };
}

export function markedNotApplicable(draft: AnswerDraft, marked: boolean): AnswerDraft {
  return marked ? { choice: NOT_APPLICABLE, comment: draft.comment } : openAnswer(draft.comment);
}

export function addsNothing(questions: AddendumQuestion[], drafts: Drafts): boolean {
  return questions.length > 0 && questions.every((question) => isNotApplicable(draftFor(drafts, question.key)));
}

export function needsComment(draft: AnswerDraft): boolean {
  return draft.choice === OTHER_ANSWER && draft.comment.trim() === "";
}

export function isAnswered(draft: AnswerDraft): boolean {
  return draft.choice !== null && !needsComment(draft);
}

export function isComplete(questions: AddendumQuestion[], drafts: Drafts): boolean {
  return questions.length > 0 && questions.every((question) => isAnswered(draftFor(drafts, question.key)));
}

export function isSignable(request: ProviderRequest): boolean {
  return request.status === "sent" && request.purpose === "questions";
}

export function storedDraft(request: ProviderRequest): RequestDraft {
  const answers: Drafts = {};
  for (const answer of request.draft?.answers ?? []) {
    answers[answer.key] = { choice: answer.choice === "" ? null : answer.choice, comment: answer.comment ?? "" };
  }
  return { answers, wording: request.draft?.wording ?? null };
}

export function storedDrafts(requests: ProviderRequest[]): RequestDrafts {
  return Object.fromEntries(requests.filter(isSignable).map((request) => [request.id, storedDraft(request)]));
}

export function toAnswers(questions: AddendumQuestion[], drafts: Drafts): AddendumAnswer[] {
  return questions.map((question) => {
    const draft = draftFor(drafts, question.key);
    const comment = draft.comment.trim();
    return { key: question.key, choice: draft.choice ?? "", comment: comment || null };
  });
}

export function draftBody(questions: AddendumQuestion[], draft: RequestDraft): Required<DraftBody> {
  return { answers: toAnswers(questions, draft.answers), wording: draft.wording?.trim() || null };
}

export function signItems(requests: ProviderRequest[], drafts: RequestDrafts): SignItemBody[] {
  return requests.map((request) => {
    const draft = drafts[request.id] ?? { answers: {}, wording: null };
    return { request_id: request.id, ...draftBody(request.questions, draft) };
  });
}

export function previewBody(preview: string | null): string {
  if (!preview) return "";
  return preview.split("\n").slice(1).join("\n");
}

export function previewHeader(preview: string | null): string {
  return preview?.split("\n")[0] ?? "";
}
