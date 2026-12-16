"use client";

import { useEffect, useEffectEvent } from "react";
import { readingSince, remoteMark } from "./remoteCache";

export const READING_POLL_MS = 5_000;

export function useWhileReading(reading: boolean, refresh: () => void): void {
  const tick = useEffectEvent(refresh);

  useEffect(() => {
    if (!reading) return;
    let mark = remoteMark();
    const poll = () => {
      if (document.hidden || readingSince(mark)) return;
      mark = remoteMark();
      tick();
    };
    const shown = () => {
      if (!document.hidden) poll();
    };
    const timer = window.setInterval(poll, READING_POLL_MS);
    document.addEventListener("visibilitychange", shown);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", shown);
    };
  }, [reading]);
}
