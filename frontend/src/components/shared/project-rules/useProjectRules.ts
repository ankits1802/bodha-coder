"use client";

import { useState } from "react";
import { useRemote, type Remote } from "@/hooks/useRemote";
import { approveProjectRule, draftProjectRules, editProjectRule, getProjectRules, removeProjectRule } from "@/lib/api/audits";
import { messageOf } from "@/lib/api/errors";
import type { ProjectRules, RuleParams, UnmappedPart } from "@/lib/api/types";

export const DRAFTING = "draft";

export interface ProjectRulesState {
  rules: Remote<ProjectRules>;
  request: string;
  unmapped: UnmappedPart[];
  pending: string | null;
  error: string | null;
  write: (text: string) => void;
  hear: (words: string) => void;
  draft: () => Promise<boolean>;
  approve: (ruleId: string) => Promise<boolean>;
  edit: (ruleId: string, params: RuleParams) => Promise<boolean>;
  remove: (ruleId: string) => Promise<boolean>;
  dismiss: (index: number) => void;
}

export function rulesKey(projectId: string): string {
  return `audit-rules:${projectId}`;
}

export function approvedCount(state: ProjectRulesState): number {
  return state.rules.state.status === "success" ? state.rules.state.data.approved : 0;
}

export function useProjectRules(projectId: string | null): ProjectRulesState {
  const rules = useRemote(projectId === null ? null : rulesKey(projectId), () => getProjectRules(projectId ?? ""));
  const [request, setRequest] = useState("");
  const [unmapped, setUnmapped] = useState<UnmappedPart[]>([]);
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function act(key: string, work: (project: string) => Promise<ProjectRules>): Promise<boolean> {
    if (pending || projectId === null) return false;
    setPending(key);
    setError(null);
    try {
      rules.replace(await work(projectId));
      return true;
    } catch (caught) {
      setError(messageOf(caught));
      return false;
    } finally {
      setPending(null);
    }
  }

  async function draft(): Promise<boolean> {
    const text = request.trim();
    if (!text) return false;
    const done = await act(DRAFTING, async (project) => {
      const drafted = await draftProjectRules(project, text);
      setUnmapped((current) => [...current, ...drafted.unmapped]);
      return getProjectRules(project);
    });
    if (done) setRequest("");
    return done;
  }

  return {
    rules,
    request,
    unmapped,
    pending,
    error,
    write: setRequest,
    hear: (words) => setRequest((current) => (current.trim() ? `${current.trim()} ${words}` : words)),
    draft,
    approve: (ruleId) => act(ruleId, (project) => approveProjectRule(project, ruleId)),
    edit: (ruleId, params) => act(ruleId, (project) => editProjectRule(project, ruleId, params)),
    remove: (ruleId) => act(ruleId, (project) => removeProjectRule(project, ruleId)),
    dismiss: (index) => setUnmapped((current) => current.filter((_, position) => position !== index)),
  };
}
