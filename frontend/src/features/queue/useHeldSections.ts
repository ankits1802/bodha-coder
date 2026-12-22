"use client";

import { useState } from "react";
import type { RemoteStatus } from "@/components/ui/RemoteView";
import type { QueuePage } from "@/lib/api/types";
import type { QueueSection } from "./queueSections";

export interface SectionsShown {
  state: RemoteStatus<QueueSection[]>;
  openId: string | null;
  rows: RemoteStatus<QueuePage>;
}

export interface HeldSections extends SectionsShown {
  stale: boolean;
  counts: QueuePage | null;
}

interface Settled {
  scope: string;
  list: QueueSection[];
  openId: string | null;
  page: QueuePage;
}

function settledOf(fresh: SectionsShown, scope: string): Settled | null {
  if (fresh.state.status !== "success" || fresh.rows.status !== "success") return null;
  return { scope, list: fresh.state.data, openId: fresh.openId, page: fresh.rows.data };
}

function sameSettled(first: Settled | null, second: Settled): boolean {
  return first !== null && first.scope === second.scope && first.list === second.list && first.openId === second.openId && first.page === second.page;
}

export function heldView(fresh: SectionsShown, held: Settled | null): HeldSections {
  if (fresh.rows.status === "success") return { ...fresh, stale: false, counts: fresh.rows.data };
  if (held === null) return { ...fresh, stale: false, counts: null };
  const rows = { status: "success", data: held.page } as const;
  if (fresh.state.status === "loading") return { state: { status: "success", data: held.list }, openId: held.openId, rows, stale: true, counts: held.page };
  if (fresh.rows.status === "loading" && fresh.openId === held.openId) return { ...fresh, rows, stale: true, counts: held.page };
  return { ...fresh, stale: false, counts: held.page };
}

export function useHeldSections(fresh: SectionsShown, scope: string): HeldSections {
  const [held, setHeld] = useState<Settled | null>(null);
  const settled = settledOf(fresh, scope);
  if (settled && !sameSettled(held, settled)) setHeld(settled);
  return heldView(fresh, held?.scope === scope ? held : null);
}
