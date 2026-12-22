import { LEVEL_GROUP_TONES } from "@/components/shared/levelGroups";
import type { SelectOption } from "@/components/ui/Select";
import type { QueryChanges } from "@/hooks/useQueryParams";
import type { GroupCounts, Provider, QueueBatch, QueueSort } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { LEVEL_GROUPS, LEVEL_GROUP_LABELS } from "@/lib/labels";
import { groupingChanges } from "./queueViews";
import { QUEUE_TEXT } from "./strings";
import { QUEUE_GROUPINGS, groupingFrom, type QueueFilters } from "./useQueueFilters";

export interface FilterField {
  label: string;
  value: string;
  options: SelectOption[];
  changes: (value: string) => QueryChanges;
}

export interface FilterChoices {
  groups: GroupCounts | null;
  batches: QueueBatch[];
  providers: Provider[];
}

const SORTS: QueueSort[] = ["due", "impact"];
const LONG = "long";

export const CLEARED_FILTERS: QueryChanges = { group: null, provider_id: null, assigned: null, batch: null, long_wait: null, overdue: null, offset: null };

function waitField(filters: QueueFilters): FilterField {
  return {
    label: QUEUE_TEXT.waitFilter,
    value: filters.longWait ? LONG : "any",
    options: [
      { value: "any", label: QUEUE_TEXT.waits.any },
      { value: LONG, label: QUEUE_TEXT.waits.long },
    ],
    changes: (choice) => ({ long_wait: choice === LONG ? "1" : null, offset: null }),
  };
}

function groupField(filters: QueueFilters, groups: GroupCounts | null): FilterField {
  return {
    label: QUEUE_TEXT.groupFilter,
    value: filters.group ?? "",
    options: [
      { value: "", label: QUEUE_TEXT.allGroups },
      ...LEVEL_GROUPS.map((group) => ({
        value: group,
        label: groups ? QUEUE_TEXT.groupOption(LEVEL_GROUP_LABELS[group], formatCount(groups[group].total)) : LEVEL_GROUP_LABELS[group],
        tone: LEVEL_GROUP_TONES[group],
      })),
    ],
    changes: (group) => ({ group: group || null, offset: null }),
  };
}

function peopleFields(filters: QueueFilters, providers: Provider[]): FilterField[] {
  return [
    {
      label: QUEUE_TEXT.provider,
      value: filters.providerId,
      options: [{ value: "", label: QUEUE_TEXT.allProviders }, ...providers.map((provider) => ({ value: provider.id, label: provider.name }))],
      changes: (providerId) => ({ provider_id: providerId, offset: null }),
    },
    {
      label: QUEUE_TEXT.assignedFilter,
      value: filters.assigned,
      options: [
        { value: "", label: QUEUE_TEXT.anyone },
        { value: "me", label: QUEUE_TEXT.mine },
        { value: "none", label: QUEUE_TEXT.unassigned },
      ],
      changes: (assigned) => ({ assigned, offset: null }),
    },
  ];
}

function layoutFields(filters: QueueFilters, batches: QueueBatch[]): FilterField[] {
  return [
    {
      label: QUEUE_TEXT.batches.filter,
      value: batches.some((batch) => batch.id === filters.batchId) ? filters.batchId : "",
      options: [{ value: "", label: QUEUE_TEXT.batches.every }, ...batches.map((batch) => ({ value: batch.id, label: batch.name }))],
      changes: (batch) => ({ batch: batch || null, offset: null }),
    },
    {
      label: QUEUE_TEXT.groupBy,
      value: filters.grouping,
      options: QUEUE_GROUPINGS.map((grouping) => ({ value: grouping, label: QUEUE_TEXT.groupings[grouping] })),
      changes: (grouping) => groupingChanges(groupingFrom(grouping)),
    },
    {
      label: QUEUE_TEXT.sort,
      value: filters.sort,
      options: SORTS.map((sort) => ({ value: sort, label: QUEUE_TEXT.sorts[sort] })),
      changes: (sort) => ({ sort: sort === "impact" ? sort : null, offset: null }),
    },
  ];
}

export function queueFilterFields(filters: QueueFilters, { groups, batches, providers }: FilterChoices): FilterField[] {
  const wait = filters.reason === "waiting_on_provider" ? [waitField(filters)] : [];
  return [...wait, groupField(filters, groups), ...peopleFields(filters, providers), ...layoutFields(filters, batches)];
}

export function filtersOn(filters: QueueFilters): number {
  return [filters.group, filters.providerId, filters.assigned, filters.batchId, filters.longWait, filters.overdue].filter(Boolean).length;
}
