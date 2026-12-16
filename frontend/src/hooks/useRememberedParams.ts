"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";
import { useSession } from "@/lib/session/useSession";

const NONE: readonly string[] = [];

export function rememberedParams(search: URLSearchParams, keys: readonly string[]): string {
  const kept = new URLSearchParams();
  for (const key of keys) {
    const value = search.get(key);
    if (value) kept.set(key, value);
  }
  return kept.toString();
}

export function withLasting(search: URLSearchParams, saved: string | null, lasting: readonly string[]): string | null {
  const remembered = new URLSearchParams(saved ?? "");
  const restored = new URLSearchParams(search);
  for (const key of lasting) {
    const value = remembered.get(key);
    if (value && !search.has(key)) restored.set(key, value);
  }
  const text = restored.toString();
  return text === search.toString() ? null : text;
}

function readSaved(storageKey: string): string | null {
  try {
    return window.localStorage.getItem(storageKey);
  } catch {
    return null;
  }
}

function save(storageKey: string, value: string): void {
  try {
    window.localStorage.setItem(storageKey, value);
  } catch {
    return;
  }
}

export function useRememberedParams(screen: string, keys: readonly string[], lasting: readonly string[] = NONE): void {
  const { user } = useSession();
  const search = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const restored = useRef(false);
  const storageKey = user ? `bodha.${screen}.${user.practice?.id ?? "none"}.${user.id}` : null;
  const current = rememberedParams(search, keys);
  const address = search.toString();

  useEffect(() => {
    if (storageKey === null) return;
    const saved = readSaved(storageKey);
    const first = !restored.current;
    restored.current = true;
    const restoring = first && address === "" ? saved || null : withLasting(new URLSearchParams(address), saved, lasting);
    if (restoring !== null) {
      router.replace(`${pathname}?${restoring}`, { scroll: false });
      return;
    }
    save(storageKey, current);
  }, [storageKey, current, address, lasting, pathname, router]);
}
