"use client";

import { useRef, useState } from "react";
import { messageOf } from "@/lib/api/errors";
import type { UploadResult } from "@/lib/api/types";
import { uploadNotes } from "@/lib/api/uploads";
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
  send: (visitType: string, entries: UploadEntry[]) => Promise<SendOutcome>;
  clear: () => void;
}

export function useUploadSending(onSent: (ids: Set<string>) => void): UploadSending {
  const [progress, setProgress] = useState<SendProgress | null>(null);
  const [sent, setSent] = useState<UploadResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const total = useRef<UploadResult | null>(null);
  const continuing = useRef<readonly string[]>([]);

  function received(chunk: UploadEntry[], result: UploadResult, run: SendProgress): void {
    total.current = mergedResult(total.current, result);
    continuing.current = result.batch_ids;
    run.sent += chunk.length;
    setSent(total.current);
    setProgress({ ...run });
    onSent(new Set(chunk.map((entry) => entry.id)));
  }

  async function send(visitType: string, entries: UploadEntry[]): Promise<SendOutcome> {
    const run: SendProgress = { sent: 0, total: sendingTotal(entries) };
    setError(null);
    setProgress({ ...run });
    const onChunk = (chunk: UploadEntry[], result: UploadResult) => received(chunk, result, run);
    try {
      await sendInChunks(visitType, entries, { upload: uploadNotes, continuing: continuing.current, onSent: onChunk });
      return { complete: true, sent: total.current };
    } catch (caught) {
      setError(messageOf(caught));
      return { complete: false, sent: total.current };
    } finally {
      setProgress(null);
    }
  }

  function clear(): void {
    total.current = null;
    continuing.current = [];
    setSent(null);
    setError(null);
  }

  return { progress, sent, error, send, clear };
}
