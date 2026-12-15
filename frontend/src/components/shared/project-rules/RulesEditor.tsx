"use client";

import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { RemoteView } from "@/components/ui/RemoteView";
import { StatusDot } from "@/components/ui/StatusDot";
import type { ProjectRules, UnmappedPart } from "@/lib/api/types";
import { RULE_TEXT } from "./strings";
import { DRAFTING, useProjectRules, type ProjectRulesState } from "./useProjectRules";
import { RuleAsk } from "./RuleAsk";
import { RuleRow } from "./RuleRow";

const words = RULE_TEXT;
const REMOTE_TEXT = { loading: words.loading, empty: words.empty, retry: words.retry };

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

function RuleList({ data, state }: { data: ProjectRules; state: ProjectRulesState }) {
  if (data.rules.length === 0 && state.unmapped.length === 0) return <EmptyState title={words.empty} size="sm" />;
  return (
    <ul aria-label={words.listTitle} className="m-0 list-none p-0">
      {data.rules.map((rule) => (
        <RuleRow
          key={rule.id}
          rule={rule}
          others={data.rules}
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

export function RulesPanel({ state }: { state: ProjectRulesState }) {
  const summary = state.rules.state.status === "success" ? words.summary(state.rules.state.data.approved, state.rules.state.data.proposed) : "";
  return (
    <>
      <RuleAsk
        text={state.request}
        pending={state.pending === DRAFTING}
        busy={state.pending !== null}
        onText={state.write}
        onHeard={state.hear}
        onDraft={() => void state.draft()}
      />
      {state.error ? <InlineAlert tone="bad">{state.error}</InlineAlert> : null}
      <Panel aria-label={words.listTitle}>
        <PanelHeader title={words.listTitle} actions={summary ? <span className="text-subhead text-secondary">{summary}</span> : undefined} />
        <RemoteView state={state.rules.state} text={REMOTE_TEXT} onRetry={state.rules.reload}>
          {(data) => <RuleList data={data} state={state} />}
        </RemoteView>
      </Panel>
    </>
  );
}

export function RulesEditor({ projectId }: { projectId: string }) {
  return <RulesPanel state={useProjectRules(projectId)} />;
}
