"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { CheckMark } from "@/components/ui/CheckMark";
import { CodeChip } from "@/components/ui/CodeChip";
import type { ProjectRule, RuleParams } from "@/lib/api/types";
import { RULE_TEXT } from "./strings";
import { editable, ruleChips, ruleTitle } from "./ruleWords";
import { RuleParamsForm } from "./RuleParamsForm";

const words = RULE_TEXT;

interface RuleRowProps {
  rule: ProjectRule;
  others: readonly ProjectRule[];
  counted?: boolean;
  pending: boolean;
  busy: boolean;
  onApprove: () => void;
  onEdit: (params: RuleParams) => Promise<boolean>;
  onRemove: () => void;
}

function Standing({ rule, pending, busy, onApprove }: { rule: ProjectRule; pending: boolean; busy: boolean; onApprove: () => void }) {
  if (rule.status === "approved") {
    return (
      <span className="flex items-center gap-1.5 text-subhead text-ok-text">
        <CheckMark />
        {words.approved}
      </span>
    );
  }
  if (rule.part_of.length > 0) return <span className="text-subhead text-secondary">{words.partOf}</span>;
  return (
    <Button size="sm" pending={pending} disabled={busy && !pending} onClick={onApprove}>
      {words.approve}
    </Button>
  );
}

export function RuleCounts({ rule }: { rule: ProjectRule }) {
  if (rule.status !== "approved") return null;
  return (
    <span className="flex flex-col items-end text-subhead text-secondary tabular-nums">
      <span>{words.hits(rule.hits)}</span>
      {rule.unchecked > 0 ? <span className="text-footnote">{words.unchecked(rule.unchecked)}</span> : null}
    </span>
  );
}

export function RuleChips({ rule, others }: { rule: ProjectRule; others: readonly ProjectRule[] }) {
  const chips = ruleChips(rule, others);
  if (chips.length === 0) return null;
  return (
    <span className="flex flex-wrap gap-1.5">
      {chips.map((chip) => (
        <CodeChip key={chip} code={chip} />
      ))}
    </span>
  );
}

export function RuleRow({ rule, others, counted = true, pending, busy, onApprove, onEdit, onRemove }: RuleRowProps) {
  const [editing, setEditing] = useState(false);
  const idle = busy && !pending;

  async function save(params: RuleParams): Promise<void> {
    if (await onEdit(params)) setEditing(false);
  }

  return (
    <li className="flex flex-col border-t border-hairline px-4.5 py-3.5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-2">
          <span className="text-headline font-semibold">{ruleTitle(rule)}</span>
          <RuleChips rule={rule} others={others} />
          <span className="text-footnote text-secondary">{rule.source}</span>
        </div>
        <div className="flex flex-none flex-wrap items-center gap-1.5">
          {counted ? <RuleCounts rule={rule} /> : null}
          <Standing rule={rule} pending={pending} busy={busy} onApprove={onApprove} />
          {editable(rule) ? (
            <Button size="sm" variant="plain" disabled={busy} aria-expanded={editing} onClick={() => setEditing(!editing)}>
              {words.edit}
            </Button>
          ) : null}
          {rule.part_of.length === 0 ? (
            <Button size="sm" variant="plain" disabled={busy} onClick={onRemove}>
              {words.remove}
            </Button>
          ) : null}
        </div>
      </div>
      {editing ? <RuleParamsForm rule={rule} pending={pending} blocked={idle} onSave={(params) => void save(params)} onCancel={() => setEditing(false)} /> : null}
    </li>
  );
}
