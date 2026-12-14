"use client";

import { offsetFrom } from "@/components/ui/Pager";
import { useQueryParams } from "@/hooks/useQueryParams";
import { useRemote, type Remote } from "@/hooks/useRemote";
import { getAuditNotes, type AuditNoteQuery, type AuditOutcome } from "@/lib/api/audits";
import type { AuditNotePage } from "@/lib/api/types";

export const OUTCOMES: readonly AuditOutcome[] = ["billed_higher", "billed_lower", "level_correct", "all"];
export const DEFAULT_OUTCOME: AuditOutcome = "billed_higher";
const OUTCOME_PARAM = "outcome";
const CODE_PARAM = "code";
const OFFSET_PARAM = "offset";
const RULE_PARAM = "rule";

export function outcomeFrom(value: string | null): AuditOutcome {
  return OUTCOMES.find((outcome) => outcome === value) ?? DEFAULT_OUTCOME;
}

export interface AuditNotes {
  query: AuditNoteQuery;
  notes: Remote<AuditNotePage>;
  choose: (change: Partial<AuditNoteQuery>) => void;
}

export function useAuditNotes(projectId: string, version: number): AuditNotes {
  const params = useQueryParams();
  const query: AuditNoteQuery = {
    outcome: outcomeFrom(params.get(OUTCOME_PARAM)),
    code: params.get(CODE_PARAM),
    offset: offsetFrom(params.get(OFFSET_PARAM)),
    rule: params.get(RULE_PARAM),
  };
  const key = `audit-notes:${projectId}:${version}:${query.outcome}:${query.code ?? ""}:${query.offset}:${query.rule ?? ""}`;
  const notes = useRemote(key, () => getAuditNotes(projectId, query));

  function choose(change: Partial<AuditNoteQuery>): void {
    const next = { ...query, offset: 0, ...change };
    params.update({
      [OUTCOME_PARAM]: next.outcome === DEFAULT_OUTCOME ? null : next.outcome,
      [CODE_PARAM]: next.code,
      [OFFSET_PARAM]: next.offset > 0 ? String(next.offset) : null,
      [RULE_PARAM]: next.rule,
    });
  }

  return { query, notes, choose };
}
