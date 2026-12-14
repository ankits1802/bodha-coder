"use client";

import { useState } from "react";
import { useRemote, type Remote } from "@/hooks/useRemote";
import { approveProjectRule, draftProjectRules, editProjectRule, getProjectRules, removeProjectRule } from "@/lib/api/audits";
import { messageOf } from "@/lib/api/errors";
import type { ProjectRules, RuleParams, UnmappedPart } from "@/lib/api/types";

export const DRAFTING = "draft";

export interface ProjectRulesState {
  rules: Remote<ProjectRules>;
  unmapped: UnmappedPart[];
  pending: string | null;
  error: string | null;
  draft: (text: string) => Promise<boolean>;
  approve: (ruleId: string) => Promise<boolean>;
  edit: (ruleId: string, params: RuleParams) => Promise<boolean>;
  remove: (ruleId: string) => Promise<boolean>;
  dismiss: (index: number) => void;
}

export function rulesKey(projectId: string): string {
  return `audit-rules:${projectId}`;
}

export function useProjectRules(projectId: string, onChange?: (rules: ProjectRules) => void): ProjectRulesState {
  const rules = useRemote(rulesKey(projectId), () => getProjectRules(projectId));
  const [unmapped, setUnmapped] = useState<UnmappedPart[]>([]);
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function act(key: string, work: () => Promise<ProjectRules | null>): Promise<boolean> {
    if (pending) return false;
    setPending(key);
    setError(null);
    try {
      const next = await work();
      if (next) {
        rules.replace(next);
        onChange?.(next);
      }
      return true;
    } catch (caught) {
      setError(messageOf(caught));
      return false;
    } finally {
      setPending(null);
    }
  }

  return {
    rules,
    unmapped,
    pending,
    error,
    draft: (text) =>
      act(DRAFTING, async () => {
        const drafted = await draftProjectRules(projectId, text);
        setUnmapped((current) => [...current, ...drafted.unmapped]);
        return getProjectRules(projectId);
      }),
    approve: (ruleId) => act(ruleId, () => approveProjectRule(projectId, ruleId)),
    edit: (ruleId, params) => act(ruleId, () => editProjectRule(projectId, ruleId, params)),
    remove: (ruleId) => act(ruleId, () => removeProjectRule(projectId, ruleId)),
    dismiss: (index) => setUnmapped((current) => current.filter((_, position) => position !== index)),
  };
}
