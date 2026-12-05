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
export const RENEW_AFTER_MS = 600_000;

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

export function useDraftAutosave(session: SessionHandle, request: ProviderRequest, draft: RequestDraft) {
  const [preview, setPreview] = useState<string | null>(request.preview);
  const [state, setState] = useState<SaveState>("idle");
  const loaded = useRef(draft);

  const save = useEffectEvent(async (current: RequestDraft) => {
    setState("saving");
    try {
      const saved = await session.channel.saveDraft(request.id, draftBody(request.questions, current));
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
  }, [draft]);

  return { preview, state };
}
