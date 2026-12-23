"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, messageOf } from "@/lib/api/errors";
import { placeParts } from "@/lib/api/sources";
import type { UploadResult } from "@/lib/api/types";
import { uploadNotes } from "@/lib/api/uploads";
import { practiceDay } from "@/lib/dates";
import { reportWorking } from "@/lib/session/idle";
import { useSession } from "@/lib/session/useSession";
import { leftOutParts } from "./split/partEntries";
import { includedEntries, type UploadEntry } from "./uploadEntries";
import type { RefusedFile } from "./uploadLimits";
import { mergedResult, runOn, sendInChunks, sendingTotal, type SendRun } from "./uploadSending";

export const PROJECT_CLOSED = "project_closed";

export interface SendProgress {
  sent: number;
  total: number;
}

export interface SendOutcome {
  complete: boolean;
  sent: UploadResult | null;
  refused: RefusedFile[];
  unrecorded?: boolean;
}

export interface SendOptions {
  projectId?: string | null;
  listed?: UploadEntry[];
  removed?: UploadEntry[];
}

export interface UploadSending {
  progress: SendProgress | null;
  sent: UploadResult | null;
  error: string | null;
  closed: boolean;
  send: (visitType: string, entries: UploadEntry[], options?: SendOptions) => Promise<SendOutcome>;
  clear: () => void;
}

async function recordedLeftOut(visitType: string, leftOut: ReturnType<typeof leftOutParts>): Promise<boolean> {
  try {
    for (const { sourceId, parts } of leftOut) await placeParts(sourceId, { parts, visit_type: visitType });
    return true;
  } catch {
    return false;
  }
}

export function useUploadSending(onSent: (ids: Set<string>) => void, onRefused: (id: string, reason: string) => void): UploadSending {
  const [progress, setProgress] = useState<SendProgress | null>(null);
  const [sent, setSent] = useState<UploadResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [closed, setClosed] = useState(false);
  const total = useRef<UploadResult | null>(null);
  const refusals = useRef<RefusedFile[]>([]);
  const run = useRef<SendRun | null>(null);
  const sending = useRef<AbortController | null>(null);
  const zone = useSession().user?.practice?.time_zone;

  useEffect(() => () => sending.current?.abort(), []);

  function received(chunk: UploadEntry[], result: UploadResult, current: SendRun, goal: number): void {
    total.current = mergedResult(total.current, result);
    current.sent += chunk.length;
    reportWorking();
    setSent(total.current);
    setProgress({ sent: current.sent, total: goal });
    onSent(new Set(chunk.map((entry) => entry.id)));
  }

  async function send(visitType: string, entries: UploadEntry[], { projectId = null, listed = entries, removed = [] }: SendOptions = {}): Promise<SendOutcome> {
    const current = runOn(run.current, practiceDay(new Date(), zone), () => crypto.randomUUID());
    if (current !== run.current) {
      total.current = null;
      refusals.current = [];
      run.current = current;
    }
    let goal = current.sent + sendingTotal(entries);
    const controller = new AbortController();
    sending.current = controller;
    setError(null);
    setProgress({ sent: current.sent, total: goal });
    const onChunk = (chunk: UploadEntry[], result: UploadResult) => received(chunk, result, current, goal);
    const onLeftOut = (entry: UploadEntry, reason: string) => {
      goal -= 1;
      setProgress({ sent: current.sent, total: goal });
      refusals.current = [...refusals.current, { name: entry.file.name, reason }];
      onRefused(entry.id, reason);
    };
    try {
      const sender = { upload: uploadNotes, place: placeParts, run: current.id, projectId, signal: controller.signal, onSent: onChunk, onRefused: onLeftOut };
      await sendInChunks(visitType, entries, sender);
      const recorded = await recordedLeftOut(visitType, leftOutParts(listed, includedEntries(entries), removed));
      run.current = null;
      return { complete: true, sent: total.current, refused: refusals.current, unrecorded: !recorded };
    } catch (caught) {
      setError(messageOf(caught));
      setClosed(caught instanceof ApiError && caught.code === PROJECT_CLOSED);
      return { complete: false, sent: total.current, refused: refusals.current };
    } finally {
      sending.current = null;
      setProgress(null);
    }
  }

  function clear(): void {
    total.current = null;
    refusals.current = [];
    run.current = null;
    setSent(null);
    setError(null);
  }

  return { progress, sent, error, closed, send, clear };
}
