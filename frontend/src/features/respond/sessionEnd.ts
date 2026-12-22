"use client";

import { useEffect, useEffectEvent } from "react";

export const CHECK_EVERY_MS = 30_000;
const MS_PER_SECOND = 1000;

export function tokenLifetimeMs(token: string): number | null {
  try {
    const payload = (token.split(".")[1] ?? "").replace(/-/g, "+").replace(/_/g, "/");
    const { iat, exp } = JSON.parse(atob(payload)) as { iat?: unknown; exp?: unknown };
    return typeof iat === "number" && typeof exp === "number" ? (exp - iat) * MS_PER_SECOND : null;
  } catch {
    return null;
  }
}

export function useSessionEnd(token: string, onEnd: () => void): void {
  const end = useEffectEvent(onEnd);

  useEffect(() => {
    const lifetime = tokenLifetimeMs(token);
    if (lifetime === null) return;
    const started = Date.now();
    const check = () => {
      if (Date.now() - started >= lifetime) end();
    };
    const timer = window.setInterval(check, CHECK_EVERY_MS);
    document.addEventListener("visibilitychange", check);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, [token]);
}
