"use client";

import { useProviderList } from "@/hooks/practiceLookups";
import type { QueueBatch } from "@/lib/api/types";
import type { QueueFilters } from "../useQueueFilters";
import { QueueToolbar, type QueueCounts } from "./QueueToolbar";

interface QueueFiltersBarProps {
  filters: QueueFilters;
  counts: QueueCounts | null;
  batches: QueueBatch[];
}

export function QueueFiltersBar({ filters, counts, batches }: QueueFiltersBarProps) {
  const providers = useProviderList();
  return <QueueToolbar filters={filters} counts={counts} batches={batches} providers={providers.state.status === "success" ? providers.state.data : []} />;
}
