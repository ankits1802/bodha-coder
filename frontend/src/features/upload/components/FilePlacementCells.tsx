import type { ReactNode } from "react";
import { DatePicker } from "@/components/ui/DatePicker";
import { Select } from "@/components/ui/Select";
import { Td } from "@/components/ui/Table";
import { usePracticeToday } from "@/hooks/usePracticeToday";
import { UPLOAD_TEXT } from "../strings";
import type { Placement, References, UploadEntry } from "../uploadEntries";
import { placeOptions, providerOptions } from "./placementOptions";
import { fieldId } from "./rowFields";

interface FilePlacementCellsProps {
  entry: UploadEntry;
  name: string;
  references: References;
  onPlace: (id: string, change: Partial<Placement>) => void;
  children?: ReactNode;
}

export function FilePlacementCells({ entry, name, references, onPlace, children }: FilePlacementCellsProps) {
  const words = UPLOAD_TEXT.row;
  const today = usePracticeToday();
  return (
    <>
      <Td part="field" className="align-top">
        <div className="w-34">
          <Select
            id={fieldId(entry.id, "providerId")}
            label={words.providerLabel(name)}
            value={entry.providerId}
            options={providerOptions(references.providers, words.chooseProvider)}
            onChange={(providerId) => onPlace(entry.id, { providerId })}
          />
        </div>
      </Td>
      <Td part="field" className="align-top">
        <div className="w-36">
          <DatePicker
            id={fieldId(entry.id, "serviceDate")}
            label={words.dateLabel(name)}
            value={entry.serviceDate || null}
            max={today}
            today={today}
            onChange={(day) => onPlace(entry.id, { serviceDate: day ?? "" })}
            onUnread={() => onPlace(entry.id, { serviceDate: "" })}
          />
        </div>
      </Td>
      <Td part="field" className="align-top">
        <div className="flex w-32 flex-col gap-2">
          <Select
            id={fieldId(entry.id, "placeCode")}
            label={words.placeLabel(name)}
            value={entry.placeCode}
            options={placeOptions(references.places, words.choosePlace)}
            onChange={(placeCode) => onPlace(entry.id, { placeCode })}
          />
          {children}
        </div>
      </Td>
    </>
  );
}
