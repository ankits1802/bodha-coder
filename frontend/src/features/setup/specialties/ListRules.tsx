"use client";

import { useState } from "react";
import { RuleParamsForm } from "@/components/shared/project-rules/RuleParamsForm";
import { ruleChips, ruleTitle } from "@/components/shared/project-rules/ruleWords";
import { Button } from "@/components/ui/Button";
import { CodeChip } from "@/components/ui/CodeChip";
import { EmptyState } from "@/components/ui/EmptyState";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { useRowFocus } from "@/hooks/useRowFocus";
import type { RuleParams } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { NewRule } from "./NewRule";
import type { DraftRule } from "./specialtyDraft";
import { SPECIALTY_TEXT } from "./strings";
import type { SpecialtyEditing } from "./useSpecialtyEditing";
import { useUnfinished, type MarkUnfinished } from "./useUnfinished";

const words = SPECIALTY_TEXT.rules;

function Source({ rule }: { rule: DraftRule }) {
  if (!rule.source) return null;
  const text = <span className="text-footnote text-secondary">{rule.source}</span>;
  if (!rule.url) return text;
  return (
    <a href={rule.url} target="_blank" rel="noreferrer" className="text-footnote text-secondary underline underline-offset-2">
      {rule.source}
    </a>
  );
}

interface RowProps {
  rule: DraftRule;
  editing: boolean;
  onParams: (params: RuleParams) => void;
  onRemove: () => void;
  onUnfinished: MarkUnfinished;
}

function Row({ rule, editing, onParams, onRemove, onUnfinished }: RowProps) {
  const [open, setOpen] = useState(false);
  useUnfinished(onUnfinished, rule.key, editing && open);
  const chips = ruleChips(rule, []);
  return (
    <li data-entry={rule.key} className="flex flex-col border-t border-hairline px-inset py-3.5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 flex-[1_1_20rem] flex-col items-start gap-1.5">
          <span className="text-body font-medium">{ruleTitle(rule)}</span>
          {chips.map((chip) => (
            <CodeChip key={chip} code={chip} className="whitespace-normal" />
          ))}
          {rule.needs ? <span className="text-subhead text-secondary">{words.needs(rule.needs)}</span> : null}
          <Source rule={rule} />
        </div>
        {editing ? (
          <div className="flex flex-none gap-1.5">
            <Button size="sm" variant="plain" aria-expanded={open} onClick={() => setOpen(!open)}>
              {words.edit}
            </Button>
            <Button size="sm" variant="plain" data-row-action="" data-row-remove="" onClick={onRemove}>
              {words.remove}
            </Button>
          </div>
        ) : null}
      </div>
      {editing && open ? (
        <RuleParamsForm
          rule={rule}
          pending={false}
          blocked={false}
          onSave={(params) => {
            onParams(params);
            setOpen(false);
          }}
          onCancel={() => setOpen(false)}
        />
      ) : null}
    </li>
  );
}

export function ListRules({ rules, editing }: { rules: readonly DraftRule[]; editing: SpecialtyEditing }) {
  const { tableRef, onClickCapture } = useRowFocus<HTMLDivElement>(rules.map((rule) => rule.key));
  return (
    <Panel aria-label={words.title}>
      <PanelHeader title={words.title} actions={<span className="text-subhead text-secondary tabular-nums">{formatCount(rules.length)}</span>} />
      <div ref={tableRef} tabIndex={-1} onClickCapture={onClickCapture} className="outline-none">
        {rules.length === 0 ? (
          <EmptyState title={words.empty} size="sm" />
        ) : (
          <ul aria-label={words.title} className="m-0 list-none p-0">
            {rules.map((rule) => (
              <Row
                key={rule.key}
                rule={rule}
                editing={editing.open}
                onParams={(params) => editing.changeRule(rule.key, params)}
                onRemove={() => editing.removeRule(rule.key)}
                onUnfinished={editing.markUnfinished}
              />
            ))}
          </ul>
        )}
      </div>
      {editing.open ? <NewRule onDrafted={editing.addRules} onUnfinished={editing.markUnfinished} /> : null}
    </Panel>
  );
}
