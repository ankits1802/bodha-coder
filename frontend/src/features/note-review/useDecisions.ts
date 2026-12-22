"use client";

import { useEffect, useRef, useState } from "react";
import { messageOf } from "@/lib/api/errors";
import { getNote, saveDecisions } from "@/lib/api/notes";
import type { Choice, Finding, NoteDetail, OverrideChoice } from "@/lib/api/types";
import { withChoices } from "./decisionFlow";

export interface Decisions {
  choose: (finding: Finding, choice: Choice, override?: OverrideChoice) => void;
  acceptAll: (findings: Finding[]) => void;
  saved: () => Promise<boolean>;
  claimVersion: () => string | null;
  savingKey: string | null;
  error: string | null;
}

export const ALL_KEYS = "*";

export function useDecisions(
  detail: NoteDetail,
  onReplace: (detail: NoteDetail) => void,
  onDecided: (count: number) => void = () => undefined,
): Decisions {
  const noteId = detail.note.id;
  const shown = useRef(detail);
  const version = useRef(detail.claim_version);
  const queue = useRef<Promise<void>>(Promise.resolve());
  const ticket = useRef(0);
  const unsettled = useRef(0);
  const failures = useRef(0);
  const showsUnsaved = useRef(false);
  const [savingKey, setSavingKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (detail === shown.current) return;
    shown.current = detail;
    if (unsettled.current > 0) return;
    showsUnsaved.current = false;
    version.current = detail.claim_version;
  }, [detail]);

  function settle(mine: number, next: NoteDetail | null): void {
    unsettled.current -= 1;
    if (next) version.current = next.claim_version;
    if (mine !== ticket.current) return;
    setSavingKey(null);
    if (next) onReplace(next);
  }

  function failed(mine: number, caught: unknown): Promise<void> {
    failures.current += 1;
    showsUnsaved.current = true;
    setError(messageOf(caught));
    return getNote(noteId).then(
      (server) => settle(mine, server),
      () => settle(mine, null),
    );
  }

  function save(savingFor: string, choices: Record<string, Choice>, reasons: Record<string, OverrideChoice>): void {
    const optimistic = withChoices(shown.current, choices);
    shown.current = optimistic;
    ticket.current += 1;
    unsettled.current += 1;
    const mine = ticket.current;
    const analysisId = optimistic.analysis?.id ?? null;
    if (!showsUnsaved.current) setError(null);
    setSavingKey(savingFor);
    onReplace(optimistic);
    queue.current = queue.current.then(() =>
      saveDecisions(noteId, choices, reasons, analysisId).then(
        (saved) => settle(mine, saved),
        (caught: unknown) => failed(mine, caught),
      ),
    );
  }

  function saved(): Promise<boolean> {
    const clean = !showsUnsaved.current;
    const before = failures.current;
    return queue.current.then(() => clean && failures.current === before);
  }

  function choose(finding: Finding, choice: Choice, override?: OverrideChoice): void {
    if (finding.choice === choice && !override && !finding.decide_again) return;
    onDecided(1);
    save(finding.key, { [finding.key]: choice }, override ? { [finding.key]: override } : {});
  }

  function acceptAll(findings: Finding[]): void {
    const choices = Object.fromEntries(findings.flatMap((finding) => (finding.allowed[0] ? [[finding.key, finding.allowed[0]]] : [])));
    const count = Object.keys(choices).length;
    if (count === 0) return;
    onDecided(count);
    save(ALL_KEYS, choices, {});
  }

  return { choose, acceptAll, saved, claimVersion: () => version.current, savingKey, error };
}
