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
  pending: boolean;
  onApprove: () => void;
  onEdit: (params: RuleParams) => Promise<boolean>;
  onRemove: () => void;
}

function Standing({ rule, pending, onApprove }: { rule: ProjectRule; pending: boolean; onApprove: () => void }) {
  if (rule.status !== "approved") {
    return (
      <Button size="sm" pending={pending} onClick={onApprove}>
        {words.approve}
      </Button>
    );
  }
  return (
    <span className="flex items-center gap-1.5 text-subhead text-ok-text">
      <CheckMark />
      {words.approved}
    </span>
  );
}

export function RuleRow({ rule, others, pending, onApprove, onEdit, onRemove }: RuleRowProps) {
  const [editing, setEditing] = useState(false);
  const title = ruleTitle(rule);

  async function save(params: RuleParams): Promise<void> {
    if (await onEdit(params)) setEditing(false);
  }

  return (
    <li className="flex flex-col border-t border-hairline px-4.5 py-3.5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-col gap-2">
          <span className="text-headline font-semibold">{title}</span>
          <span className="flex flex-wrap gap-1.5">
            {ruleChips(rule, others).map((chip) => (
              <CodeChip key={chip} code={chip} />
            ))}
          </span>
          <span className="text-footnote text-secondary">{rule.source}</span>
        </div>
        <div className="flex flex-none flex-wrap items-center gap-1.5">
          {rule.status === "approved" ? <span className="text-subhead text-secondary tabular-nums">{words.hits(rule.hits)}</span> : null}
          <Standing rule={rule} pending={pending} onApprove={onApprove} />
          {editable(rule) ? (
            <Button size="sm" variant="plain" aria-expanded={editing} onClick={() => setEditing(!editing)}>
              {words.edit}
            </Button>
          ) : null}
          <Button size="sm" variant="plain" onClick={onRemove}>
            {words.remove}
          </Button>
        </div>
      </div>
      {editing ? <RuleParamsForm rule={rule} pending={pending} onSave={(params) => void save(params)} onCancel={() => setEditing(false)} /> : null}
    </li>
  );
}
