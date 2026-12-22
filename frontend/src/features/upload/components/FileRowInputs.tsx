import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { Td } from "@/components/ui/Table";
import { VISIT_TYPES } from "@/lib/labels";
import { UPLOAD_TEXT } from "../strings";
import { billedText, fromNote, invalidCodes, type EntryEdit, type UploadEntry } from "../uploadEntries";
import { fieldId } from "./rowFields";

interface FileRowInputsProps {
  entry: UploadEntry;
  name: string;
  onUpdate: (id: string, change: EntryEdit) => void;
}

export function FileRowInputs({ entry, name, onUpdate }: FileRowInputsProps) {
  const words = UPLOAD_TEXT.row;
  const invalid = invalidCodes(entry);
  const errorId = `${entry.id}-error`;
  return (
    <Td part="field" className="align-top">
      <div className="flex w-32 flex-col gap-2">
        <Input
          id={fieldId(entry.id, "billed")}
          aria-label={words.billedLabel(name)}
          aria-invalid={invalid.length > 0 ? true : undefined}
          aria-describedby={invalid.length > 0 ? errorId : undefined}
          value={billedText(entry)}
          placeholder={words.optional}
          onChange={(event) => onUpdate(entry.id, { billed: event.target.value })}
          className="font-medium tabular-nums"
        />
        {fromNote(entry) ? <span className="text-footnote text-secondary">{words.fromNote}</span> : null}
        {invalid.length > 0 ? (
          <span id={errorId} className="text-footnote break-words text-bad-text">
            {words.invalid(invalid.join(", "))}
          </span>
        ) : null}
        <Select
          label={words.visitLabel(name)}
          value={entry.visitType ?? ""}
          options={[{ value: "", label: words.automatic }, ...VISIT_TYPES.map((type) => ({ value: type, label: type }))]}
          onChange={(visitType) => onUpdate(entry.id, { visitType: visitType || null })}
        />
      </div>
    </Td>
  );
}
