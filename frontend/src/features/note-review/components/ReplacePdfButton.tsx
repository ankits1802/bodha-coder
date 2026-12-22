"use client";

import { useRef, useState, type ReactNode } from "react";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { Button } from "@/components/ui/Button";
import { useAction } from "@/hooks/useAction";
import { replaceNoteDocument } from "@/lib/api/notes";
import { NOTE_FILE_ACCEPT, isNoteFile } from "@/lib/noteFiles";
import { REVIEW_TEXT } from "../strings";

export interface ReplacePdf {
  noteId: string;
  onReplaced: () => void;
}

interface ReplacePdfProps extends ReplacePdf {
  children: (choose: () => void) => ReactNode;
}

export function ReplacePdfPicker({ noteId, onReplaced, children }: ReplacePdfProps) {
  const input = useRef<HTMLInputElement>(null);
  const [chosen, setChosen] = useState<File | null>(null);
  const replace = useAction(replaceNoteDocument);
  const words = REVIEW_TEXT.replacePdf;

  function pick(files: FileList | null): void {
    const file = files?.[0] ?? null;
    if (input.current) input.current.value = "";
    if (!file || !isNoteFile(file)) return;
    replace.clearError();
    setChosen(file);
  }

  async function confirm(): Promise<void> {
    if (!chosen) return;
    const outcome = await replace.run(noteId, chosen);
    if (!outcome.ok) return;
    setChosen(null);
    onReplaced();
  }

  return (
    <>
      <input
        ref={input}
        type="file"
        accept={NOTE_FILE_ACCEPT}
        aria-label={words.chooseLabel}
        tabIndex={-1}
        className="sr-only"
        onChange={(event) => pick(event.target.files)}
      />
      {children(() => input.current?.click())}
      <ConfirmDialog
        open={chosen !== null}
        title={chosen ? words.title(chosen.name) : ""}
        confirmLabel={words.confirm}
        cancelLabel={words.cancel}
        destructive
        pending={replace.pending}
        error={replace.error}
        onConfirm={() => void confirm()}
        onClose={() => setChosen(null)}
      />
    </>
  );
}

export function ReplacePdfButton(props: ReplacePdf) {
  return <ReplacePdfPicker {...props}>{(choose) => <Button onClick={choose}>{REVIEW_TEXT.replacePdf.open}</Button>}</ReplacePdfPicker>;
}
