"use client";

import { Panel, PanelHeader } from "@/components/ui/Panel";
import { RemoteView } from "@/components/ui/RemoteView";
import { Select } from "@/components/ui/Select";
import { useQueryParams } from "@/hooks/useQueryParams";
import { useRemote } from "@/hooks/useRemote";
import { getProviderMonth } from "@/lib/api/billing";
import { chosenMonth, monthLabel, recentMonths } from "../insightMath";
import { INSIGHTS_TEXT } from "../strings";
import { ProviderTable } from "./ProviderTable";

const REMOTE_TEXT = { loading: INSIGHTS_TEXT.providersLoading, empty: INSIGHTS_TEXT.noProviders, retry: INSIGHTS_TEXT.retry };

export function ProviderMonthPanel({ today }: { today: string }) {
  const params = useQueryParams();
  const months = recentMonths(today);
  const month = chosenMonth(params.get("month"), months);
  const report = useRemote(`provider-month:${month}`, () => getProviderMonth(month));
  const picker = (
    <Select
      variant="filter"
      label={INSIGHTS_TEXT.monthLabel}
      value={month}
      options={months.map((value) => ({ value, label: monthLabel(value) }))}
      onChange={(value) => params.update({ month: value === months[0] ? null : value })}
    />
  );
  return (
    <Panel aria-label={INSIGHTS_TEXT.providersTitle}>
      <PanelHeader title={INSIGHTS_TEXT.providersTitle} actions={picker} />
      <RemoteView state={report.state} text={REMOTE_TEXT} isEmpty={(data) => data.providers.length === 0} onRetry={report.reload}>
        {(data) => <ProviderTable providers={data.providers} month={monthLabel(data.month)} />}
      </RemoteView>
    </Panel>
  );
}
