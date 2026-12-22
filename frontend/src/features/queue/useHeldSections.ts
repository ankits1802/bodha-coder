"use client";

import { useState } from "react";
import type { RemoteStatus } from "@/components/ui/RemoteView";
import type { QueuePage } from "@/lib/api/types";
import type { QueueSection } from "./queueSections";

export interface SectionsShown {
  source: unknown;
  state: RemoteStatus<QueueSection[]>;
  openId: string | null;
  rows: RemoteStatus<QueuePage>;
}

export interface HeldSections extends Omit<SectionsShown, "source"> {
  stale: boolean;
  counts: QueuePage | null;
}

interface Settled {
  scope: string;
  source: unknown;
  list: QueueSection[];
  openId: string | null;
  page: QueuePage;
}

function settledOf(fresh: SectionsShown, scope: string): Settled | null {
  if (fresh.state.status !== "success" || fresh.rows.status !== "success") return null;
  return { scope, source: fresh.source, list: fresh.state.data, openId: fresh.openId, page: fresh.rows.data };
}

function sameSettled(first: Settled | null, second: Settled): boolean {
  return first !== null && first.scope === second.scope && first.source === second.source && first.openId === second.openId && first.page === second.page;
}

export function heldView({ state, openId, rows: loaded }: SectionsShown, held: Settled | null): HeldSections {
  const fresh = { state, openId, rows: loaded };
  if (loaded.status === "success") return { ...fresh, stale: false, counts: loaded.data };
  if (held === null) return { ...fresh, stale: false, counts: null };
  const rows = { status: "success", data: held.page } as const;
  if (state.status === "loading") return { state: { status: "success", data: held.list }, openId: held.openId, rows, stale: true, counts: held.page };
  if (state.status === "success" && loaded.status === "loading" && openId === held.openId) return { ...fresh, rows, stale: true, counts: held.page };
  return { ...fresh, stale: false, counts: held.page };
}

export function useHeldSections(fresh: SectionsShown, scope: string): HeldSections {
  const [held, setHeld] = useState<Settled | null>(null);
  const settled = settledOf(fresh, scope);
  if (settled && !sameSettled(held, settled)) setHeld(settled);
  return heldView(fresh, held?.scope === scope ? held : null);
}
