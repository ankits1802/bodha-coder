import { Select } from "@/components/ui/Select";
import type { PayerOption } from "@/lib/api/types";
import { UPLOAD_TEXT } from "../strings";
import type { UploadEntry } from "../uploadEntries";
import { payerOptions } from "../uploadPayers";

interface FilePayerSelectProps {
  entry: UploadEntry;
  name: string;
  payers: PayerOption[];
  onPayer: (id: string, payerId: string) => void;
}

export function FilePayerSelect({ entry, name, payers, onPayer }: FilePayerSelectProps) {
  return (
    <Select
      label={UPLOAD_TEXT.row.payerLabel(name)}
      value={entry.payerId}
      options={payerOptions(payers, entry.suggestedPayer)}
      onChange={(payerId) => onPayer(entry.id, payerId)}
    />
  );
}
