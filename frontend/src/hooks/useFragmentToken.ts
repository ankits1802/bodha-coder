"use client";

import { useEffect, useSyncExternalStore } from "react";
import { decodedFragment, hideFragment } from "@/lib/fragment";

interface Captured {
  path: string;
  token: string | null;
}

let captured: Captured | null = null;

function readFragmentToken(): string | null {
  const path = window.location.pathname;
  if (captured?.path !== path) captured = { path, token: decodedFragment() };
  return captured.token;
}

function subscribe(): () => void {
  return () => undefined;
}

function serverToken(): undefined {
  return undefined;
}

export function useFragmentToken(): string | null | undefined {
  const token = useSyncExternalStore(subscribe, readFragmentToken, serverToken);

  useEffect(() => hideFragment(), [token]);

  return token;
}
