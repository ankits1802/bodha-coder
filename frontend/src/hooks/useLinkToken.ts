"use client";

import { useSyncExternalStore } from "react";
import { ApiError } from "@/lib/api/errors";
import { decodedFragment, hideFragment } from "@/lib/fragment";

interface Held {
  path: string;
  token: string | null;
}

const KEY_PREFIX = "bodha:link:";
const LINK_GONE: readonly number[] = [401, 404];

let held: Held | null = null;

function storedToken(path: string): string | null {
  try {
    return window.sessionStorage.getItem(`${KEY_PREFIX}${path}`);
  } catch {
    return null;
  }
}

function storeToken(path: string, token: string | null): void {
  try {
    if (token) window.sessionStorage.setItem(`${KEY_PREFIX}${path}`, token);
    else window.sessionStorage.removeItem(`${KEY_PREFIX}${path}`);
  } catch {
    return;
  }
}

function readToken(): string | null {
  const path = window.location.pathname;
  if (window.location.hash.length > 1) held = { path, token: decodedFragment() };
  else if (held?.path !== path) held = { path, token: storedToken(path) };
  return held.token;
}

function takeFromAddress(): void {
  if (!window.location.hash) return;
  storeToken(window.location.pathname, readToken());
  hideFragment();
}

function subscribe(changed: () => void): () => void {
  const follow = () => {
    takeFromAddress();
    changed();
  };
  takeFromAddress();
  window.addEventListener("hashchange", follow);
  return () => window.removeEventListener("hashchange", follow);
}

function serverToken(): undefined {
  return undefined;
}

export function useLinkToken(): string | null | undefined {
  return useSyncExternalStore(subscribe, readToken, serverToken);
}

export function forgetLinkToken(): void {
  storeToken(window.location.pathname, null);
}

export async function forgettingRefusedLink<T>(answer: Promise<T>): Promise<T> {
  try {
    return await answer;
  } catch (error) {
    if (error instanceof ApiError && LINK_GONE.includes(error.status)) forgetLinkToken();
    throw error;
  }
}
