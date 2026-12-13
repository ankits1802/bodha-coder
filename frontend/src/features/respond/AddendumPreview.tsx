import { Field } from "@/components/ui/Field";
import { TextArea } from "@/components/ui/Input";
import { Panel } from "@/components/ui/Panel";
import { TextButton } from "@/components/ui/TextButton";
import { previewBody, previewHeader } from "./answers";
import type { SaveState } from "./providerSession";
import { RESPOND_TEXT } from "./strings";

interface AddendumPreviewProps {
  preview: string | null;
  wording: string | null;
  saveState: SaveState;
  addsNothing?: boolean;
  onWording: (wording: string | null) => void;
}

const SAVE_WORDS: Record<SaveState, string | null> = {
  idle: null,
  saving: RESPOND_TEXT.saving,
  saved: RESPOND_TEXT.saved,
  failed: RESPOND_TEXT.notSaved,
};

function Wording({ preview, wording, addsNothing = false, onWording }: Omit<AddendumPreviewProps, "saveState">) {
  if (preview === null && wording === null) {
    return <p className="m-0 text-body text-secondary">{addsNothing ? RESPOND_TEXT.nothingAdded : RESPOND_TEXT.previewEmpty}</p>;
  }
  if (wording === null) {
    return (
      <>
        <p aria-live="polite" className="m-0 text-body-lg whitespace-pre-wrap">
          {preview}
        </p>
        <TextButton className="self-start" onClick={() => onWording(previewBody(preview))}>
          {RESPOND_TEXT.editWording}
        </TextButton>
      </>
    );
  }
  return (
    <>
      {preview ? <p className="m-0 text-body-lg">{previewHeader(preview)}</p> : null}
      <Field label={RESPOND_TEXT.wordingLabel}>
        {(control) => <TextArea {...control} rows={5} value={wording} onChange={(event) => onWording(event.target.value)} />}
      </Field>
      <TextButton className="self-start" onClick={() => onWording(null)}>
        {RESPOND_TEXT.useAnswers}
      </TextButton>
    </>
  );
}

export function AddendumPreview({ preview, wording, saveState, addsNothing, onWording }: AddendumPreviewProps) {
  const saveWord = SAVE_WORDS[saveState];
  return (
    <Panel aria-label={RESPOND_TEXT.previewTitle} inset="card" className="flex flex-col gap-3">
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="m-0 font-sans text-caption font-semibold text-tertiary">{RESPOND_TEXT.previewTitle}</h3>
        <span role="status" className="text-footnote text-secondary">
          {saveWord}
        </span>
      </div>
      <Wording preview={preview} wording={wording} addsNothing={addsNothing} onWording={onWording} />
    </Panel>
  );
}
