"use client";

import { useCallback, useEffect, useEffectEvent, useRef, useState } from "react";
import { ApiError } from "@/lib/api/errors";
import { renewProviderSession, saveProviderDraft } from "@/lib/api/respond";
import type { ProviderRequest } from "@/lib/api/types";
import { draftBody, type RequestDraft } from "./answers";

export const AUTOSAVE_DELAY_MS = 800;
export const RENEW_AFTER_MS = 600_000;

export type SaveState = "idle" | "saving" | "saved" | "failed";

export async function watchExpiry<T>(pending: Promise<T>, onExpired: () => void): Promise<T> {
  try {
    return await pending;
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) onExpired();
    throw error;
  }
}

export interface SessionHandle {
  providerToken: string;
  onExpired: () => void;
  onActivity: () => void;
  reload: () => void;
}

export function useSessionRenewal(providerToken: string, onRenewed: (token: string) => void, onExpired: () => void): () => void {
  const last = useRef<number | null>(null);
  const renewing = useRef(false);

  useEffect(() => {
    last.current = Date.now();
  }, []);

  return useCallback(() => {
    const since = last.current === null ? 0 : Date.now() - last.current;
    if (renewing.current || since < RENEW_AFTER_MS) return;
    renewing.current = true;
    watchExpiry(renewProviderSession(providerToken), onExpired)
      .then((renewed) => {
        last.current = Date.now();
        onRenewed(renewed.provider_token);
      })
      .catch(() => undefined)
      .finally(() => {
        renewing.current = false;
      });
  }, [providerToken, onRenewed, onExpired]);
}

export function useDraftAutosave(session: SessionHandle, request: ProviderRequest, draft: RequestDraft) {
  const [preview, setPreview] = useState<string | null>(request.preview);
  const [state, setState] = useState<SaveState>("idle");
  const loaded = useRef(draft);

  const save = useEffectEvent(async (current: RequestDraft) => {
    setState("saving");
    try {
      const body = draftBody(request.questions, current);
      const saved = await watchExpiry(saveProviderDraft(session.providerToken, request.id, body), session.onExpired);
      setPreview(saved.preview);
      setState("saved");
      session.onActivity();
    } catch {
      setState("failed");
    }
  });

  useEffect(() => {
    if (draft === loaded.current) return;
    const timer = window.setTimeout(() => void save(draft), AUTOSAVE_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [draft, session.providerToken]);

  return { preview, state };
}
