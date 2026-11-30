"use client";

import { useState } from "react";
import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { useAction } from "@/hooks/useAction";
import type { Checks } from "@/lib/api/types";
import { CheckToggles } from "./CheckToggles";
import { sameChecks, withAllChecks, type LockedChecks } from "./checkList";
import { CHECK_TEXT } from "./strings";

interface ChecksEditorProps {
  checks: Checks;
  locked: LockedChecks;
  save: (checks: Checks) => Promise<void>;
  onSaved: () => void;
}

export function ChecksEditor({ checks, locked, save, onSaved }: ChecksEditorProps) {
  const [draft, setDraft] = useState<Checks>(() => withAllChecks(checks));
  const [saved, setSaved] = useState(false);
  const saving = useAction(save);
  const dirty = !sameChecks(draft, withAllChecks(checks));

  async function submit(): Promise<void> {
    const outcome = await saving.run(draft);
    if (!outcome.ok) return;
    setSaved(true);
    onSaved();
  }

  return (
    <Panel aria-label={CHECK_TEXT.title}>
      <PanelHeader title={CHECK_TEXT.title} />
      <CheckToggles
        checks={draft}
        locked={locked}
        onChange={(key, on) => {
          setSaved(false);
          setDraft((current) => ({ ...current, [key]: on }));
        }}
      />
      <div className="flex flex-wrap items-center justify-end gap-3 border-t border-hairline px-4 py-3">
        {saving.error ? <InlineAlert tone="bad">{saving.error}</InlineAlert> : null}
        {saved && !dirty ? (
          <span role="status" className="text-subhead text-secondary">
            {CHECK_TEXT.saved}
          </span>
        ) : null}
        <Button pending={saving.pending} disabled={!dirty} onClick={() => void submit()}>
          {CHECK_TEXT.save}
        </Button>
      </div>
    </Panel>
  );
}
