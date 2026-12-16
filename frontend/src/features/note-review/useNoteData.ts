"use client";

import { forgetNoteDetail } from "@/components/shared/noteDetail";
import { editRemote, forgetRemote, loadRemote, readRemote } from "@/hooks/remoteCache";
import { useRemote } from "@/hooks/useRemote";
import type { Lane, LaneReason, ProviderReason, QueuePage } from "@/lib/api/types";
import { getQueue } from "@/lib/api/work";
import { isLane, isLaneReason } from "@/lib/labels";
import { BATCH_PARAM, FOLDER_PARAM, FOLDERS_PARAM, PROJECT_PARAM } from "@/lib/paths";
import { placeFrom, placeParams, type QueuePlace } from "@/lib/queuePlace";
import { heldQueueSearch, searchTag, SEARCHED, SEARCHED_PARAM } from "@/lib/queueSearch";

export interface Step {
  id: string;
  offset: number;
}

export interface Neighbours {
  previous: Step | null;
  next: Step | null;
  index: number | null;
  total: number;
}

export interface ReviewScope {
  lane: Lane | null;
  reason: LaneReason | null;
  project: string | null;
  folders: string | null;
  folder: string | null;
  batch: string | null;
  place: QueuePlace;
  searched: boolean;
}

const NO_NEIGHBOURS: Neighbours = { previous: null, next: null, index: null, total: 0 };
const ORDER_SECONDS = 120;

const searchedText = (scope: ReviewScope): string => (scope.searched ? heldQueueSearch().text : "");
const orderKey = (scope: ReviewScope): string => `neighbours:${JSON.stringify(scopeQuery(scope))}${scope.searched ? searchTag(heldQueueSearch()) : ""}`;

export function parseScope(params: Pick<URLSearchParams, "get">): ReviewScope {
  const lane = params.get("lane");
  const reasonParam = params.get("reason");
  const reason = isLaneReason(reasonParam) ? reasonParam : null;
  return {
    lane: isLane(lane) ? lane : null,
    reason,
    project: params.get(PROJECT_PARAM) || null,
    folders: params.get(FOLDERS_PARAM) || null,
    folder: params.get(FOLDER_PARAM) || null,
    batch: params.get(BATCH_PARAM) || null,
    place: placeFrom(params, reason),
    searched: params.get(SEARCHED_PARAM) === SEARCHED,
  };
}

export function isScoped(scope: ReviewScope): boolean {
  return scope.lane !== null || scope.reason !== null;
}

export function scopeQuery(scope: ReviewScope): Record<string, string | null | undefined> {
  return {
    lane: scope.lane,
    reason: scope.reason,
    [PROJECT_PARAM]: scope.project,
    [FOLDERS_PARAM]: scope.folders,
    [FOLDER_PARAM]: scope.folder,
    [BATCH_PARAM]: scope.batch,
    ...placeParams(scope.place),
    [SEARCHED_PARAM]: scope.searched ? SEARCHED : null,
  };
}

export function offsetOf(scope: ReviewScope): number {
  return scope.place.offset ?? 0;
}

export function atOffset(scope: ReviewScope, offset: number): ReviewScope {
  return { ...scope, place: { ...scope.place, offset: offset || undefined } };
}

export function neighboursIn(page: QueuePage, noteId: string, scope: ReviewScope): Neighbours {
  const offset = offsetOf(scope);
  const ids = page.items.map((item) => item.id);
  const shown = offset + ids.length;
  const total = isScoped(scope) ? Math.max(page.total, shown) : shown;
  const at = ids.indexOf(noteId);
  const step = (id: string | undefined): Step | null => (id === undefined ? null : { id, offset });
  if (at < 0) return { previous: null, next: step(ids.find((id) => id !== noteId)), index: null, total };
  return { previous: step(ids[at - 1]), next: step(ids[at + 1]), index: offset + at + 1, total };
}

