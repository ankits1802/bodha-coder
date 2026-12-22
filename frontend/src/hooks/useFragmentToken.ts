"use client";

import { useEffect, useSyncExternalStore } from "react";

interface Captured {
  path: string;
  token: string | null;
}

let captured: Captured | null = null;

function decoded(raw: string): string | null {
  try {
    return decodeURIComponent(raw);
  } catch {
    return null;
  }
}

function captureFragment(): Captured {
  const raw = window.location.hash.slice(1);
  captured = { path: window.location.pathname, token: raw ? decoded(raw) : null };
  return captured;
}

function readFragmentToken(): string | null {
  return captured?.path === window.location.pathname ? captured.token : captureFragment().token;
}

function clearFragment(): void {
  if (!window.location.hash) return;
  window.history.replaceState(window.history.state, "", `${window.location.pathname}${window.location.search}`);
}

function namesAnElement(fragment: string): boolean {
  return document.getElementById(fragment) !== null;
}

function subscribe(changed: () => void): () => void {
  function takeNewToken(): void {
    const raw = window.location.hash.slice(1);
    if (!raw || namesAnElement(raw)) return;
    captureFragment();
    clearFragment();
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

  useEffect(clearFragment, [token]);

  return token;
}
