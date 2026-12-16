import type { SessionKey } from "./store";

export const TABS_CHANNEL = "bodha-session";
const SESSION_LOCK = "bodha-session";

export type TabNews = { kind: "active"; at: number } | ({ kind: "session"; idle: boolean } & SessionKey);

export interface TabLink {
  tell: (news: TabNews) => void;
  hear: (listener: (news: TabNews) => void) => () => void;
}

const listeners = new Set<(news: TabNews) => void>();
let channel: BroadcastChannel | null = null;

function isNews(data: unknown): data is TabNews {
  if (typeof data !== "object" || data === null) return false;
  const kind = (data as { kind?: unknown }).kind;
  return kind === "active" || kind === "session";
}

function deliver(event: MessageEvent<unknown>): void {
  const news = event.data;
  if (!isNews(news)) return;
  for (const listener of [...listeners]) listener(news);
}

function tell(news: TabNews): void {
  if (typeof BroadcastChannel === "undefined") return;
  if (channel) {
    channel.postMessage(news);
    return;
  }
  const once = new BroadcastChannel(TABS_CHANNEL);
  once.postMessage(news);
  once.close();
}

function hear(listener: (news: TabNews) => void): () => void {
  if (typeof BroadcastChannel === "undefined") return () => undefined;
  listeners.add(listener);
  if (!channel) {
    channel = new BroadcastChannel(TABS_CHANNEL);
    channel.addEventListener("message", deliver);
  }
  return () => {
    listeners.delete(listener);
    if (listeners.size > 0 || !channel) return;
    channel.close();
    channel = null;
  };
}

export const otherTabs: TabLink = { tell, hear };

export async function oneTabAtATime<T>(work: () => Promise<T>): Promise<T> {
  const locks = typeof navigator === "undefined" ? undefined : navigator.locks;
  if (!locks) return work();
  return locks.request(SESSION_LOCK, work);
}
