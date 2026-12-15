import { listedWords } from "@/components/shared/fixListing";
import { Disclosure } from "@/components/ui/Disclosure";
import { StatusDot } from "@/components/ui/StatusDot";
import type { FixItem, NoteDetail } from "@/lib/api/types";
import { requiredLines } from "../auditView";
import { fixRowKey, fixSource, isLeftOut } from "../fixChoices";
import { markTone } from "../findings";
import { REVIEW_TEXT } from "../strings";
import { CheckList } from "./CheckList";
import { LeaveOut } from "./LeaveOut";
import { NoDetail } from "./NoDetail";
import { QuoteList } from "./QuoteButton";

const WORDS = REVIEW_TEXT.fix;
const REQUIRED_PREFIX = "required:";

interface FixRowProps {
  item: FixItem;
  detail: Pick<NoteDetail, "findings" | "analysis">;
  busy: boolean;
  onToggle: (() => void) | null;
}

function Required({ item, detail }: Pick<FixRowProps, "item" | "detail">) {
  const element = item.key.slice(REQUIRED_PREFIX.length);
  const line = requiredLines(detail.analysis?.audit).find((candidate) => candidate.label === element);
  return <CheckList label={REVIEW_TEXT.readiness.requiredTitle} lines={[line ?? { key: element, label: element, state: "fail", note: null }]} />;
}

function Reason({ item, detail }: Pick<FixRowProps, "item" | "detail">) {
  if (item.key.startsWith(REQUIRED_PREFIX)) return <Required item={item} detail={detail} />;
  const finding = detail.findings.find((candidate) => candidate.key === item.finding_key);
  const said = item.detail ? <p className="m-0 text-body text-label-soft">{item.detail}</p> : null;
  if (!finding) return said ?? <NoDetail />;
  const shownTitle = finding.title !== item.text && finding.title !== listedWords(item, item.text);
  return (
    <>
      {shownTitle ? <p className="m-0 font-medium">{finding.title}</p> : null}
      {said}
      {finding.reasoning && finding.reasoning !== item.detail ? <p className="m-0 text-body text-label-soft">{finding.reasoning}</p> : null}
      <QuoteList quotes={finding.evidence} tone={markTone(finding)} />
    </>
  );
}

function Title({ item, muted }: { item: FixItem; muted: boolean }) {
  return (
    <span className="flex flex-col gap-1">
      <span className={`font-medium ${muted ? "text-secondary" : "text-label"}`}>{listedWords(item, item.text)}</span>{" "}
      {item.detail ? (
        <span aria-hidden="true" className={`text-body ${muted ? "text-secondary" : "text-label-soft"}`}>
          {item.detail}
        </span>
      ) : null}
      <span className="text-subhead text-secondary">{WORDS.about[fixSource(item)]}</span>
    </span>
  );
}

export function FixRow({ item, detail, busy, onToggle }: FixRowProps) {
  const leftOut = isLeftOut(item);
  const action = item.asked ? (
    <StatusDot tone="neutral">{WORDS.asked}</StatusDot>
  ) : onToggle ? (
    <LeaveOut text={item.text} leftOut={leftOut} busy={busy} onToggle={onToggle} />
  ) : null;
  return (
    <li data-finding-key={fixRowKey(item)} className="scroll-mt-16 scroll-mb-32">
      <Disclosure title={<Title item={item} muted={leftOut || item.asked} />} actions={action} heading="h4">
        <Reason item={item} detail={detail} />
      </Disclosure>
    </li>
  );
}
