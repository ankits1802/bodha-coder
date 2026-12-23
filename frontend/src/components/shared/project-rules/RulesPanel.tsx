"use client";

import type { ReactNode } from "react";
import { Button } from "@/components/ui/Button";
import { ButtonLink } from "@/components/ui/ButtonLink";
import { EmptyState } from "@/components/ui/EmptyState";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { RemoteView } from "@/components/ui/RemoteView";
import { StatusDot } from "@/components/ui/StatusDot";
import type { ProjectRule, ProjectRules, UnmappedPart } from "@/lib/api/types";
import { setupSectionPath } from "@/lib/paths";
import { canReach } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { PracticeRuleGroup, practiceCopies, presetCopies } from "./PracticeRuleGroup";
import { RULE_TEXT } from "./strings";
import { DRAFTING, type ProjectRulesState } from "./useProjectRules";
import { RuleAsk } from "./RuleAsk";
import { RuleRow } from "./RuleRow";

const words = RULE_TEXT;
const REMOTE_TEXT = { loading: words.loading, empty: words.empty, retry: words.retry };
export const PRACTICE_RULES_SECTION = "rules";

function Unmapped({ parts, onDismiss }: { parts: UnmappedPart[]; onDismiss: (index: number) => void }) {
  return (
    <>
      {parts.map((part, index) => (
        <li key={`${part.text}-${index}`} className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline px-4.5 py-3">
          <StatusDot tone="neutral">{words.unmapped(part.text, words.reasons[part.reason])}</StatusDot>
          <Button size="sm" variant="plain" onClick={() => onDismiss(index)}>
            {words.remove}
          </Button>
        </li>
      ))}
    </>
  );
}

function ownRules(rules: readonly ProjectRule[]): ProjectRule[] {
  return rules.filter((rule) => rule.practice_rule_id === null && rule.preset_rule === null);
}

interface RuleListProps {
  data: ProjectRules;
  state: ProjectRulesState;
  title: string;
  counted: boolean;
}

function RuleList({ data, state, title, counted }: RuleListProps) {
  const own = ownRules(data.rules);
  if (own.length === 0 && state.unmapped.length === 0) return <EmptyState title={words.empty} size="sm" />;
  return (
    <ul aria-label={title} className="m-0 list-none p-0">
      {own.map((rule) => (
        <RuleRow
          key={rule.id}
          rule={rule}
          others={data.rules}
          counted={counted}
          pending={state.pending === rule.id}
          busy={state.pending !== null}
          onApprove={() => void state.approve(rule.id)}
          onEdit={(params) => state.edit(rule.id, params)}
          onRemove={() => void state.remove(rule.id)}
        />
      ))}
      <Unmapped parts={state.unmapped} onDismiss={state.dismiss} />
    </ul>
  );
}

function summaryOf(data: ProjectRules | null): string {
  if (data === null) return "";
  if (data.pending) return words.practice.updating;
  const approved = ownRules(data.rules).filter((rule) => rule.status === "approved").length;
  return words.summary(approved, data.proposed);
}

function PracticeRules({ data, state, addLink }: { data: ProjectRules | null; state: ProjectRulesState; addLink?: ReactNode }) {
  if (data === null) return null;
  const copies = practiceCopies(data.rules);
  const presets = presetCopies(data.rules);
  const choices = {
    busy: state.pending !== null,
    onInclude: (ruleId: string) => void state.include(ruleId),
    onExclude: (ruleId: string) => void state.exclude(ruleId),
  };
  return (
    <>
      {copies.length > 0 ? <PracticeRuleGroup rules={copies} {...choices} /> : (addLink ?? null)}
      {presets.length > 0 ? <PracticeRuleGroup title={words.practice.specialty} rules={presets} {...choices} /> : null}
    </>
  );
}

interface RulesPanelProps {
  state: ProjectRulesState;
  title?: string;
  counted?: boolean;
  addLink?: ReactNode;
}

export function RulesPanel({ state, title = words.listTitle, counted = true, addLink }: RulesPanelProps) {
  const data = state.rules.state.status === "success" ? state.rules.state.data : null;
  const summary = summaryOf(data);
  return (
    <>
      <PracticeRules data={data} state={state} addLink={addLink} />
      <RuleAsk
        text={state.request}
        pending={state.pending === DRAFTING}
        busy={state.pending !== null}
        onText={state.write}
        onHeard={state.hear}
        onDraft={() => void state.draft()}
      />
      {state.error ? <InlineAlert tone="bad">{state.error}</InlineAlert> : null}
      <Panel aria-label={title}>
        <PanelHeader title={title} actions={summary ? <span className="text-subhead text-secondary">{summary}</span> : undefined} />
        <RemoteView state={state.rules.state} text={REMOTE_TEXT} onRetry={state.rules.reload}>
          {(loaded) => <RuleList data={loaded} state={state} title={title} counted={counted} />}
        </RemoteView>
      </Panel>
    </>
  );
}

export function AddPracticeRules() {
  const { user } = useSession();
  if (!canReach(user, "setup")) return null;
  return (
    <div>
      <ButtonLink href={setupSectionPath(PRACTICE_RULES_SECTION)} variant="plain" size="sm">
        {words.practice.add}
      </ButtonLink>
    </div>
  );
}
