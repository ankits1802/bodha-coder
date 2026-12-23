"use client";

import { useId } from "react";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import type { ProjectRule } from "@/lib/api/types";
import { RuleChips, RuleCounts } from "./RuleRow";
import { RULE_TEXT } from "./strings";
import { ruleTitle } from "./ruleWords";

const words = RULE_TEXT;
const IN_FORCE: readonly ProjectRule["status"][] = ["approved", "excluded"];

export function practiceCopies(rules: readonly ProjectRule[]): ProjectRule[] {
  return rules.filter((rule) => rule.practice_rule_id !== null && IN_FORCE.includes(rule.status));
}

export function presetCopies(rules: readonly ProjectRule[]): ProjectRule[] {
  return rules.filter((rule) => rule.preset_rule !== null && IN_FORCE.includes(rule.status));
}

interface PracticeRuleRowProps {
  rule: ProjectRule;
  others: readonly ProjectRule[];
  busy: boolean;
  onChange: (checked: boolean) => void;
}

function PracticeRuleRow({ rule, others, busy, onChange }: PracticeRuleRowProps) {
  const checked = rule.status === "approved";
  const id = useId();
  return (
    <li className="flex items-start justify-between gap-3 border-t border-hairline px-4.5 py-3">
      <div className="flex min-w-0 items-start gap-3">
        <input
          id={id}
          type="checkbox"
          className="mt-0.5 size-4 flex-none accent-label"
          checked={checked}
          disabled={busy}
          onChange={(event) => onChange(event.target.checked)}
        />
        <div className="flex min-w-0 flex-col gap-1.5">
          <label htmlFor={id} className={checked ? "text-body" : "text-body text-secondary"}>
            {ruleTitle(rule)}
          </label>
          <RuleChips rule={rule} others={others} />
        </div>
      </div>
      <RuleCounts rule={rule} />
    </li>
  );
}

interface PracticeRuleGroupProps {
  title?: string;
  rules: readonly ProjectRule[];
  busy: boolean;
  onInclude: (ruleId: string) => void;
  onExclude: (ruleId: string) => void;
}

export function PracticeRuleGroup({ title = words.practice.title, rules, busy, onInclude, onExclude }: PracticeRuleGroupProps) {
  return (
    <Panel aria-label={title}>
      <PanelHeader title={title} />
      <ul aria-label={title} className="m-0 list-none p-0">
        {rules.map((rule) => (
          <PracticeRuleRow
            key={rule.id}
            rule={rule}
            others={rules}
            busy={busy}
            onChange={(checked) => (checked ? onInclude(rule.id) : onExclude(rule.id))}
          />
        ))}
      </ul>
    </Panel>
  );
}
