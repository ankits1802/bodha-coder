import Link from "next/link";
import { Td, Tr } from "@/components/ui/Table";
import { pageRuns } from "@/lib/pageRuns";
import { notePath } from "@/lib/paths";
import { canReach } from "@/lib/roles";
import { useSession } from "@/lib/session/useSession";
import { SPLIT_TEXT } from "../split/strings";
import { UPLOAD_TEXT } from "../strings";
import { entryStatus, isLeftOut, sameVisitOf, type EntryEdit, type EntryStatus, type Placement, type References, type UploadEntry } from "../uploadEntries";
import { FilePayerSelect } from "./FilePayerSelect";
import { FilePlacementCells } from "./FilePlacementCells";
import { FileRowInputs } from "./FileRowInputs";
import { FileStatusCell } from "./FileStatusCell";

export interface FileRowActions {
  onUpdate: (id: string, change: EntryEdit) => void;
  onPlace: (id: string, change: Partial<Placement>) => void;
  onPayer: (id: string, payerId: string) => void;
  onConfirm: (id: string) => void;
  onSplit: (id: string) => void;
  onRemove: (id: string) => void;
  splitPending?: boolean;
}

interface FileRowProps extends FileRowActions {
  entry: UploadEntry;
  references: References;
}

const EDITABLE_COLUMNS = 4;
const EDITABLE_LEFT_OUT: readonly EntryStatus[] = ["sameVisit", "noCodeSet"];

function SameVisitNote({ entry }: { entry: UploadEntry }) {
  const { user } = useSession();
  const held = sameVisitOf(entry);
  return (
    <Td className="align-top text-secondary">
      {held?.note_id && held.file_name ? (
        <>
          {UPLOAD_TEXT.row.sameVisitAs}{" "}
          {canReach(user, "queue") ? (
            <Link href={notePath(held.note_id)} className="font-medium wrap-anywhere text-label underline underline-offset-2">
              {held.file_name}
            </Link>
          ) : (
            <span className="font-medium wrap-anywhere text-label">{held.file_name}</span>
          )}
        </>
      ) : null}
    </Td>
  );
}

function LeftOutCell({ entry, status }: { entry: UploadEntry; status: EntryStatus }) {
  if (status === "refused") {
    return (
      <Td colSpan={EDITABLE_COLUMNS} className="align-top break-words text-bad-text">
        {entry.refusal}
      </Td>
    );
  }
  return (
    <Td colSpan={EDITABLE_COLUMNS} className="align-top text-secondary">
      {status === "duplicate" ? UPLOAD_TEXT.row.sameAsAbove : null}
    </Td>
  );
}

function PlacedCells({ entry, status, references, onPlace, onPayer, onUpdate }: FileRowProps & { status: EntryStatus }) {
  const name = entry.patientName ?? entry.file.name;
  return (
    <>
      <FilePlacementCells entry={entry} name={name} references={references} onPlace={onPlace}>
        {references.payers.length > 0 ? <FilePayerSelect entry={entry} name={name} payers={references.payers} onPayer={onPayer} /> : null}
      </FilePlacementCells>
      {status === "sameVisit" ? <SameVisitNote entry={entry} /> : <FileRowInputs entry={entry} name={name} onUpdate={onUpdate} />}
    </>
  );
}

function captionOf(entry: UploadEntry): string {
  const { part } = entry;
  return part ? SPLIT_TEXT.row.partOf(pageRuns(part.pages), part.pages.length, part.original) : entry.file.name;
}

export function FileRow(props: FileRowProps) {
  const { entry, onUpdate, onConfirm, onSplit, onRemove, splitPending = false } = props;
  const words = UPLOAD_TEXT.row;
  const status = entryStatus(entry);
  return (
    <Tr data-entry={entry.id}>
      <Td part="title" className="min-w-28 align-top">
        <span className={`block font-medium break-words ${entry.patientName ? "" : "text-secondary"}`}>
          {entry.patientName ?? words.readFromNote}
        </span>
        <span className="mt-0.5 block text-caption wrap-anywhere text-tertiary">{captionOf(entry)}</span>
      </Td>
      {isLeftOut(status) && !EDITABLE_LEFT_OUT.includes(status) ? <LeftOutCell entry={entry} status={status} /> : <PlacedCells {...props} status={status} />}
      <FileStatusCell
        entry={entry}
        splitPending={splitPending}
        onKeep={(id) => onUpdate(id, { keep: true })}
        onUploadAnyway={(id) => onUpdate(id, { uploadAnyway: true })}
        onConfirm={onConfirm}
        onSplit={onSplit}
        onRemove={onRemove}
      />
    </Tr>
  );
}
