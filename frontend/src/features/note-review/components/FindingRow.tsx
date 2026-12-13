import type { ReactNode } from "react";
import { CodeList } from "@/components/shared/CodeList";
import { CodeChange } from "@/components/ui/CodeChange";
import { StatusDot } from "@/components/ui/StatusDot";
import type { Finding } from "@/lib/api/types";
import { formatMoneyChange } from "@/lib/format";
import { codeAfterLabel, findingStatus, quoteStatus, stringList, type QuoteCheck } from "../findings";
import { REVIEW_TEXT } from "../strings";
import { EmDetails } from "./EmDetails";
import { FindingEvidence } from "./FindingEvidence";
import { WhyPanel } from "./WhyPanel";

interface FindingRowProps {
  finding: Finding;
  decision?: ReactNode;
  quote?: QuoteCheck | null;
  current?: boolean;
  whyAbove?: boolean;
  children?: ReactNode;
}

export const CURRENT_ROW = "rounded-control bg-row-selected shadow-[inset_0_0_0_1.5px_var(--color-focus)]";

export function FindingRow({ finding, decision, quote = null, current = false, whyAbove = false, children }: FindingRowProps) {
  const status = findingStatus(finding);
  const quoted = quote ? quoteStatus(quote) : null;
  const options = stringList(finding.detail.options);
  const explained = whyAbove && finding.kind === "em";
  return (
    <li
      data-finding-key={finding.key}
      aria-current={current || undefined}
      className={`flex scroll-mt-16 scroll-mb-32 flex-col gap-3 border-t border-hairline px-4 py-4 transition-colors first:border-t-0 ${current ? CURRENT_ROW : ""}`}
    >
      <div className="flex flex-wrap items-start justify-between gap-2.5">
        <div className="flex min-w-0 flex-[1_1_17rem] flex-col gap-1.25">
          <span className="flex flex-wrap items-center gap-2">
            <CodeChange
              before={finding.code_before}
              after={codeAfterLabel(finding)}
              addedLabel={REVIEW_TEXT.addedCode}
              changedLabel={REVIEW_TEXT.changedCode}
            />
            <span className="font-medium">{finding.title}</span>
            <StatusDot tone={status.tone}>{status.label}</StatusDot>
            {quoted ? <StatusDot tone={quoted.tone}>{quoted.label}</StatusDot> : null}
            {finding.decide_again ? <StatusDot tone="warn">{REVIEW_TEXT.decideAgain}</StatusDot> : null}
            {finding.amount_change ? (
              <span className="text-footnote text-secondary tabular-nums">{REVIEW_TEXT.amountChange(formatMoneyChange(finding.amount_change))}</span>
            ) : null}
          </span>
          {finding.reasoning && !explained ? <span className="text-callout text-secondary">{finding.reasoning}</span> : null}
        </div>
        {decision}
      </div>
      <FindingEvidence finding={finding} />
      {finding.kind === "em" && !explained ? <EmDetails finding={finding} /> : null}
      {options.length > 0 ? (
        <span className="flex flex-wrap items-center gap-2 text-callout text-secondary">
          {REVIEW_TEXT.options}
          <CodeList codes={options} />
        </span>
      ) : null}
      {explained ? null : <WhyPanel finding={finding} />}
      {children}
    </li>
  );
}
