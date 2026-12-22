import { Panel, PanelHeader } from "@/components/ui/Panel";
import { StatusDot } from "@/components/ui/StatusDot";
import { FOLDER_TONES, areMonths, folderState, folderSummaries, leftOutTotals, type FolderState, type FolderSummary } from "../projectFolders";
import { PROJECT_UPLOAD_TEXT } from "../projectStrings";
import type { UploadEntry } from "../uploadEntries";
import type { GoogleDrive } from "../useGoogleDrive";
import { FilePicker } from "./FilePicker";
import { DriveButton } from "./GoogleDrive";

const words = PROJECT_UPLOAD_TEXT.files;

interface ProjectFilesProps {
  entries: UploadEntry[];
  codes: readonly string[] | null;
  onFiles: (files: File[]) => void;
  drive?: GoogleDrive;
}

function stateLabel(state: FolderState): string {
  if (state.kind === "reading" || state.kind === "ready") return words.states[state.kind];
  return words.states[state.kind](state.count);
}

function FolderRow({ summary }: { summary: FolderSummary }) {
  const state = folderState(summary);
  return (
    <li className="grid grid-cols-[minmax(0,1fr)_auto_auto] items-center gap-4 border-t border-hairline py-3">
      <span className="min-w-0 truncate font-medium">{summary.name || words.looseFiles}</span>
      <span className="text-subhead text-secondary tabular-nums">{words.notes(summary.notes)}</span>
      <StatusDot tone={FOLDER_TONES[state.kind]}>{stateLabel(state)}</StatusDot>
    </li>
  );
}

function leftOutLine(summaries: FolderSummary[]): string | null {
  const totals = leftOutTotals(summaries);
  const parts = [
    totals.refused > 0 ? words.states.refused(totals.refused) : null,
    totals.uploaded > 0 ? words.states.uploaded(totals.uploaded) : null,
    totals.several > 0 ? words.states.several(totals.several) : null,
    totals.sameVisit > 0 ? words.states.sameVisit(totals.sameVisit) : null,
    totals.noCodeSet > 0 ? words.states.noCodeSet(totals.noCodeSet) : null,
    totals.outside > 0 ? words.states.outside(totals.outside) : null,
  ].filter((part): part is string => part !== null);
  return parts.length > 0 ? words.leftOut(parts.join(" · ")) : null;
}

function Totals({ summaries }: { summaries: FolderSummary[] }) {
  const notes = summaries.reduce((sum, summary) => sum + summary.notes, 0);
  const groups = areMonths(summaries) ? words.months(summaries.length) : words.folders(summaries.length);
  const leftOut = leftOutLine(summaries);
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-3 border-t border-separator pt-3 text-subhead">
      <span className="font-semibold tabular-nums">{words.total(words.notes(notes), groups)}</span>
      {leftOut ? <span className="text-secondary">{leftOut}</span> : null}
    </div>
  );
}

export function ProjectFiles({ entries, codes, onFiles, drive }: ProjectFilesProps) {
  const summaries = folderSummaries(entries, codes);
  const pickers = (
    <>
      {drive ? <DriveButton drive={drive} /> : null}
      <FilePicker kind="folder" label={words.folder} onFiles={onFiles} />
      <FilePicker label={words.files} onFiles={onFiles} />
    </>
  );
  return (
    <Panel aria-label={words.title}>
      <PanelHeader title={words.title} actions={pickers} />
      {summaries.length > 0 ? (
        <div className="flex flex-col px-4 pb-4">
          <ul aria-label={words.listLabel} className="m-0 list-none p-0">
            {summaries.map((summary) => (
              <FolderRow key={summary.name} summary={summary} />
            ))}
          </ul>
          <Totals summaries={summaries} />
        </div>
      ) : null}
    </Panel>
  );
}
