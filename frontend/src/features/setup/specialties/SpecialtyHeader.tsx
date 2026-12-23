"use client";

import { useState } from "react";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Panel } from "@/components/ui/Panel";
import { Select } from "@/components/ui/Select";
import type { SpecialtyList } from "@/lib/api/types";
import { SPECIALTY_TEXT } from "./strings";
import type { SpecialtyEditing } from "./useSpecialtyEditing";

const words = SPECIALTY_TEXT;
const WHOLE_PRACTICE = "";

interface SpecialtyHeaderProps {
  list: SpecialtyList;
  editing: SpecialtyEditing;
  onScope: (providerId: string | null) => void;
}

function Actions({ list, editing, onRestore }: { list: SpecialtyList; editing: SpecialtyEditing; onRestore: () => void }) {
  if (editing.draft !== null) {
    return (
      <>
        <Button variant="plain" disabled={editing.pending} onClick={editing.cancel}>
          {words.cancel}
        </Button>
        <Button variant="primary" pending={editing.pending} disabled={editing.unfinished} onClick={() => void editing.save()}>
          {words.save}
        </Button>
      </>
    );
  }
  return (
    <>
      {list.state === "edited" ? (
        <Button variant="plain" onClick={onRestore}>
          {list.provider_id === null ? words.restore : words.followPractice}
        </Button>
      ) : null}
      <Button onClick={editing.startOver}>{words.scratch}</Button>
      <Button variant="primary" onClick={editing.edit}>
        {list.state === "preset" ? words.edit : words.editList}
      </Button>
    </>
  );
}

function Scope({ list, disabled, onScope }: { list: SpecialtyList; disabled: boolean; onScope: (providerId: string | null) => void }) {
  if (list.providers.length === 0) return null;
  const options = [{ value: WHOLE_PRACTICE, label: words.wholePractice }, ...list.providers.map((item) => ({ value: item.id, label: item.name }))];
  return (
    <Select
      variant="filter"
      label={words.appliesTo}
      value={list.provider_id ?? WHOLE_PRACTICE}
      options={options}
      disabled={disabled}
      onChange={(value) => onScope(value || null)}
    />
  );
}

function Reload({ onReload }: { onReload: () => void }) {
  return (
    <Button size="sm" onClick={onReload}>
      {words.reload}
    </Button>
  );
}

export function SpecialtyHeader({ list, editing, onScope }: SpecialtyHeaderProps) {
  const [asking, setAsking] = useState(false);
  return (
    <Panel inset="card" className={`flex flex-col gap-3 ${editing.draft === null ? "" : "lg:sticky lg:top-3 lg:z-10"}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-1">
          <h2 className="m-0 text-title3 font-semibold">{list.name}</h2>
          <span className="text-subhead text-secondary">{words.states[list.state]}</span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Scope list={list} disabled={editing.draft !== null} onScope={onScope} />
          <Actions list={list} editing={editing} onRestore={() => setAsking(true)} />
        </div>
      </div>
      {editing.open && editing.unfinished ? <span className="text-footnote text-secondary">{words.unfinished}</span> : null}
      {editing.error && !asking ? (
        <InlineAlert tone="bad" action={editing.outdated ? <Reload onReload={editing.reload} /> : undefined}>
          {editing.error}
        </InlineAlert>
      ) : null}
      <ConfirmDialog
        open={asking}
        title={words.restoreTitle(list.name)}
        description={words.restoreText}
        confirmLabel={list.provider_id === null ? words.restore : words.followPractice}
        cancelLabel={words.cancel}
        pending={editing.pending}
        error={editing.error}
        onConfirm={() => void editing.restore().then((done) => setAsking(!done))}
        onClose={() => setAsking(false)}
      />
    </Panel>
  );
}
