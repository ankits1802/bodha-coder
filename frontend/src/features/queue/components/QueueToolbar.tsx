"use client";

import { SegmentedControl, type Segment } from "@/components/ui/SegmentedControl";
import { Select } from "@/components/ui/Select";
import type { GroupCounts, LaneCounts, Provider, ProviderReasonCounts, QueueBatch } from "@/lib/api/types";
import { LANE_VIEWS } from "@/lib/labels";
import { filtersOn, queueFilterFields } from "../queueFilterFields";
import { laneChanges, laneChoice, type LaneChoice } from "../queueViews";
import { QUEUE_TEXT } from "../strings";
import type { QueueFilters } from "../useQueueFilters";
import { QueueFilterSheet } from "./QueueFilterSheet";
import { QueueSearch } from "./QueueSearch";

export interface QueueCounts {
  lanes: LaneCounts;
  provider_reasons: ProviderReasonCounts;
  groups: GroupCounts;
  all_total: number;
}

interface QueueToolbarProps {
  filters: QueueFilters;
  counts: QueueCounts | null;
  batches: QueueBatch[];
  providers: Provider[];
}

function laneSegments(counts: QueueCounts | null): Segment<LaneChoice>[] {
  return [
    { value: "all", label: QUEUE_TEXT.all, count: counts?.all_total },
    ...LANE_VIEWS.map((view) => ({
      value: view.key,
      label: view.label,
      count: view.reason ? counts?.provider_reasons[view.reason].total : counts?.lanes[view.lane].total,
    })),
  ];
}

export function QueueToolbar({ filters, counts, batches, providers }: QueueToolbarProps) {
  const update = filters.update;
  const fields = queueFilterFields(filters, { groups: counts?.groups ?? null, batches, providers });
  return (
    <div className="flex flex-wrap items-center justify-between gap-2.5">
      <SegmentedControl<LaneChoice>
        label={QUEUE_TEXT.laneFilter}
        value={laneChoice(filters)}
        segments={laneSegments(counts)}
        onChange={(choice) => update(laneChanges(choice))}
      />
      <div className="flex flex-wrap items-center gap-2 max-sm:w-full max-sm:flex-nowrap">
        <QueueSearch value={filters.search} onSearch={filters.find} />
        <QueueFilterSheet fields={fields} on={filtersOn(filters)} onChange={update} />
        <div className="flex flex-wrap items-center gap-2 max-sm:hidden">
          {fields.map((field) => (
            <Select key={field.label} variant="filter" label={field.label} value={field.value} options={field.options} onChange={(value) => update(field.changes(value))} />
          ))}
        </div>
      </div>
    </div>
  );
}
