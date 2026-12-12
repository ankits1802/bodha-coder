import { Disclosure } from "@/components/ui/Disclosure";
import { StatusDot } from "@/components/ui/StatusDot";
import type { FixItem, NoteDetail } from "@/lib/api/types";
import { requiredLines } from "../auditView";
import { fixRowKey, fixSource } from "../fixChoices";
import { markTone } from "../findings";
import { REVIEW_TEXT } from "../strings";
import { LeaveOut } from "./LeaveOut";
import { QuoteList } from "./QuoteButton";

const WORDS = REVIEW_TEXT.fix;
const REQUIRED_PREFIX = "required:";

interface FixRowProps {
  item: FixItem;
  detail: Pick<NoteDetail, "findings" | "analysis">;
  leftOut: boolean;
  onToggle: (() => void) | null;
}

function Reason({ item, detail }: Pick<FixRowProps, "item" | "detail">) {
  const finding = detail.findings.find((candidate) => candidate.key === item.finding_key);
  const element = item.key.startsWith(REQUIRED_PREFIX) ? item.key.slice(REQUIRED_PREFIX.length) : null;
  const required = element ? requiredLines(detail.analysis?.audit).find((line) => line.label === element) : undefined;
  const reasoning = finding?.reasoning || required?.note || null;
  return (
    <>
      {finding && finding.title !== item.text ? <p className="m-0 font-medium">{finding.title}</p> : null}
      {reasoning ? <p className="m-0 text-body text-label-soft">{reasoning}</p> : null}
      {finding ? <QuoteList quotes={finding.evidence} tone={markTone(finding)} /> : null}
    </>
  );
}

function Title({ item, muted }: { item: FixItem; muted: boolean }) {
  return (
    <span className="flex flex-col gap-1">
      <span className={`font-medium ${muted ? "text-secondary" : "text-label"}`}>{item.text}</span>{" "}
      <span className="text-subhead text-secondary">{WORDS.about[fixSource(item)]}</span>
    </span>
  );
}

export function FixRow({ item, detail, leftOut, onToggle }: FixRowProps) {
  const action = item.asked ? (
    <StatusDot tone="neutral">{WORDS.asked}</StatusDot>
  ) : onToggle ? (
    <LeaveOut text={item.text} leftOut={leftOut} onToggle={onToggle} />
  ) : null;
  return (
    <li data-finding-key={fixRowKey(item)} className="scroll-mt-16 scroll-mb-32">
      <Disclosure title={<Title item={item} muted={leftOut || item.asked} />} actions={action} heading="h4">
        <Reason item={item} detail={detail} />
      </Disclosure>
    </li>
  );
}
