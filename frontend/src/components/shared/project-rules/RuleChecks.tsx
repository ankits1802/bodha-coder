"use client";

import { Button } from "@/components/ui/Button";
import { StatusDot } from "@/components/ui/StatusDot";
import { CHECK_TEXT } from "./checkStrings";
import { useRuleChecks, type RuleChecksState } from "./useRuleChecks";

export function RuleChecksView({ state }: { state: RuleChecksState }) {
  const { estimate, progress } = state;
  const running = progress !== null && progress.total > 0;
  const waiting = estimate !== null && estimate.notes > 0;
  if (!running && !waiting) return null;
  return (
    <span className="inline-flex flex-wrap items-center gap-2.5">
      {running ? (
        <span role="status" className="text-subhead text-secondary tabular-nums">
          {CHECK_TEXT.progress(progress.done, progress.total)}
        </span>
      ) : null}
      {waiting ? (
        <Button variant="primary" size="sm" pending={state.pending} onClick={state.start}>
          {CHECK_TEXT.start(estimate.notes, estimate.cents)}
        </Button>
      ) : null}
      {state.error ? (
        <span role="alert">
          <StatusDot tone="bad">{state.error}</StatusDot>
        </span>
      ) : null}
    </span>
  );
}

export function RuleChecks({ projectId, onFinished }: { projectId: string; onFinished?: () => void }) {
  return <RuleChecksView state={useRuleChecks(projectId, onFinished)} />;
}
