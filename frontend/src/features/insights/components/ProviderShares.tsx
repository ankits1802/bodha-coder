import { MonthShares, STANDING_TONES } from "@/components/shared/visit-patterns/VisitPatterns";
import { VISIT_PATTERN_TEXT } from "@/components/shared/visit-patterns/strings";
import { Disclosure } from "@/components/ui/Disclosure";
import { EmptyState } from "@/components/ui/EmptyState";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { StatusDot } from "@/components/ui/StatusDot";
import type { ProviderShare, ShareStanding, VisitLevelShares } from "@/lib/api/types";
import { formatPercent } from "@/lib/format";
import { VISIT_LEVELS_TEXT } from "../visitLevelText";

const words = VISIT_LEVELS_TEXT;
const BAR_FILLS: Record<ShareStanding, string> = {
  far_above: "bg-chart-bad",
  above: "bg-chart-warn",
  in_range: "bg-chart-bar",
  few: "bg-chart-muted",
  no_baseline: "bg-chart-muted",
};
const PERCENT = 100;

function ShareSummary({ row }: { row: ProviderShare }) {
  const width = `${Math.round((row.share ?? 0) * PERCENT)}%`;
  return (
    <span className="grid grid-cols-[minmax(0,1fr)_auto_3.5rem] items-center gap-x-4 gap-y-1 sm:grid-cols-[minmax(8rem,1.2fr)_6rem_minmax(6rem,2fr)_3.5rem_9rem]">
      <span className="truncate font-medium">{row.provider_name}</span>{" "}
      <span className="text-subhead text-secondary tabular-nums">{VISIT_PATTERN_TEXT.visits(row.visits)}</span>{" "}
      <span aria-hidden="true" className="hidden h-2 overflow-hidden rounded-full bg-fill sm:block">
        <span className={`block h-full rounded-full ${BAR_FILLS[row.standing]}`} style={{ width }} />
      </span>
      <span className="text-right font-semibold tabular-nums">{formatPercent(row.share)}</span>{" "}
      <span className="col-span-3 sm:col-span-1">
        <StatusDot tone={STANDING_TONES[row.standing]}>{VISIT_PATTERN_TEXT.standing[row.standing]}</StatusDot>
      </span>
    </span>
  );
}

export function ProviderShares({ shares, period }: { shares: VisitLevelShares; period: string }) {
  const practice = <span className="text-subhead text-secondary">{words.practice(formatPercent(shares.practice.share))}</span>;
  return (
    <Panel aria-label={words.shareTitle(shares.code, period)}>
      <PanelHeader title={words.shareTitle(shares.code, period)} actions={shares.practice.share === null ? null : practice} />
      <div className="flex flex-col px-4 pb-2">
        {shares.providers.length === 0 ? <EmptyState title={words.noShares} /> : null}
        {shares.providers.map((row) => (
          <Disclosure key={row.provider_id} heading="h3" title={<ShareSummary row={row} />}>
            <MonthShares months={row.months} />
          </Disclosure>
        ))}
      </div>
    </Panel>
  );
}
