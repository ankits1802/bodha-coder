"use client";

import { Panel, PanelHeader } from "@/components/ui/Panel";
import type { ProjectRule } from "@/lib/api/types";
import { RULE_TEXT } from "./strings";
import { ruleTitle } from "./ruleWords";

const words = RULE_TEXT;
const IN_FORCE: readonly ProjectRule["status"][] = ["approved", "excluded"];

export function practiceCopies(rules: readonly ProjectRule[]): ProjectRule[] {
  return rules.filter((rule) => rule.practice_rule_id !== null && IN_FORCE.includes(rule.status));
}

interface PracticeRuleRowProps {
  rule: ProjectRule;
  busy: boolean;
  onChange: (checked: boolean) => void;
}

function PracticeRuleRow({ rule, busy, onChange }: PracticeRuleRowProps) {
  const checked = rule.status === "approved";
  return (
    <li className="flex items-center justify-between gap-3 border-t border-hairline px-4.5 py-3">
      <label className="flex min-w-0 items-center gap-3">
        <input
          type="checkbox"
          className="size-4 flex-none accent-label"
          checked={checked}
          disabled={busy}
          onChange={(event) => onChange(event.target.checked)}
        />
        <span className={checked ? "text-body" : "text-body text-secondary"}>{ruleTitle(rule)}</span>
      </label>
      <span className="flex-none text-subhead text-secondary tabular-nums">{words.hits(rule.hits)}</span>
    </li>
  );
}

interface PracticeRuleGroupProps {
  rules: readonly ProjectRule[];
  busy: boolean;
  onInclude: (ruleId: string) => void;
  onExclude: (ruleId: string) => void;
}

export function PracticeRuleGroup({ rules, busy, onInclude, onExclude }: PracticeRuleGroupProps) {
  return (
    <Panel aria-label={words.practice.title}>
      <PanelHeader title={words.practice.title} />
      <ul aria-label={words.practice.title} className="m-0 list-none p-0">
        {rules.map((rule) => (
          <PracticeRuleRow
            key={rule.id}
            rule={rule}
            busy={busy}
            onChange={(checked) => (checked ? onInclude(rule.id) : onExclude(rule.id))}
          />
        ))}
      </ul>
    </Panel>
  );
}
