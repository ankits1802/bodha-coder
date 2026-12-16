"use client";

import { useRef, useState } from "react";
import { messageOf } from "@/lib/api/errors";

export type Outcome<R> = { ok: true; value: R } | { ok: false; error: string };

export interface Action<A extends unknown[], R> {
  run: (...args: A) => Promise<Outcome<R>>;
  pending: boolean;
  error: string | null;
  clearError: () => void;
}

export function useAction<A extends unknown[], R>(action: (...args: A) => Promise<R>): Action<A, R> {
  const running = useRef(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function execute(args: A): Promise<Outcome<R>> {
    running.current = true;
    setPending(true);
    setError(null);
    try {
      return { ok: true, value: await action(...args) };
    } catch (caught) {
      const message = messageOf(caught);
      setError(message);
      return { ok: false, error: message };
    } finally {
      running.current = false;
      setPending(false);
    }
  }

  function run(...args: A): Promise<Outcome<R>> {
    return running.current ? new Promise<Outcome<R>>(() => undefined) : execute(args);
  }

  return { run, pending, error, clearError: () => setError(null) };
}
