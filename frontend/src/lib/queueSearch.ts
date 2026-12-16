import { useSyncExternalStore } from "react";
import { getSession, keyOf, sameKey, subscribeSession } from "@/lib/session/store";

export interface QueueSearch {
  text: string;
  stamp: number;
}

export const SEARCHED_PARAM = "searched";
export const SEARCHED = "1";

const NOTHING: QueueSearch = { text: "", stamp: 0 };
const listeners = new Set<() => void>();
let held: QueueSearch = NOTHING;
let holder = keyOf(getSession().user);

function tell(): void {
  listeners.forEach((listener) => listener());
}

subscribeSession(() => {
  const now = keyOf(getSession().user);
  if (sameKey(now, holder)) return;
  holder = now;
  if (held.text === "") return;
  held = { text: "", stamp: held.stamp + 1 };
  tell();
});

export function heldQueueSearch(): QueueSearch {
  return held;
}

export function holdQueueSearch(text: string): void {
  const wanted = text.trim();
  if (wanted === held.text) return;
  held = { text: wanted, stamp: held.stamp + 1 };
  tell();
}

export function searchTag(search: QueueSearch): string {
  return search.text ? `:searched-${search.stamp}` : "";
}

function listen(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function useQueueSearch(): QueueSearch {
  return useSyncExternalStore(listen, heldQueueSearch, () => NOTHING);
}
