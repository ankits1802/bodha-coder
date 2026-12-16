import type { LaneReason, QueueQuery } from "@/lib/api/types";
import { isLevelGroup } from "@/lib/labels";

export type QueuePlace = Pick<QueueQuery, "group" | "provider_id" | "assigned" | "overdue" | "long_wait" | "sort" | "offset">;

const ON_VALUES = ["1", "true"];
const ON = "1";
const WAITING: LaneReason = "waiting_on_provider";

function isOn(value: string | null): boolean {
  return ON_VALUES.includes(value ?? "");
}

function offsetFrom(value: string | null): number | undefined {
  const parsed = Number(value ?? "0");
  return Number.isInteger(parsed) && parsed > 0 ? parsed : undefined;
}

export function placeFrom(params: Pick<URLSearchParams, "get">, reason: LaneReason | null | undefined): QueuePlace {
  const group = params.get("group");
  const assigned = params.get("assigned");
  return {
    group: isLevelGroup(group) ? group : undefined,
    provider_id: params.get("provider_id") || undefined,
    assigned: assigned === "me" || assigned === "none" ? assigned : undefined,
    overdue: isOn(params.get("overdue")) || undefined,
    long_wait: (reason === WAITING && isOn(params.get("long_wait"))) || undefined,
    sort: params.get("sort") === "impact" ? "impact" : undefined,
    offset: offsetFrom(params.get("offset")),
  };
}

export function placeParams(place: QueuePlace): Record<string, string | undefined> {
  return {
    group: place.group,
    provider_id: place.provider_id,
    assigned: place.assigned,
    overdue: place.overdue ? ON : undefined,
    long_wait: place.long_wait ? ON : undefined,
    sort: place.sort,
    offset: place.offset ? String(place.offset) : undefined,
  };
}

export function unpaged(place: QueuePlace): QueuePlace {
  return { ...place, offset: undefined };
}
