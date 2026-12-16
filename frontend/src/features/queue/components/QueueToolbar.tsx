"use client";

import { LEVEL_GROUP_TONES } from "@/components/shared/levelGroups";
import { SegmentedControl, type Segment } from "@/components/ui/SegmentedControl";
import { Select } from "@/components/ui/Select";
import type { GroupCounts, LaneCounts, LevelGroup, Provider, ProviderReasonCounts, QueueBatch, QueueSort } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { LANE_VIEWS, LEVEL_GROUPS, LEVEL_GROUP_LABELS } from "@/lib/labels";
import { groupingChanges, laneChanges, laneChoice, type LaneChoice } from "../queueViews";
import { QUEUE_TEXT } from "../strings";
import { QUEUE_GROUPINGS, type QueueFilters, type QueueGrouping } from "../useQueueFilters";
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

const SORTS: QueueSort[] = ["due", "impact"];
type WaitChoice = keyof typeof QUEUE_TEXT.waits;
const WAIT_CHOICES: WaitChoice[] = ["any", "long"];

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
  const chosenBatch = batches.some((batch) => batch.id === filters.batchId) ? filters.batchId : "";
  return (
    <div className="flex flex-wrap items-center justify-between gap-2.5">
      <SegmentedControl<LaneChoice>
        label={QUEUE_TEXT.laneFilter}
        value={laneChoice(filters)}
        segments={laneSegments(counts)}
        onChange={(choice) => update(laneChanges(choice))}
      />
      <div className="flex flex-wrap items-center gap-2">
        <QueueSearch value={filters.search} onSearch={(search) => update({ search, offset: null })} />
        {filters.reason === "waiting_on_provider" ? (
          <Select<WaitChoice>
            variant="filter"
            label={QUEUE_TEXT.waitFilter}
            value={filters.longWait ? "long" : "any"}
            options={WAIT_CHOICES.map((choice) => ({ value: choice, label: QUEUE_TEXT.waits[choice] }))}
            onChange={(choice) => update({ long_wait: choice === "long" ? "1" : null, offset: null })}
          />
        ) : null}
        <Select<LevelGroup | "">
          variant="filter"
          label={QUEUE_TEXT.groupFilter}
          value={filters.group ?? ""}
          options={[
            { value: "", label: QUEUE_TEXT.allGroups },
            ...LEVEL_GROUPS.map((group) => ({
              value: group,
              label: counts ? QUEUE_TEXT.groupOption(LEVEL_GROUP_LABELS[group], formatCount(counts.groups[group].total)) : LEVEL_GROUP_LABELS[group],
              tone: LEVEL_GROUP_TONES[group],
            })),
          ]}
          onChange={(group) => update({ group: group || null, offset: null })}
        />
        <Select
          variant="filter"
          label={QUEUE_TEXT.provider}
          value={filters.providerId}
          options={[{ value: "", label: QUEUE_TEXT.allProviders }, ...providers.map((provider) => ({ value: provider.id, label: provider.name }))]}
          onChange={(providerId) => update({ provider_id: providerId, offset: null })}
        />
        <Select
          variant="filter"
          label={QUEUE_TEXT.assignedFilter}
          value={filters.assigned}
          options={[
            { value: "", label: QUEUE_TEXT.anyone },
            { value: "me", label: QUEUE_TEXT.mine },
            { value: "none", label: QUEUE_TEXT.unassigned },
          ]}
          onChange={(assigned) => update({ assigned, offset: null })}
        />
        <Select
          variant="filter"
          label={QUEUE_TEXT.batches.filter}
          value={chosenBatch}
          options={[{ value: "", label: QUEUE_TEXT.batches.every }, ...batches.map((batch) => ({ value: batch.id, label: batch.name }))]}
          onChange={(batch) => update({ batch: batch || null, offset: null })}
        />
        <Select<QueueGrouping>
          variant="filter"
          label={QUEUE_TEXT.groupBy}
          value={filters.grouping}
          options={QUEUE_GROUPINGS.map((grouping) => ({ value: grouping, label: QUEUE_TEXT.groupings[grouping] }))}
          onChange={(grouping) => update(groupingChanges(grouping))}
        />
        <Select<QueueSort>
          variant="filter"
          label={QUEUE_TEXT.sort}
          value={filters.sort}
          options={SORTS.map((sort) => ({ value: sort, label: QUEUE_TEXT.sorts[sort] }))}
          onChange={(sort) => update({ sort: sort === "impact" ? sort : null, offset: null })}
        />
      </div>
    </div>
  );
}
