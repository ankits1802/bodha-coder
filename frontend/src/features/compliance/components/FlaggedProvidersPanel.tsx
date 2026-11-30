"use client";

import { MonthPicker, useChosenMonth } from "@/components/shared/month-picker/MonthPicker";
import { monthLabel } from "@/components/shared/month-picker/months";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { RemoteView } from "@/components/ui/RemoteView";
import { usePracticeToday } from "@/hooks/usePracticeToday";
import { useRemote } from "@/hooks/useRemote";
import { getProviderMonth } from "@/lib/api/billing";
import { flaggedProviders } from "../flaggedProviders";
import { COMPLIANCE_TEXT } from "../strings";
import { FlaggedProviderItem } from "./FlaggedProviderItem";

const words = COMPLIANCE_TEXT.flaggedProviders;
const REMOTE_TEXT = { loading: words.loading, empty: words.empty, retry: words.retry };

export function FlaggedProvidersPanel() {
  const chosen = useChosenMonth(usePracticeToday());
  const report = useRemote(`provider-month:${chosen.month}`, () => getProviderMonth(chosen.month));
  return (
    <Panel aria-label={words.title}>
      <PanelHeader title={words.title} actions={<MonthPicker {...chosen} />} />
      <RemoteView state={report.state} text={REMOTE_TEXT} isEmpty={(data) => flaggedProviders(data.providers).length === 0} onRetry={report.reload}>
        {(data) => (
          <ul aria-label={words.label(monthLabel(data.month))} className="m-0 list-none divide-y divide-hairline p-0">
            {flaggedProviders(data.providers).map((row) => (
              <FlaggedProviderItem key={row.provider_id} row={row} month={data.month} />
            ))}
          </ul>
        )}
      </RemoteView>
    </Panel>
  );
}
