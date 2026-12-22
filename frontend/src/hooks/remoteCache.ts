import { withAbortSignal } from "@/lib/api/client";
import { getSession, keyOf, sameKey, subscribeSession } from "@/lib/session/store";

interface Entry {
  data: unknown;
  expires: number;
}

interface Flight {
  key: string;
  number: number;
  promise: Promise<unknown>;
  controller: AbortController;
  holders: number;
  settled: boolean;
}

export interface HeldRemote<T> {
  promise: Promise<T>;
  outdated: () => boolean;
  release: () => void;
}

export const PREFETCH_SECONDS = 60;
export const LOOKUP_SECONDS = 300;

const entries = new Map<string, Entry>();
const loading = new Map<string, Flight>();
const running = new Set<Flight>();
const watchers = new Map<string, Set<() => void>>();
const newest = new Map<string, number>();
let counter = 0;
let heldSince = 0;
let holder = keyOf(null);

subscribeSession(() => {
  const now = keyOf(getSession().user);
  if (sameKey(now, holder)) return;
  holder = now;
  entries.clear();
  loading.clear();
  heldSince = counter;
});

export function readRemote<T>(key: string, now = Date.now()): T | undefined {
  const entry = entries.get(key);
  if (!entry) return undefined;
  if (entry.expires <= now) {
    entries.delete(key);
    return undefined;
  }
  return entry.data as T;
}

export function watchRemote(key: string, listener: () => void): () => void {
  const listeners = watchers.get(key) ?? new Set<() => void>();
  listeners.add(listener);
  watchers.set(key, listeners);
  return () => {
    listeners.delete(listener);
    if (listeners.size === 0 && watchers.get(key) === listeners) watchers.delete(key);
  };
}

function tell(key: string): void {
  watchers.get(key)?.forEach((listener) => listener());
}

export function keepRemote<T>(key: string, data: T, seconds: number, now = Date.now()): void {
  entries.set(key, { data, expires: now + seconds * 1000 });
  tell(key);
}

export function markChanged(key: string): void {
  counter += 1;
  newest.set(key, counter);
}

export function writeRemote<T>(key: string, data: T): void {
  markChanged(key);
  const entry = entries.get(key);
  if (entry) entries.set(key, { ...entry, data });
  tell(key);
}

export function editRemote<T>(key: string, edit: (data: T) => T): void {
  markChanged(key);
  const entry = entries.get(key);
  if (entry) entries.set(key, { ...entry, data: edit(entry.data as T) });
  tell(key);
}

export function forgetRemote(key: string): void {
  markChanged(key);
  entries.delete(key);
  loading.delete(key);
}

function landed(flight: Flight, data: unknown, keepSeconds: number): void {
  if (flight.number <= heldSince || flight.number <= (newest.get(flight.key) ?? 0)) return;
  newest.set(flight.key, flight.number);
  if (keepSeconds > 0) keepRemote(flight.key, data, keepSeconds);
}

function startFlight<T>(key: string, load: () => Promise<T>, keepSeconds: number): Flight {
  counter += 1;
  const controller = new AbortController();
  const flight: Flight = { key, number: counter, promise: Promise.resolve(), controller, holders: 0, settled: false };
  flight.promise = withAbortSignal(controller.signal, load).then((data) => {
    landed(flight, data, keepSeconds);
    return data;
  });
  const settle = () => {
    flight.settled = true;
    running.delete(flight);
    if (loading.get(key) === flight) loading.delete(key);
  };
  flight.promise.then(settle, settle);
  running.add(flight);
  loading.set(key, flight);
  return flight;
}

function abandon(flight: Flight): void {
  if (flight.holders > 0 || flight.settled) return;
  if (loading.get(flight.key) === flight) loading.delete(flight.key);
  flight.controller.abort();
}

export function holdRemote<T>(key: string, load: () => Promise<T>, keepSeconds: number, join = true): HeldRemote<T> {
  const flight = (join ? loading.get(key) : undefined) ?? startFlight(key, load, keepSeconds);
  flight.holders += 1;
  let held = true;
  return {
    promise: flight.promise as Promise<T>,
    outdated: () => flight.number < (newest.get(key) ?? 0),
    release: () => {
      if (!held) return;
      held = false;
      flight.holders -= 1;
      if (flight.holders === 0) queueMicrotask(() => abandon(flight));
    },
  };
}

export function loadRemote<T>(key: string, load: () => Promise<T>, keepSeconds: number, join = true): Promise<T> {
  const held = holdRemote(key, load, keepSeconds, join);
  held.promise.then(held.release, held.release);
  return held.promise;
}

export function prefetchRemote<T>(key: string, load: () => Promise<T>, seconds = PREFETCH_SECONDS): void {
  if (readRemote(key) !== undefined || loading.has(key)) return;
  loadRemote(key, load, seconds).catch(() => undefined);
}

export function remoteMark(): number {
  return counter;
}

export function readingSince(mark: number): boolean {
  for (const flight of running) if (flight.number > mark) return true;
  return false;
}
