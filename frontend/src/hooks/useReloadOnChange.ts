"use client";

import { useEffect, useEffectEvent, useRef } from "react";

export function useReloadOnChange(value: unknown, reload: () => void): void {
  const seen = useRef(value);
  const run = useEffectEvent(reload);

  useEffect(() => {
    if (Object.is(seen.current, value)) return;
    seen.current = value;
    run();
  }, [value]);
}
