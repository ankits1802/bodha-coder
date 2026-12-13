import Link from "next/link";
import { LEVEL_GROUP_TONES } from "@/components/shared/levelGroups";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { StatusDot } from "@/components/ui/StatusDot";
import type { AuditProjectReview, RoundSummary } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { LEVEL_GROUP_LABELS } from "@/lib/labels";
import { projectQueuePath, type ProjectQueueView } from "@/lib/paths";
import { AUDIT_TEXT } from "../strings";

const words = AUDIT_TEXT.review;
const LANES = ["approve", "coder", "compliance"] as const;
const ROW_BASE = "flex items-center justify-between gap-4 border-t border-hairline px-4 py-2.5";
const ROW = `${ROW_BASE} hover:bg-row-hover`;

function EntryRow({ href, label, count }: { href?: string; label: string; count: number }) {
  const content = (
    <>
      <span className="font-medium">{label}</span>
      <span className="text-secondary tabular-nums">{formatCount(count)}</span>
    </>
  );
  return (
    <li>
      {href ? (
        <Link href={href} className={ROW}>
          {content}
        </Link>
      ) : (
        <span className={ROW_BASE}>{content}</span>
      )}
    </li>
  );
}

function roundText(round: RoundSummary): string {
  if (round.status === "approvable") return words.passed(round.notes);
  if (round.status) return words.round(round.checked, round.samples, round.notes);
  return words.waiting(round.waiting, round.percent);
}

function RoundRow({ projectId, round }: { projectId: string; round: RoundSummary }) {
  const view: ProjectQueueView = { group: round.level_group };
  return (
    <li>
      <Link href={projectQueuePath(projectId, view)} className={ROW}>
        <StatusDot tone={LEVEL_GROUP_TONES[round.level_group]}>{words.roundLabel(LEVEL_GROUP_LABELS[round.level_group])}</StatusDot>
        <span className="text-subhead text-secondary">{roundText(round)}</span>
      </Link>
    </li>
  );
}

export function ProjectReview({ review }: { review: AuditProjectReview }) {
  return (
    <Panel aria-label={words.title}>
      <PanelHeader title={words.title} />
      <ul aria-label={words.title} className="m-0 list-none p-0">
        {LANES.map((lane) => (
          <EntryRow key={lane} href={projectQueuePath(review.id, { lane })} label={words.lanes[lane]} count={review.lanes[lane].total} />
        ))}
        {review.rounds.map((round) => (
          <RoundRow key={round.level_group} projectId={review.id} round={round} />
        ))}
        {review.failed > 0 ? <EntryRow href={projectQueuePath(review.id)} label={words.failed} count={review.failed} /> : null}
        <EntryRow label={words.audited} count={review.audited} />
      </ul>
    </Panel>
  );
}
