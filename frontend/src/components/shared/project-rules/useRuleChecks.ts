"use client";

import { useEffect, useEffectEvent, useRef } from "react";
import { watchRemote } from "@/hooks/remoteCache";
import { useAction } from "@/hooks/useAction";
import { useRemote } from "@/hooks/useRemote";
import { useWhileReading } from "@/hooks/useWhileReading";
import { ApiError } from "@/lib/api/errors";
import { estimateRuleChecks, getRuleChecks, startRuleChecks } from "@/lib/api/ruleChecks";
import type { RuleCheckEstimate, RuleCheckProgress } from "@/lib/api/types";
import { rulesKey } from "./useProjectRules";

export const ESTIMATE_CHANGED = "estimate_changed";

export interface RuleChecksState {
  estimate: RuleCheckEstimate | null;
  progress: RuleCheckProgress | null;
  pending: boolean;
  error: string | null;
  start: () => void;
}

function useWhenFinished(running: boolean, finished: () => void): void {
  const was = useRef(running);
  const end = useEffectEvent(finished);
  useEffect(() => {
    if (was.current && !running) end();
    was.current = running;
  }, [running]);
}

export function useRuleChecks(projectId: string, onFinished?: () => void): RuleChecksState {
  const estimate = useRemote(`rule-check-estimate:${projectId}`, () => estimateRuleChecks(projectId));
  const progress = useRemote(`rule-checks:${projectId}`, () => getRuleChecks(projectId));
  const reestimate = estimate.reload;
  const begin = useAction(async (shown: RuleCheckEstimate) => {
    try {
      return await startRuleChecks(projectId, shown);
    } catch (caught) {
      if (caught instanceof ApiError && caught.code === ESTIMATE_CHANGED) reestimate();
      throw caught;
    }
  });
  const shown = estimate.state.status === "success" ? estimate.state.data : null;
  const counted = progress.state.status === "success" ? progress.state.data : null;
  const running = counted !== null && counted.total > 0;

  useWhileReading(running, progress.reload);
  useWhenFinished(running, () => {
    reestimate();
    onFinished?.();
  });
  useEffect(() => watchRemote(rulesKey(projectId), reestimate), [projectId, reestimate]);

  async function start(): Promise<void> {
    if (shown === null) return;
    const outcome = await begin.run(shown);
    if (!outcome.ok) return;
    progress.replace(outcome.value);
    reestimate();
  }

  return {
    estimate: shown,
    progress: counted,
    pending: begin.pending,
    error: begin.error,
    start: () => void start(),
  };
}
