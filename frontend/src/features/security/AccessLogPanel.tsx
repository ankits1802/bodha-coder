"use client";

import { SHARED_TEXT } from "@/components/shared/strings";
import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Pager } from "@/components/ui/Pager";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { RemoteView } from "@/components/ui/RemoteView";
import { useAction } from "@/hooks/useAction";
import { usePracticeToday } from "@/hooks/usePracticeToday";
import { useRemote } from "@/hooks/useRemote";
import { exportAccessLog, getAccessLog } from "@/lib/api/practice";
import { saveFile } from "@/lib/download";
import { useAccessLogFilters } from "./accessLog";
import { AccessLogFilterBar } from "./AccessLogFilterBar";
import { AccessLogTable } from "./AccessLogTable";
import { SECURITY_TEXT } from "./strings";

const words = SECURITY_TEXT.log;

export function AccessLogPanel() {
  const today = usePracticeToday();
  const view = useAccessLogFilters(today);
  const { filters, offset } = view;
  const log = useRemote(view.key, () => getAccessLog(filters, offset));
  const download = useAction(exportAccessLog);
  const page = log.state.status === "success" ? log.state.data : null;

  async function exportCsv(): Promise<void> {
    const outcome = await download.run(filters);
    if (outcome.ok) saveFile(outcome.value.blob, outcome.value.fileName ?? words.fileName(filters.start, filters.end));
  }

  const exportButton = (
    <Button disabled={!page || page.total === 0} pending={download.pending} onClick={() => void exportCsv()}>
      {words.export}
    </Button>
  );

  return (
    <>
      <PageHeader title={words.title} actions={exportButton} />
      <Panel aria-label={words.title} className="pt-4">
        <AccessLogFilterBar
          filters={filters}
          today={today}
          people={page?.people ?? []}
          actions={page?.actions ?? []}
          onChange={view.change}
        />
        {download.error ? (
          <div className="px-4 pb-3">
            <InlineAlert tone="bad">{download.error}</InlineAlert>
          </div>
        ) : null}
        <RemoteView
          state={log.state}
          text={{ loading: words.loading, empty: words.empty, retry: words.retry }}
          isEmpty={(data) => data.items.length === 0 && data.offset === 0}
          onRetry={log.reload}
        >
          {(data) => (
            <>
              <AccessLogTable entries={data.items} />
              <div className="px-4 py-3 empty:hidden">
                <Pager
                  offset={data.offset}
                  pageSize={data.page_size}
                  shown={data.items.length}
                  total={data.total}
                  text={SHARED_TEXT.pager}
                  onOffset={view.turnTo}
                />
              </div>
            </>
          )}
        </RemoteView>
      </Panel>
    </>
  );
}
