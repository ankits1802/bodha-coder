"use client";

import { useId, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Field } from "@/components/ui/Field";
import { FileButton } from "@/components/ui/FileButton";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { TextArea } from "@/components/ui/Input";
import { useAction } from "@/hooks/useAction";
import { readTextFile } from "@/lib/textFile";

export interface ImportWords {
  title: string;
  csv: string;
  columns: string;
  file: string;
  cancel: string;
  submit: string;
  empty: string;
}

interface ImportDialogProps {
  words: ImportWords;
  run: (csv: string) => Promise<number>;
  onClose: () => void;
  onImported: (count: number) => void;
}

export function ImportDialog({ words, run, onClose, onImported }: ImportDialogProps) {
  const [csv, setCsv] = useState("");
  const [missing, setMissing] = useState(false);
  const upload = useAction(run);
  const formId = useId();

  async function readFile([file]: File[]): Promise<void> {
    if (!file) return;
    setCsv(await readTextFile(file));
    setMissing(false);
  }

  async function submit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    if (!csv.trim()) {
      setMissing(true);
      return;
    }
    const outcome = await upload.run(csv);
    if (outcome.ok) onImported(outcome.value);
  }

  return (
    <Dialog
      open
      onClose={onClose}
      size="lg"
      title={words.title}
      footer={
        <>
          <Button onClick={onClose}>{words.cancel}</Button>
          <Button type="submit" form={formId} variant="primary" pending={upload.pending}>
            {words.submit}
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} className="flex flex-col gap-4">
        <Field label={words.csv} hint={words.columns} error={missing ? words.empty : null}>
          {(control) => (
            <TextArea
              {...control}
              rows={8}
              value={csv}
              onChange={(event) => setCsv(event.target.value)}
              className="tabular-nums"
            />
          )}
        </Field>
        <div>
          <FileButton label={words.file} accept=".csv,text/csv" onFiles={(files) => void readFile(files)} />
        </div>
        {upload.error ? <InlineAlert tone="bad">{upload.error}</InlineAlert> : null}
      </form>
    </Dialog>
  );
}
