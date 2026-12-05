import type { ReactNode } from "react";
import { noteStatus } from "@/components/shared/noteStatus";
import { Panel } from "@/components/ui/Panel";
import { StatusDot } from "@/components/ui/StatusDot";
import type { Finding, NoteDetail } from "@/lib/api/types";
import { FORMAT_WORDS } from "@/lib/format";
import { openQuestions } from "@/components/shared/noteQuestions";
import { auditRiskCount, codeChangeCount, highestAuditRisk, severityTone } from "../findings";
import { REVIEW_TEXT } from "../strings";
import { visitLevel } from "../visitLevel";
import { VisitLevelCard } from "./VisitLevelCard";

function Struck({ sentence, before, after }: { sentence: string; before: string; after: string }) {
  const at = sentence.indexOf(before);
  const next = sentence.indexOf(after, at + before.length);
  if (at < 0 || next < 0) return <>{sentence}</>;
  return (
    <>
      {sentence.slice(0, at)}
      <s className="font-medium text-tertiary decoration-2">{before}</s>
      {sentence.slice(at + before.length, next)}
      <span className="rounded-chip bg-chip px-1.5 tabular-nums">{after}</span>
      {sentence.slice(next + after.length)}
    </>
  );
}

function EmHeadline({ em }: { em: Finding }) {
  const { code_before: before, code_after: after } = em;
  if (em.action === "review") return <>{before ? REVIEW_TEXT.billedUnconfirmed(before) : em.title}</>;
  if (before && after && before !== after) return <Struck sentence={REVIEW_TEXT.billedSupported(before, after)} before={before} after={after} />;
  const code = after ?? before;
  return code ? <>{REVIEW_TEXT.billAs(code)}</> : null;
}

function Figure({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="-ml-px flex flex-col gap-0.5 border-l border-hairline px-5.5">
      <dt className="text-caption text-secondary">{label}</dt>
      <dd className="m-0 text-headline font-semibold tracking-headline tabular-nums">{value}</dd>
    </div>
  );
}

function AuditRisk({ detail }: { detail: NoteDetail }) {
  if (detail.analysis?.status !== "succeeded") return <>{FORMAT_WORDS.empty}</>;
  const highest = highestAuditRisk(detail.findings);
  if (!highest) return <>{REVIEW_TEXT.kv.none}</>;
  return <StatusDot tone={severityTone(highest)}>{REVIEW_TEXT.kv.risks(highest, auditRiskCount(detail.findings))}</StatusDot>;
}

export function SummaryPanel({ detail }: { detail: NoteDetail }) {
  const status = noteStatus(detail.note);
  const em = detail.findings.find((finding) => finding.kind === "em");
  const level = em ? visitLevel(em) : null;
  const score = detail.analysis?.cdi.overallCDIScore;
  const words = REVIEW_TEXT.kv;
  return (
    <Panel aria-label={REVIEW_TEXT.summaryLabel} className="flex flex-wrap items-center justify-between gap-4.5 px-5.5 py-5">
      <div className="flex min-w-0 flex-[999_1_28rem] flex-col gap-1.5">
        <StatusDot tone={status.tone}>{status.label}</StatusDot>
        {em ? (
          <h2 className="m-0 text-title font-semibold tracking-headline">
            <EmHeadline em={em} />
          </h2>
        ) : null}
        {em?.reasoning && !level ? <p className="m-0 max-w-170 text-secondary">{em.reasoning}</p> : null}
      </div>
      <dl className="m-0 flex flex-auto flex-wrap gap-y-3 overflow-hidden">
        <Figure label={words.changes} value={codeChangeCount(detail.findings)} />
        <Figure label={words.questions} value={openQuestions(detail.findings).length} />
        <Figure label={words.auditRisk} value={<AuditRisk detail={detail} />} />
        <Figure label={words.cdiScore} value={typeof score === "number" ? score : FORMAT_WORDS.empty} />
      </dl>
      {em && level ? (
        <div className="min-w-0 basis-full">
          <VisitLevelCard level={level} em={em} />
        </div>
      ) : null}
    </Panel>
  );
}
