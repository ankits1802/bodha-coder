import { askableQuestions } from "@/components/shared/noteQuestions";
import type { NoteDetail } from "@/lib/api/types";
import { heldBack, initialDrafts } from "./askRequest";
import { includedFixes, noteFixes, prefilledFixes } from "./fixChoices";

export interface MessageLine {
  key: string;
  text: string;
  detail: string | null;
}

export interface ProviderMessage {
  lines: MessageLine[];
  waiting: number;
}

export function providerMessage(detail: Pick<NoteDetail, "findings" | "requests" | "fixes">): ProviderMessage {
  const questions = askableQuestions(detail.findings, detail.requests);
  const drafts = initialDrafts(questions);
  const fixes = noteFixes(detail);
  return {
    lines: [
      ...prefilledFixes(fixes).map((item) => ({ key: item.key, text: item.text, detail: item.provider_detail ?? null })),
      ...questions.map((finding) => ({ key: finding.key, text: drafts[finding.key]?.text ?? finding.title, detail: null })),
    ],
    waiting: heldBack(includedFixes(fixes)),
  };
}
