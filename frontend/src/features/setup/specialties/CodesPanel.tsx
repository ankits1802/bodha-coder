"use client";

import { useState } from "react";
import { CodesInput } from "@/components/shared/project-rules/CodesInput";
import { Button } from "@/components/ui/Button";
import { CrossMark } from "@/components/ui/CrossMark";
import { EmptyState } from "@/components/ui/EmptyState";
import { Field } from "@/components/ui/Field";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { useRowFocus } from "@/hooks/useRowFocus";
import type { ListedCode } from "@/lib/api/types";
import { formatCount } from "@/lib/format";
import { SPECIALTY_TEXT } from "./strings";
import { useUnfinished, type MarkUnfinished } from "./useUnfinished";

const words = SPECIALTY_TEXT.codes;

interface CodesPanelProps {
  codes: readonly ListedCode[];
  editing: boolean;
  onAdd: (typed: string) => void;
  onRemove: (code: string) => void;
  onUnfinished: MarkUnfinished;
}

function Chip({ item, onRemove }: { item: ListedCode; onRemove: (() => void) | null }) {
  return (
    <li data-entry={item.code} className="flex max-w-full items-center gap-1.5 rounded-chip bg-chip px-2 py-1 text-footnote">
      <span className="font-semibold tabular-nums">{item.code}</span>
      {item.label ? <span className="min-w-0 text-secondary">{item.label}</span> : null}
      {onRemove ? (
        <button
          type="button"
          data-row-action=""
          data-row-remove=""
          aria-label={words.remove(item.code)}
          onClick={onRemove}
          className="flex size-6 flex-none cursor-pointer items-center justify-center rounded-full border-0 bg-transparent text-secondary hover:text-label pointer-coarse:size-9"
        >
          <CrossMark size={10} />
        </button>
      ) : null}
    </li>
  );
}

function NewCodes({ onAdd, onUnfinished }: Pick<CodesPanelProps, "onAdd" | "onUnfinished">) {
  const [typed, setTyped] = useState("");
  useUnfinished(onUnfinished, "codes", typed.trim() !== "");
  return (
    <form
      className="flex flex-wrap items-end gap-2 border-t border-hairline px-inset pt-3 pb-4"
      onSubmit={(event) => {
        event.preventDefault();
        onAdd(typed);
        setTyped("");
      }}
    >
      <Field label={words.field} className="min-w-0 flex-[1_1_12rem] sm:max-w-70">
        {(control) => <CodesInput {...control} value={typed} onChange={setTyped} />}
      </Field>
      <Button type="submit" disabled={!typed.trim()}>
        {words.add}
      </Button>
    </form>
  );
}

export function CodesPanel({ codes, editing, onAdd, onRemove, onUnfinished }: CodesPanelProps) {
  const { tableRef, onClickCapture } = useRowFocus<HTMLDivElement>(codes.map((item) => item.code));
  return (
    <Panel aria-label={words.title}>
      <PanelHeader title={words.title} actions={<span className="text-subhead text-secondary tabular-nums">{formatCount(codes.length)}</span>} />
      <div ref={tableRef} tabIndex={-1} onClickCapture={onClickCapture} className="outline-none">
        {codes.length === 0 ? (
          <EmptyState title={words.empty} size="sm" />
        ) : (
          <ul aria-label={words.title} className="m-0 flex max-h-100 list-none flex-wrap gap-1.5 overflow-y-auto px-inset pt-0 pb-4">
            {codes.map((item) => (
              <Chip key={item.code} item={item} onRemove={editing ? () => onRemove(item.code) : null} />
            ))}
          </ul>
        )}
      </div>
      {editing ? <NewCodes onAdd={onAdd} onUnfinished={onUnfinished} /> : null}
    </Panel>
  );
}
