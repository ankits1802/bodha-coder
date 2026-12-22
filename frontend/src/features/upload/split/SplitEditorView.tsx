"use client";

import type { OpenPdf } from "@/components/shared/pdf-view/pdfFile";
import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { MenuButton } from "@/components/ui/MenuButton";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { useAction } from "@/hooks/useAction";
import { keepSourceWhole, removeSource, splitSource } from "@/lib/api/sources";
import type { SourceDetail } from "@/lib/api/types";
import { SplitDocument } from "./SplitDocument";
import { SPLIT_TEXT } from "./strings";
import { useSplitEditor } from "./useSplitEditor";

const words = SPLIT_TEXT.view;

interface SplitEditorViewProps {
  source: SourceDetail;
  open?: OpenPdf;
  onChanged: (source: SourceDetail) => void;
  onClose: () => void;
}

export function SplitEditorView({ source, open, onChanged, onClose }: SplitEditorViewProps) {
  const editor = useSplitEditor(source);
  const save = useAction((notes: number[][]) => splitSource(source.id, notes, source.revision));
  const whole = useAction(() => keepSourceWhole(source.id, source.revision));
  const remove = useAction(() => removeSource(source.id));
  const pending = save.pending || whole.pending || remove.pending;
  const error = save.error ?? whole.error ?? remove.error;

  async function finish(done: Promise<{ ok: true; value: SourceDetail } | { ok: false }>): Promise<void> {
    const outcome = await done;
    if (outcome.ok) onChanged(outcome.value);
  }

  async function discard(): Promise<void> {
    if ((await remove.run()).ok) onClose();
  }

  const items = [
    { key: "whole", label: words.keepWhole, onSelect: () => void finish(whole.run()) },
    { key: "remove", label: words.remove, onSelect: () => void discard(), tone: "danger" as const },
  ];
  const actions = (
    <>
      <Button onClick={onClose}>{words.back}</Button>
      <MenuButton label={words.actions} items={items} disabled={pending} />
    </>
  );
  return (
    <>
      <SectionHeader title={<span className="wrap-anywhere">{source.file_name}</span>} actions={actions} />
      {source.state === "failed" ? <InlineAlert tone="warn">{words.failed}</InlineAlert> : null}
      <SplitDocument source={source} editor={editor} open={open} />
      <p aria-live="polite" className="sr-only">
        {editor.said}
      </p>
      <div className="sticky bottom-[max(1.25rem,var(--spacing-home))] z-10 flex flex-wrap items-center justify-between gap-4 rounded-float bg-surface/95 py-3 pr-3 pl-5 shadow-float">
        <span className="flex flex-col gap-0.5">
          <span className="font-semibold tabular-nums">{words.summary(source.pages, editor.notes.length)}</span>
          {error ? (
            <span role="alert" className="text-footnote text-bad-text">
              {error}
            </span>
          ) : null}
        </span>
        <Button variant="primary" size="lg" pending={pending} disabled={editor.notes.length === 0} onClick={() => void finish(save.run(editor.notes))}>
          {words.split(editor.notes.length)}
        </Button>
      </div>
    </>
  );
}
