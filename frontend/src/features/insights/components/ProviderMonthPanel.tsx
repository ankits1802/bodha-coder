"use client";

import { MonthPicker, useChosenMonth } from "@/components/shared/month-picker/MonthPicker";
import { monthLabel } from "@/components/shared/month-picker/months";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { RemoteView } from "@/components/ui/RemoteView";
import { useRemote } from "@/hooks/useRemote";
import { getProviderMonth } from "@/lib/api/billing";
import { INSIGHTS_TEXT } from "../strings";
import { ProviderTable } from "./ProviderTable";

const REMOTE_TEXT = { loading: INSIGHTS_TEXT.providersLoading, empty: INSIGHTS_TEXT.noProviders, retry: INSIGHTS_TEXT.retry };

export function ProviderMonthPanel({ today }: { today: string }) {
  const chosen = useChosenMonth(today);
  const report = useRemote(`provider-month:${chosen.month}`, () => getProviderMonth(chosen.month));
  return (
    <Panel aria-label={INSIGHTS_TEXT.providersTitle}>
      <PanelHeader title={INSIGHTS_TEXT.providersTitle} actions={<MonthPicker {...chosen} />} />
      <RemoteView state={report.state} text={REMOTE_TEXT} isEmpty={(data) => data.providers.length === 0} onRetry={report.reload}>
        {(data) => <ProviderTable providers={data.providers} month={monthLabel(data.month)} />}
      </RemoteView>
    </Panel>
  );
}
