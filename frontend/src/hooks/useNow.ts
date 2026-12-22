"use client";

import { useEffect, useState } from "react";

const REFRESH_AFTER_MS = 60_000;

function laterOf(shown: Date): Date {
  const now = new Date();
  return now.getTime() - shown.getTime() >= REFRESH_AFTER_MS ? now : shown;
}

export function useNow(): Date {
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState === "visible") setNow(laterOf);
    };
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("focus", refresh);
    return () => {
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("focus", refresh);
    };
  }, []);

  return now;
}
