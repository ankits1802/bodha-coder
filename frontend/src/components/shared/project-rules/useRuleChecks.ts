"use client";

import { useEffect, useRef } from "react";
import { watchRemote } from "@/hooks/remoteCache";
import { useAction } from "@/hooks/useAction";
import { useRemote } from "@/hooks/useRemote";
import { useWhileReading } from "@/hooks/useWhileReading";
import { estimateRuleChecks, getRuleChecks, startRuleChecks } from "@/lib/api/ruleChecks";
import type { RuleCheckEstimate, RuleCheckProgress } from "@/lib/api/types";
import { rulesKey } from "./useProjectRules";

export interface RuleChecksState {
  estimate: RuleCheckEstimate | null;
  progress: RuleCheckProgress | null;
  pending: boolean;
  error: string | null;
  start: () => void;
}

function useWhenFinished(running: boolean, finished: () => void): void {
  const was = useRef(running);
  useEffect(() => {
    if (was.current && !running) finished();
    was.current = running;
  }, [running, finished]);
}

export function useRuleChecks(projectId: string): RuleChecksState {
  const estimate = useRemote(`rule-check-estimate:${projectId}`, () => estimateRuleChecks(projectId));
  const progress = useRemote(`rule-checks:${projectId}`, () => getRuleChecks(projectId));
  const begin = useAction(() => startRuleChecks(projectId));
  const counted = progress.state.status === "success" ? progress.state.data : null;
  const running = counted !== null && counted.total > 0;
  const reestimate = estimate.reload;

  useWhileReading(running, progress.reload);
  useWhenFinished(running, reestimate);
  useEffect(() => watchRemote(rulesKey(projectId), reestimate), [projectId, reestimate]);

  async function start(): Promise<void> {
    const outcome = await begin.run();
    if (!outcome.ok) return;
    progress.replace(outcome.value);
    reestimate();
  }

  return {
    estimate: estimate.state.status === "success" ? estimate.state.data : null,
    progress: counted,
    pending: begin.pending,
    error: begin.error,
    start: () => void start(),
  };
}
