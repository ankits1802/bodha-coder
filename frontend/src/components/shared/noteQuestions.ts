import type { AddendumRequestView, Finding, FindingKind } from "@/lib/api/types";

const QUESTION_KINDS: readonly FindingKind[] = ["cdi_query", "diagnosis"];

export function openQuestions(findings: Finding[]): Finding[] {
  return findings.filter((item) => QUESTION_KINDS.includes(item.kind) && item.action === "ask" && item.choice === "ask");
}

export function askableQuestions(findings: Finding[], requests: AddendumRequestView[]): Finding[] {
  const sent = new Set(requests.filter((request) => request.status === "sent").flatMap((request) => request.questions.map((question) => question.key)));
  return openQuestions(findings).filter((item) => !sent.has(item.key));
}
