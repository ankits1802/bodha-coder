"use client";

import { useCallback, useEffect, useEffectEvent, useRef, useState } from "react";
import { ApiError } from "@/lib/api/errors";
import { answerMyLevel, draftMySignature, getMyNoteDocument, saveMyNoteDraft, signMyNotes } from "@/lib/api/myNotes";
import { answerLevelChange, getProviderDocument, renewProviderSession, saveProviderDraft, signProviderRequests } from "@/lib/api/respond";
import { draftProviderSignature } from "@/lib/api/signatures";
import type {
  DocumentLink,
  DraftBody,
  DraftSaved,
  LevelChangeBody,
  LevelChangeResult,
  ProviderRequest,
  SignBody,
  SignatureDraftBody,
  SignatureView,
  SignedSet,
} from "@/lib/api/types";
import { draftBody, type RequestDraft } from "./answers";

export const AUTOSAVE_DELAY_MS = 800;
export const RETRY_SAVE_MS = 5_000;
export const RENEW_AFTER_MS = 600_000;
const SERVER_ERROR = 500;
const BUSY = 429;

export type SaveState = "idle" | "saving" | "saved" | "failed";

export interface ProviderChannel {
  document: (requestId: string) => Promise<DocumentLink>;
  saveDraft: (requestId: string, body: DraftBody) => Promise<DraftSaved>;
  sign: (body: SignBody) => Promise<SignedSet>;
  answerLevel: (body: LevelChangeBody) => Promise<LevelChangeResult>;
  draftSignature: (body: SignatureDraftBody) => Promise<SignatureView>;
}

export interface SessionHandle {
  channel: ProviderChannel;
  token?: string;
  onActivity: () => void;
  reload: () => void;
}

export async function watchExpiry<T>(pending: Promise<T>, onExpired: () => void): Promise<T> {
  try {
    return await pending;
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) onExpired();
    throw error;
  }
}

export function linkChannel(providerToken: string, onExpired: () => void): ProviderChannel {
  return {
    document: (requestId) => watchExpiry(getProviderDocument(providerToken, requestId), onExpired),
    saveDraft: (requestId, body) => watchExpiry(saveProviderDraft(providerToken, requestId, body), onExpired),
    sign: (body) => watchExpiry(signProviderRequests(providerToken, body), onExpired),
    answerLevel: (body) => watchExpiry(answerLevelChange(providerToken, body), onExpired),
    draftSignature: (body) => watchExpiry(draftProviderSignature(providerToken, body), onExpired),
  };
}

export const ACCOUNT_CHANNEL: ProviderChannel = {
  document: (requestId) => getMyNoteDocument(requestId),
  saveDraft: (requestId, body) => saveMyNoteDraft(requestId, body),
  sign: (body) => signMyNotes(body),
  answerLevel: (body) => answerMyLevel(body),
  draftSignature: (body) => draftMySignature(body),
};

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

function mayWorkLater(error: unknown): boolean {
  return !(error instanceof ApiError) || error.status >= SERVER_ERROR || error.status === BUSY;
}

export function useDraftAutosave(session: SessionHandle, request: ProviderRequest, draft: RequestDraft) {
  const [preview, setPreview] = useState<string | null>(request.preview);
  const [state, setState] = useState<SaveState>("idle");
  const [retries, setRetries] = useState(0);
  const loaded = useRef(draft);
  const unsaved = useRef<RequestDraft | null>(null);

  const send = useEffectEvent((current: RequestDraft) => session.channel.saveDraft(request.id, draftBody(request.questions, current)));

  const save = useEffectEvent(async () => {
    const current = unsaved.current;
    if (current === null) return;
    unsaved.current = null;
    setState("saving");
    try {
      const saved = await send(current);
      setPreview(saved.preview);
      setState("saved");
      session.onActivity();
    } catch (error) {
      unsaved.current ??= current;
      setState("failed");
      if (mayWorkLater(error)) setRetries((count) => count + 1);
    }
  });

  useEffect(() => {
    if (draft === loaded.current) return;
    unsaved.current = draft;
    const timer = window.setTimeout(() => void save(), AUTOSAVE_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [draft]);

  useEffect(() => {
    if (retries === 0) return;
    const timer = window.setTimeout(() => void save(), RETRY_SAVE_MS);
    return () => window.clearTimeout(timer);
  }, [retries]);

  useEffect(() => {
    void save();
  }, [session.token]);

  useEffect(() => {
    const saveWhenHidden = () => {
      if (document.visibilityState === "hidden") void save();
    };
    document.addEventListener("visibilitychange", saveWhenHidden);
    return () => {
      document.removeEventListener("visibilitychange", saveWhenHidden);
      if (unsaved.current) send(unsaved.current).catch(() => undefined);
    };
  }, []);

  return { preview, state };
}
