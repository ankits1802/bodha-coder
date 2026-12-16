"use client";

import { monthLabel, recentMonths } from "@/components/shared/month-picker/months";
import { AreaGuard } from "@/components/shared/AreaGuard";
import { SeenOftenList } from "@/components/shared/visit-patterns/VisitPatterns";
import { EmptyState } from "@/components/ui/EmptyState";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { PageHeader } from "@/components/ui/PageHeader";
import { RemoteView } from "@/components/ui/RemoteView";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { Select } from "@/components/ui/Select";
import { usePracticeToday } from "@/hooks/usePracticeToday";
import { useQueryParams } from "@/hooks/useQueryParams";
import { useRemote } from "@/hooks/useRemote";
import { getVisitLevels } from "@/lib/api/audits";
import type { VisitLevelPeriod, VisitLevelShares } from "@/lib/api/types";
import { canReach } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { ProviderShares } from "./components/ProviderShares";
import { VISIT_LEVELS_TEXT } from "./strings";
import { chosenValue, quarterLabel, recentQuarters } from "./visitLevelPeriods";

const words = VISIT_LEVELS_TEXT;
const PERIODS: readonly VisitLevelPeriod[] = ["quarter", "month"];
const REMOTE_TEXT = { loading: words.loading, empty: words.empty, retry: words.retry };

function periodFrom(value: string | null): VisitLevelPeriod {
  return value === "month" ? "month" : "quarter";
}

function SeenOften({ shares, period }: { shares: VisitLevelShares; period: string }) {
  const threshold = <span className="text-subhead text-secondary">{words.threshold(shares.threshold)}</span>;
  return (
    <Panel aria-label={words.seenOftenTitle(period)}>
      <PanelHeader title={words.seenOftenTitle(period)} actions={threshold} />
      <div className="flex flex-col px-4 pb-2">
        {shares.seen_often.length === 0 ? <EmptyState title={words.noneSeenOften} /> : <SeenOftenList patients={shares.seen_often} withProvider heading="h3" />}
      </div>
    </Panel>
  );
}

function VisitLevels() {
  const params = useQueryParams();
  const today = usePracticeToday();
  const period = periodFrom(params.get("period"));
  const values = period === "quarter" ? recentQuarters(today) : recentMonths(today);
  const value = chosenValue(params.get("value"), values);
  const label = period === "quarter" ? quarterLabel(value) : monthLabel(value);
  const shares = useRemote(`visit-levels:${period}:${value}`, () => getVisitLevels(period, value));
  const controls = (
    <>
      <SegmentedControl label={words.periodLabel} value={period} segments={PERIODS.map((item) => ({ value: item, label: words.periods[item] }))} onChange={(next) => params.update({ period: next === "quarter" ? null : next, value: null })} />
      <Select variant="filter" label={words.chosenLabel[period]} value={value} options={values.map((item) => ({ value: item, label: period === "quarter" ? quarterLabel(item) : monthLabel(item) }))} onChange={(next) => params.update({ value: next === values[0] ? null : next })} />
    </>
  );
  return (
    <>
      <PageHeader title={words.title} actions={controls} />
      <RemoteView state={shares.state} text={REMOTE_TEXT} onRetry={shares.reload}>
        {(data) => (
          <>
            <ProviderShares shares={data} period={label} />
            <SeenOften shares={data} period={label} />
          </>
        )}
      </RemoteView>
    </>
  );
}

export function VisitLevelsScreen() {
  const { user } = useSession();
  return <AreaGuard area="visitLevels">{user && canReach(user, "visitLevels") ? <VisitLevels /> : null}</AreaGuard>;
}
