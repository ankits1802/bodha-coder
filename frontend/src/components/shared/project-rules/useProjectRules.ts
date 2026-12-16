"use client";

import { useState } from "react";
import { useRemote, type Remote } from "@/hooks/useRemote";
import { useWhileReading } from "@/hooks/useWhileReading";
import {
  approveProjectRule,
  draftProjectRules,
  editProjectRule,
  excludeProjectRule,
  getProjectRules,
  includeProjectRule,
  removeProjectRule,
} from "@/lib/api/audits";
import { messageOf } from "@/lib/api/errors";
import { approvePracticeRule, draftPracticeRules, editPracticeRule, getPracticeRules, removePracticeRule } from "@/lib/api/practice";
import type { ProjectRules, RuleDraft, RuleParams, UnmappedPart } from "@/lib/api/types";

export const DRAFTING = "draft";
export const PRACTICE_RULES_KEY = "practice-rules";

type RuleCall = (ruleId: string) => Promise<ProjectRules>;
const NO_RULES: ProjectRules = { rules: [], approved: 0, proposed: 0, pending: false };

export interface RulesApi {
  key: string;
  load: () => Promise<ProjectRules>;
  draft: (text: string) => Promise<RuleDraft>;
  approve: RuleCall;
  edit: (ruleId: string, params: RuleParams) => Promise<ProjectRules>;
  remove: RuleCall;
  include?: RuleCall;
  exclude?: RuleCall;
}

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
  include: (ruleId: string) => Promise<boolean>;
  exclude: (ruleId: string) => Promise<boolean>;
  dismiss: (index: number) => void;
}

export function rulesKey(projectId: string): string {
  return `audit-rules:${projectId}`;
}

export function approvedCount(state: ProjectRulesState): number {
  return state.rules.state.status === "success" ? state.rules.state.data.approved : 0;
}

export function projectRulesApi(projectId: string): RulesApi {
  return {
    key: rulesKey(projectId),
    load: () => getProjectRules(projectId),
    draft: (text) => draftProjectRules(projectId, text),
    approve: (ruleId) => approveProjectRule(projectId, ruleId),
    edit: (ruleId, params) => editProjectRule(projectId, ruleId, params),
    remove: (ruleId) => removeProjectRule(projectId, ruleId),
    include: (ruleId) => includeProjectRule(projectId, ruleId),
    exclude: (ruleId) => excludeProjectRule(projectId, ruleId),
  };
}

export const PRACTICE_RULES_API: RulesApi = {
  key: PRACTICE_RULES_KEY,
  load: getPracticeRules,
  draft: draftPracticeRules,
  approve: approvePracticeRule,
  edit: editPracticeRule,
  remove: removePracticeRule,
};

function stillPending(rules: Remote<ProjectRules>): boolean {
  return rules.state.status === "success" && rules.state.data.pending;
}

export function useRules(api: RulesApi | null): ProjectRulesState {
  const rules = useRemote(api?.key ?? null, () => api?.load() ?? Promise.resolve(NO_RULES));
  const [request, setRequest] = useState("");
  const [unmapped, setUnmapped] = useState<UnmappedPart[]>([]);
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  useWhileReading(stillPending(rules), rules.reload);

  async function act(key: string, work: (scope: RulesApi) => Promise<ProjectRules>): Promise<boolean> {
    if (pending || api === null) return false;
    setPending(key);
    setError(null);
    try {
      rules.replace(await work(api));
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
    const done = await act(DRAFTING, async (scope) => {
      const drafted = await scope.draft(text);
      setUnmapped((current) => [...current, ...drafted.unmapped]);
      return scope.load();
    });
    if (done) setRequest("");
    return done;
  }

  const choose = (ruleId: string, call: keyof Pick<RulesApi, "include" | "exclude">) =>
    act(ruleId, (scope) => scope[call]?.(ruleId) ?? scope.load());

  return {
    rules,
    request,
    unmapped,
    pending,
    error,
    write: setRequest,
    hear: (words) => setRequest((current) => (current.trim() ? `${current.trim()} ${words}` : words)),
    draft,
    approve: (ruleId) => act(ruleId, (scope) => scope.approve(ruleId)),
    edit: (ruleId, params) => act(ruleId, (scope) => scope.edit(ruleId, params)),
    remove: (ruleId) => act(ruleId, (scope) => scope.remove(ruleId)),
    include: (ruleId) => choose(ruleId, "include"),
    exclude: (ruleId) => choose(ruleId, "exclude"),
    dismiss: (index) => setUnmapped((current) => current.filter((_, position) => position !== index)),
  };
}

export function useProjectRules(projectId: string | null): ProjectRulesState {
  return useRules(projectId === null ? null : projectRulesApi(projectId));
}

export function usePracticeRules(): ProjectRulesState {
  return useRules(PRACTICE_RULES_API);
}
