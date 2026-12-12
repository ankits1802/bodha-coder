"use client";

import { useEffect, useRef, useState } from "react";
import { messageOf } from "@/lib/api/errors";
import type { UploadResult } from "@/lib/api/types";
import { uploadNotes } from "@/lib/api/uploads";
import { reportWorking } from "@/lib/session/idle";
import type { UploadEntry } from "./uploadEntries";
import { mergedResult, sendInChunks, sendingTotal } from "./uploadSending";

export interface SendProgress {
  sent: number;
  total: number;
}

export interface SendOutcome {
  complete: boolean;
  sent: UploadResult | null;
}

export interface UploadSending {
  progress: SendProgress | null;
  sent: UploadResult | null;
  error: string | null;
  send: (visitType: string, entries: UploadEntry[], projectId?: string | null) => Promise<SendOutcome>;
  clear: () => void;
}

interface SendRun {
  id: string;
  sent: number;
}

export function useUploadSending(onSent: (ids: Set<string>) => void): UploadSending {
  const [progress, setProgress] = useState<SendProgress | null>(null);
  const [sent, setSent] = useState<UploadResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const total = useRef<UploadResult | null>(null);
  const run = useRef<SendRun | null>(null);
  const sending = useRef<AbortController | null>(null);

  useEffect(() => () => sending.current?.abort(), []);

  function received(chunk: UploadEntry[], result: UploadResult, current: SendRun, goal: number): void {
    total.current = mergedResult(total.current, result);
    current.sent += chunk.length;
    reportWorking();
    setSent(total.current);
    setProgress({ sent: current.sent, total: goal });
    onSent(new Set(chunk.map((entry) => entry.id)));
  }

  async function send(visitType: string, entries: UploadEntry[], projectId: string | null = null): Promise<SendOutcome> {
    run.current ??= { id: crypto.randomUUID(), sent: 0 };
    const current = run.current;
    const goal = current.sent + sendingTotal(entries);
    const controller = new AbortController();
    sending.current = controller;
    setError(null);
    setProgress({ sent: current.sent, total: goal });
    const onChunk = (chunk: UploadEntry[], result: UploadResult) => received(chunk, result, current, goal);
    try {
      await sendInChunks(visitType, entries, { upload: uploadNotes, run: current.id, projectId, signal: controller.signal, onSent: onChunk });
      return { complete: true, sent: total.current };
    } catch (caught) {
      setError(messageOf(caught));
      return { complete: false, sent: total.current };
    } finally {
      sending.current = null;
      setProgress(null);
    }
  }

  function clear(): void {
    total.current = null;
    run.current = null;
    setSent(null);
    setError(null);
  }

  return { progress, sent, error, send, clear };
}
