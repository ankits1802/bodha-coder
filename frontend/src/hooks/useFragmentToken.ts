"use client";

import { useEffect, useSyncExternalStore } from "react";
import { carriesToken, decodedFragment, hideFragment } from "@/lib/fragment";

interface Captured {
  path: string;
  token: string | null;
}

let captured: Captured | null = null;

function captureFragment(): Captured {
  captured = { path: window.location.pathname, token: decodedFragment() };
  return captured;
}

function readFragmentToken(): string | null {
  return captured?.path === window.location.pathname ? captured.token : captureFragment().token;
}

function subscribe(changed: () => void): () => void {
  function takeNewToken(): void {
    if (!carriesToken()) return;
    captureFragment();
    hideFragment();
    changed();
  }
  window.addEventListener("hashchange", takeNewToken);
  return () => window.removeEventListener("hashchange", takeNewToken);
}

function serverToken(): undefined {
  return undefined;
}

export function useFragmentToken(): string | null | undefined {
  const token = useSyncExternalStore(subscribe, readFragmentToken, serverToken);

  useEffect(() => hideFragment(), [token]);

  return token;
}
