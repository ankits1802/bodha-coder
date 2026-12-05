import { Table, Th } from "@/components/ui/Table";
import { UPLOAD_TEXT } from "../strings";
import type { References, UploadEntry } from "../uploadEntries";
import { FileRow, type FileRowActions } from "./FileRow";
import { FileSummary } from "./FileSummary";

interface FileTableProps extends FileRowActions {
  entries: UploadEntry[];
  references: References;
  previewing: boolean;
  onConfirmAll: () => void;
}

function Lines({ lines }: { lines: string[] }) {
  return (
    <>
      {lines.map((line) => (
        <span key={line} className="block">
          {line}
        </span>
      ))}
    </>
  );
}

export function FileTable({ entries, references, previewing, onConfirmAll, ...actions }: FileTableProps) {
  const words = UPLOAD_TEXT.table;
  const placeLines = references.payers.length > 0 ? [words.place, words.payer] : [words.place];
  return (
    <section aria-label={UPLOAD_TEXT.files.label} className="overflow-hidden rounded-panel bg-surface shadow-panel">
      <div className="border-b border-separator px-4 py-3.5">
        <FileSummary entries={entries} previewing={previewing} onConfirmAll={onConfirmAll} />
      </div>
      <Table label={UPLOAD_TEXT.files.label} minWidth="lg">
        <thead>
          <tr>
            <Th>{words.patient}</Th>
            <Th>{words.provider}</Th>
            <Th>{words.date}</Th>
            <Th>
              <Lines lines={placeLines} />
            </Th>
            <Th>
              <Lines lines={[words.billed, words.visitType]} />
            </Th>
            <Th>{words.status}</Th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => (
            <FileRow key={entry.id} entry={entry} references={references} {...actions} />
          ))}
        </tbody>
      </Table>
    </section>
  );
}
