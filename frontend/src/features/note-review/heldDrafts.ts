import { useState } from "react";

const held = new Map<string, unknown>();

export interface HeldDraft<T> {
  value: T;
  change: (next: (current: T) => T) => void;
  clear: () => void;
}

function valueOf<T>(key: string, start: () => T): T {
  return held.has(key) ? (held.get(key) as T) : start();
}

export function useHeldDraft<T>(key: string, start: () => T): HeldDraft<T> {
  const [shown, setShown] = useState(() => ({ key, value: valueOf(key, start) }));
  const current = shown.key === key ? shown : { key, value: valueOf(key, start) };
  if (current !== shown) setShown(current);

  function change(next: (current: T) => T): void {
    const value = next(held.has(key) ? (held.get(key) as T) : current.value);
    held.set(key, value);
    setShown({ key, value });
  }

  function clear(): void {
    held.delete(key);
    setShown({ key, value: start() });
  }

  return { value: current.value, change, clear };
}
