"use client";

import type { ReactNode } from "react";
import { SHARED_TEXT } from "@/components/shared/strings";
import { Pager } from "@/components/ui/Pager";
import { RemoteView } from "@/components/ui/RemoteView";
import { QUEUE_TEXT } from "../strings";
import type { QueueFilters } from "../useQueueFilters";
import type { QueueSections } from "../useQueueSections";
import type { QueueSelection } from "../useQueueSelection";
import { QueueSectionList } from "./QueueSectionList";
import type { RowControls } from "./QueueRowView";
import { QueueTable } from "./QueueTable";
import type { QueueSectionActions } from "./SectionActions";

const REMOTE_TEXT = { loading: QUEUE_TEXT.loading, empty: QUEUE_TEXT.empty, retry: QUEUE_TEXT.retry };

interface QueueListProps {
  sections: QueueSections;
  filters: QueueFilters;
  selection: QueueSelection;
  controls: RowControls;
  actions: QueueSectionActions;
  emptyAction?: ReactNode;
}

export function QueueList({ sections, filters, selection, controls, actions, emptyAction }: QueueListProps) {
  const turnTo = (offset: number) => filters.update({ offset: offset ? String(offset) : null });
  return (
    <RemoteView panel state={sections.state} text={REMOTE_TEXT} isEmpty={(list) => list.length === 0} emptyAction={emptyAction} onRetry={sections.reload}>
      {(list) => (
        <QueueSectionList
          sections={list}
          openId={sections.openId}
          folded={sections.folded}
          rows={sections.rows}
          text={REMOTE_TEXT}
          actions={actions}
          onRetryRows={sections.reloadRows}
          footer={(data) => <Pager offset={filters.offset} pageSize={data.page_size} shown={data.items.length} total={data.total} text={SHARED_TEXT.pager} onOffset={turnTo} />}
        >
          {(data) => <QueueTable rows={data.items} grouped={filters.sort === "due"} selectedIds={selection.selectedIds} controls={controls} onSelectAll={selection.select} />}
        </QueueSectionList>
      )}
    </RemoteView>
  );
}
