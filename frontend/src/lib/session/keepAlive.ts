import { ACTIVITY_EVENTS, WORKING_EVENT } from "./idle";

export const RENEW_EVERY_MS = 5 * 60_000;

const LISTENED = [...ACTIVITY_EVENTS, WORKING_EVENT] as const;

interface KeepAliveOptions {
  renew: () => Promise<unknown>;
  target?: Pick<Window, "addEventListener" | "removeEventListener">;
  now?: () => number;
}

export function startKeepAlive({ renew, target = window, now = Date.now }: KeepAliveOptions): () => void {
  let renewedAt = now();

  function onActivity(): void {
    if (now() - renewedAt < RENEW_EVERY_MS) return;
    renewedAt = now();
    renew().catch(() => undefined);
  }

  for (const name of LISTENED) target.addEventListener(name, onActivity, { passive: true });
  return () => {
    for (const name of LISTENED) target.removeEventListener(name, onActivity);
  };
}
