import { otherTabs, type TabLink } from "./tabs";

export const ACTIVITY_EVENTS = ["pointerdown", "keydown", "wheel", "touchstart", "scroll"] as const;
export const WORKING_EVENT = "bodha:working";
export const SHARE_EVERY_MS = 10_000;

const LISTENED = [...ACTIVITY_EVENTS, WORKING_EVENT] as const;

type ActivityTarget = Pick<Window, "addEventListener" | "removeEventListener">;

export interface IdleTimerOptions {
  minutes: number;
  onIdle: () => void;
  target?: ActivityTarget;
  now?: () => number;
  tabs?: TabLink;
}

export function reportWorking(target: Pick<Window, "dispatchEvent"> = window): void {
  target.dispatchEvent(new Event(WORKING_EVENT));
}

export function startIdleTimer({ minutes, onIdle, target = window, now = Date.now, tabs = otherTabs }: IdleTimerOptions): () => void {
  const limit = minutes * 60_000;
  let lastActivity = now();
  let sharedAt = Number.NEGATIVE_INFINITY;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let stopped = false;
  let stopHearing: () => void = () => undefined;

  const stop = (): void => {
    stopped = true;
    clearTimeout(timer);
    stopHearing();
    for (const name of LISTENED) target.removeEventListener(name, onActivity);
  };

  const fire = (): void => {
    if (stopped) return;
    stop();
    onIdle();
  };

  const schedule = (): void => {
    clearTimeout(timer);
    timer = setTimeout(fire, Math.max(0, lastActivity + limit - now()));
  };

  const seen = (at: number): void => {
    if (stopped) return;
    if (now() - lastActivity >= limit) {
      fire();
      return;
    }
    lastActivity = Math.max(lastActivity, at);
    schedule();
  };

  const share = (at: number): void => {
    if (stopped || at - sharedAt < SHARE_EVERY_MS) return;
    sharedAt = at;
    tabs.tell({ kind: "active", at });
  };

  function onActivity(): void {
    const at = now();
    seen(at);
    share(at);
  }

  for (const name of LISTENED) target.addEventListener(name, onActivity, { passive: true });
  stopHearing = tabs.hear((news) => {
    if (news.kind === "active") seen(news.at + SHARE_EVERY_MS);
  });
  share(lastActivity);
  schedule();
  return stop;
}
