"use client";

import { useEffect, useEffectEvent } from "react";

export const READING_POLL_MS = 5_000;

export function useWhileReading(reading: boolean, refresh: () => void): void {
  const tick = useEffectEvent(refresh);

  useEffect(() => {
    if (!reading) return;
    const timer = window.setInterval(() => tick(), READING_POLL_MS);
    return () => window.clearInterval(timer);
  }, [reading]);
}
