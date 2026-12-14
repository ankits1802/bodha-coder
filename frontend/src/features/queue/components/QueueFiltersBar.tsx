"use client";

import { LOOKUP_SECONDS } from "@/hooks/remoteCache";
import { useRemote } from "@/hooks/useRemote";
import type { QueueBatch } from "@/lib/api/types";
import { getProviders } from "@/lib/api/uploads";
import type { QueueFilters } from "../useQueueFilters";
import { QueueToolbar, type QueueCounts } from "./QueueToolbar";

interface QueueFiltersBarProps {
  filters: QueueFilters;
  counts: QueueCounts | null;
  batches: QueueBatch[];
}

export function QueueFiltersBar({ filters, counts, batches }: QueueFiltersBarProps) {
  const providers = useRemote("queue-providers", getProviders, LOOKUP_SECONDS);
  return <QueueToolbar filters={filters} counts={counts} batches={batches} providers={providers.state.status === "success" ? providers.state.data : []} />;
}
