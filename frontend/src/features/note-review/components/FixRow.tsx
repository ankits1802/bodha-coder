import { StatusDot } from "@/components/ui/StatusDot";
import type { FixItem, NoteDetail } from "@/lib/api/types";
import { fixRowKey, fixSource, isLeftOut } from "../fixChoices";
import { fixFinding, fixWords } from "../fixWords";
import { markTone } from "../findings";
import { REVIEW_TEXT } from "../strings";
import { AskedWords, FixLine } from "./FixLine";
import { QuoteList } from "./QuoteButton";

const WORDS = REVIEW_TEXT.fix;

interface FixRowProps {
  item: FixItem;
  detail: Pick<NoteDetail, "findings" | "analysis">;
  busy: boolean;
  onToggle: (() => void) | null;
}

export function FixRow({ item, detail, busy, onToggle }: FixRowProps) {
  const leftOut = isLeftOut(item);
  const { title, why } = fixWords(item, detail);
  const finding = fixFinding(item, detail);
  const reasons = [item.detail, finding?.reasoning].filter((reason) => reason && reason !== item.provider_detail);
  return (
    <FixLine
      rowKey={fixRowKey(item)}
      title={title}
      why={why}
      kind={WORDS.kinds[fixSource(item)]}
      muted={leftOut || item.asked}
      check={{ included: !leftOut, busy, onToggle: item.asked ? null : onToggle }}
      actions={item.asked ? <StatusDot tone="neutral">{WORDS.asked}</StatusDot> : null}
    >
      <AskedWords text={item.text} detail={item.provider_detail} />
      {[...new Set(reasons)].map((reason) => (
        <p key={reason} className="m-0 text-body text-label-soft">
          {reason}
        </p>
      ))}
      {finding ? <QuoteList quotes={finding.evidence} tone={markTone(finding)} /> : null}
    </FixLine>
  );
}
