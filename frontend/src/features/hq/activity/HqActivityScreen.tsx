"use client";

import { useState } from "react";
import { SHARED_TEXT } from "@/components/shared/strings";
import { Button } from "@/components/ui/Button";
import { DownloadButton } from "@/components/ui/DownloadButton";
import { PageHeader } from "@/components/ui/PageHeader";
import { Pager, offsetFrom } from "@/components/ui/Pager";
import { Panel } from "@/components/ui/Panel";
import { RemoteView } from "@/components/ui/RemoteView";
import { useQueryParams } from "@/hooks/useQueryParams";
import { useAction } from "@/hooks/useAction";
import { useRemote } from "@/hooks/useRemote";
import type { DownloadedFile } from "@/lib/api/client";
import { getHqActivity, getHqPractices, verifyAuditLog } from "@/lib/api/hq";
import type { AuditVerification } from "@/lib/api/types";
import { HQ_TEXT } from "../strings";
import { ActivityFilters } from "./ActivityFilters";
import { ActivityTable } from "./ActivityTable";
import { everyEntry, type ActivityFilter } from "./activityExport";
import { activityCsv } from "./activityModel";
import { AuditCheck } from "./AuditCheck";
import { useActivitySearch } from "./useActivitySearch";

const words = HQ_TEXT.activity;

export function HqActivityScreen() {
  const query = useQueryParams();
  const filter: ActivityFilter = { practice_id: query.get("practice"), action: query.get("action"), search: query.get("q") };
  const offset = offsetFrom(query.get("offset"));
  const [search, setSearch] = useActivitySearch(filter.search ?? "", query.update);
  const activity = useRemote(`hq-activity:${filter.practice_id ?? ""}:${filter.action ?? ""}:${filter.search ?? ""}:${offset}`, () =>
    getHqActivity({ ...filter, offset }),
  );
  const practices = useRemote("hq-activity-practices", getHqPractices);
  const practiceList = practices.state.status === "success" ? practices.state.data : [];
  const names = new Map(practiceList.map((practice) => [practice.id, practice.name]));
  const page = activity.state.status === "success" ? activity.state.data : null;
  const verify = useAction(verifyAuditLog);
  const [check, setCheck] = useState<AuditVerification | null>(null);

  async function runCheck(): Promise<void> {
    const outcome = await verify.run();
    if (!outcome.ok) return;
    setCheck(outcome.value);
    activity.reload();
  }

  async function exportFile(): Promise<DownloadedFile> {
    const entries = await everyEntry(filter);
    return { blob: new Blob([activityCsv(entries, names)], { type: "text/csv" }), fileName: null };
  }

  return (
    <>
      <PageHeader
        title={words.title}
        actions={
          <>
            <Button pending={verify.pending} onClick={() => void runCheck()}>
              {words.verify}
            </Button>
            <DownloadButton label={words.export} fileName={words.fileName} download={exportFile} disabled={!page || page.total === 0} />
          </>
        }
      />
      <AuditCheck result={check} error={verify.error} />
      <ActivityFilters
        search={search}
        action={filter.action}
        practiceId={filter.practice_id}
        actions={page?.actions ?? []}
        practices={practiceList}
        onSearch={setSearch}
        onAction={(value) => query.update({ action: value, offset: null })}
        onPractice={(value) => query.update({ practice: value, offset: null })}
      />
      <Panel aria-label={words.tableLabel}>
        <RemoteView
          state={activity.state}
          text={{ loading: words.loading, empty: words.empty, retry: HQ_TEXT.retry }}
          isEmpty={(data) => data.items.length === 0}
          onRetry={activity.reload}
        >
          {(data) => <ActivityTable entries={data.items} names={names} />}
        </RemoteView>
      </Panel>
      {page ? (
        <Pager
          offset={page.offset}
          pageSize={page.page_size}
          shown={page.items.length}
          total={page.total}
          text={SHARED_TEXT.pager}
          onOffset={(next) => query.update({ offset: next > 0 ? String(next) : null })}
        />
      ) : null}
    </>
  );
}