function besidePage(page: QueuePage, noteId: string, scope: ReviewScope): ReviewScope | null {
  const offset = offsetOf(scope);
  const at = page.items.findIndex((item) => item.id === noteId);
  if (at < 0) return null;
  if (at === page.items.length - 1 && offset + page.items.length < page.total) return atOffset(scope, offset + page.page_size);
  if (at === 0 && offset > 0) return atOffset(scope, Math.max(0, offset - page.page_size));
  return null;
}

function across(near: Neighbours, scope: ReviewScope, beside: ReviewScope | null, page: QueuePage | null): Neighbours {
  if (!beside || !page) return near;
  const offset = offsetOf(beside);
  const first = page.items.at(0);
  const last = page.items.at(-1);
  if (offset > offsetOf(scope)) return { ...near, next: near.next ?? (first ? { id: first.id, offset } : null) };
  return { ...near, previous: near.previous ?? (last ? { id: last.id, offset } : null) };
}

function loadOrder(scope: ReviewScope): Promise<QueuePage> {
  const query = {
    lane: scope.lane ?? undefined,
    reason: scope.reason ?? undefined,
    project_id: scope.project ?? undefined,
    folder: scope.folder ?? undefined,
    batch: scope.batch ?? undefined,
    ...scope.place,
  };
  return getQueue(query, searchedText(scope));
}

export function reviewOrder(scope: ReviewScope): Promise<QueuePage> {
  return loadRemote(orderKey(scope), () => loadOrder(scope), ORDER_SECONDS);
}

function keptOrder(scope: ReviewScope): Promise<QueuePage> {
  const kept = readRemote<QueuePage>(orderKey(scope));
  return kept ? Promise.resolve(kept) : reviewOrder(scope);
}

export async function nextStepAfter(noteId: string, scope: ReviewScope): Promise<Step | null> {
  const page = await keptOrder(scope);
  const near = neighboursIn(page, noteId, scope);
  const beside = besidePage(page, noteId, scope);
  if (near.next || !beside || offsetOf(beside) < offsetOf(scope)) return near.next;
  return across(near, scope, beside, await keptOrder(beside)).next;
}

export function useNeighbours(noteId: string, scope: ReviewScope): Neighbours {
  const remote = useRemote(orderKey(scope), () => loadOrder(scope), ORDER_SECONDS);
  const page = remote.state.status === "success" ? remote.state.data : null;
  const beside = page ? besidePage(page, noteId, scope) : null;
  const near = useRemote(beside ? orderKey(beside) : null, () => loadOrder(beside ?? scope), ORDER_SECONDS);
  if (!page) return NO_NEIGHBOURS;
  return across(neighboursIn(page, noteId, scope), scope, beside, near.state.status === "success" ? near.state.data : null);
}

function isProviderReason(reason: LaneReason | null, page: QueuePage): reason is ProviderReason {
  return reason !== null && Object.hasOwn(page.provider_reasons, reason);
}

function fewer<C extends { total: number }>(count: C): C {
  return { ...count, total: Math.max(0, count.total - 1) };
}

export function withoutNote(page: QueuePage, noteId: string, scope: ReviewScope): QueuePage {
  if (!page.items.some((item) => item.id === noteId)) return page;
  const items = page.items.filter((item) => item.id !== noteId);
  const { lane, reason } = scope;
  const lanes = lane ? { ...page.lanes, [lane]: fewer(page.lanes[lane]) } : page.lanes;
  const reasons = isProviderReason(reason, page) ? { ...page.provider_reasons, [reason]: fewer(page.provider_reasons[reason]) } : page.provider_reasons;
  return { ...page, items, total: Math.max(0, page.total - 1), lanes, provider_reasons: reasons };
}

export function leaveReviewOrder(noteId: string, scope: ReviewScope): void {
  editRemote<QueuePage>(orderKey(scope), (page) => withoutNote(page, noteId, scope));
  forgetNoteDetail(noteId);
}

export function forgetReviewOrder(scope: ReviewScope): void {
  forgetRemote(orderKey(scope));
}
