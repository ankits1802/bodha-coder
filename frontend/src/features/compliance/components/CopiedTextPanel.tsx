"use client";

import { MonthPicker, useChosenMonth } from "@/components/shared/month-picker/MonthPicker";
import { monthLabel } from "@/components/shared/month-picker/months";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { RemoteView } from "@/components/ui/RemoteView";
import { usePracticeToday } from "@/hooks/usePracticeToday";
import { useRemote } from "@/hooks/useRemote";
import { getCopiedText } from "@/lib/api/defensibility";
import { formatCount } from "@/lib/format";
import { COMPLIANCE_TEXT } from "../strings";
import { CopiedTextProviderItem } from "./CopiedTextProviderItem";

const words = COMPLIANCE_TEXT.copiedText;
const REMOTE_TEXT = { loading: words.loading, empty: words.empty, retry: words.retry };

export function CopiedTextPanel() {
  const chosen = useChosenMonth(usePracticeToday());
  const report = useRemote(`copied-text:${chosen.month}`, () => getCopiedText(chosen.month));
  const windowDays = report.state.status === "success" ? report.state.data.window_days : null;
  const actions = (
    <>
      {windowDays !== null ? <span className="text-subhead text-secondary">{words.window(formatCount(windowDays))}</span> : null}
      <MonthPicker {...chosen} />
    </>
  );
  return (
    <Panel aria-label={words.title}>
      <PanelHeader title={words.title} actions={actions} />
      <RemoteView state={report.state} text={REMOTE_TEXT} isEmpty={(data) => data.providers.length === 0} onRetry={report.reload}>
        {(data) => (
          <ul aria-label={words.label(monthLabel(data.month))} className="m-0 list-none divide-y divide-hairline p-0">
            {data.providers.map((row) => (
              <CopiedTextProviderItem key={row.provider_id} row={row} />
            ))}
          </ul>
        )}
      </RemoteView>
    </Panel>
  );
}
