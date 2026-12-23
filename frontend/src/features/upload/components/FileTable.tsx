import { SHARED_TEXT } from "@/components/shared/strings";
import { Pager } from "@/components/ui/Pager";
import { Table, Th } from "@/components/ui/Table";
import { useRowFocus } from "@/hooks/useRowFocus";
import { UPLOAD_TEXT } from "../strings";
import type { References, UploadEntry } from "../uploadEntries";
import { FileRow, type FileRowActions } from "./FileRow";
import { FileSummary } from "./FileSummary";

export const FILE_PAGE_SIZE = 50;

export function filePageOf(index: number): number {
  return Math.max(0, Math.floor(index / FILE_PAGE_SIZE));
}

interface FileTableProps extends FileRowActions {
  entries: UploadEntry[];
  references: References;
  reading: number;
  page: number;
  onPage: (page: number) => void;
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

export function FileTable({ entries, references, reading, page, onPage, onConfirmAll, ...actions }: FileTableProps) {
  const words = UPLOAD_TEXT.table;
  const placeLines = references.payers.length > 0 ? [words.place, words.payer] : [words.place];
  const shownPage = Math.min(page, filePageOf(entries.length - 1));
  const offset = shownPage * FILE_PAGE_SIZE;
  const rows = entries.slice(offset, offset + FILE_PAGE_SIZE);
  const { tableRef, onClickCapture } = useRowFocus(rows.map((entry) => entry.id));
  return (
    <section
      ref={tableRef}
      aria-label={UPLOAD_TEXT.files.label}
      tabIndex={-1}
      onClickCapture={onClickCapture}
      className="overflow-hidden rounded-panel bg-surface shadow-panel outline-none"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-separator px-4 py-3.5">
        <FileSummary entries={entries} reading={reading} onConfirmAll={onConfirmAll} />
        <Pager
          offset={offset}
          pageSize={FILE_PAGE_SIZE}
          shown={rows.length}
          total={entries.length}
          text={SHARED_TEXT.pager}
          onOffset={(next) => onPage(filePageOf(next))}
        />
      </div>
      <Table label={UPLOAD_TEXT.files.label} minWidth="lg" stacked>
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
          {rows.map((entry) => (
            <FileRow key={entry.id} entry={entry} references={references} {...actions} />
          ))}
        </tbody>
      </Table>
    </section>
  );
}
