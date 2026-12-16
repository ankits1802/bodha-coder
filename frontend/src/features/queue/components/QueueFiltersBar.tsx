"use client";

import { useEffect } from "react";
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
  const listed = providers.state.status === "success" ? providers.state.data : null;
  const unknown = listed !== null && filters.providerId !== "" && !listed.some((provider) => provider.id === filters.providerId);
  const { update } = filters;

  useEffect(() => {
    if (unknown) update({ provider_id: null, offset: null });
  }, [unknown, update]);

  return <QueueToolbar filters={filters} counts={counts} batches={batches} providers={listed ?? []} />;
}
