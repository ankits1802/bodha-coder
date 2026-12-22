"use client";

import { useState, type ReactNode } from "react";
import { flushSync } from "react-dom";
import { useLeaveGuard } from "@/components/shared/leave-guard/useLeaveGuard";
import { useDroppedFiles } from "@/components/shared/upload-drop/droppedFiles";
import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import type { PickerConfig } from "@/lib/api/types";
import { PROJECT_UPLOAD_TEXT } from "../projectStrings";
import { FilesToSplit } from "../split/FilesToSplit";
import { SplitView } from "../split/SplitView";
import { useFileSplit } from "../split/useFileSplit";
import { UPLOAD_TEXT } from "../strings";
import type { References, UploadEntry } from "../uploadEntries";
import { useGoogleDrive } from "../useGoogleDrive";
import { useProjectUpload, type ProjectUploadDone } from "../useProjectUpload";
import type { ProjectScope } from "../useUploadEntries";
import { FileTable, filePageOf } from "./FileTable";
import { DriveStatus } from "./GoogleDrive";
import { ProjectFiles } from "./ProjectFiles";
import { SkippedFiles } from "./SkippedFiles";
import { UploadBar } from "./UploadBar";
import { UploadDone } from "./UploadDone";
import { UploadProgress } from "./UploadProgress";

interface ProjectUploadWorkspaceProps {
  references: References;
  maxFileMb: number;
  picker?: PickerConfig | null;
  scope: ProjectScope;
  codes: readonly string[] | null;
  startLabel: (count: number) => string;
  ready?: boolean;
  prepare?: () => Promise<string | null>;
  onDone: (projectId: string) => void;
  children?: ReactNode;
}

function ProjectDone({ done, onOpen }: { done: ProjectUploadDone; onOpen: (projectId: string) => void }) {
  const open = (
    <Button variant="primary" onClick={() => onOpen(done.projectId)}>
      {PROJECT_UPLOAD_TEXT.open}
    </Button>
  );
  return <UploadDone result={done.result} refused={done.refused} actions={open} />;
}

export function ProjectUploadWorkspace({ references, maxFileMb, picker, scope, codes, startLabel, ready = true, prepare, onDone, children }: ProjectUploadWorkspaceProps) {
  const [page, setPage] = useState(0);
  const upload = useProjectUpload(references, maxFileMb, scope, codes);
  const { files, sending, attention } = upload;

  function addFiles(chosen: File[]): void {
    if (!sending.progress && !upload.done) void files.addFiles(chosen);
  }

  useLeaveGuard(files.entries.length > 0 && !upload.done && !sending.progress ? UPLOAD_TEXT.leavePrepared : null);
  useDroppedFiles(addFiles);
  const drive = useGoogleDrive(picker, maxFileMb, addFiles);

  async function projectOf(): Promise<string | null> {
    return scope.id ?? (await prepare?.()) ?? null;
  }

  const splitting = useFileSplit(files, scope.id, async () => {
    const id = await projectOf();
    return id ? { id } : null;
  });

  async function start(): Promise<void> {
    const projectId = await upload.start(projectOf);
    if (projectId) onDone(projectId);
  }

  function reveal(entry: UploadEntry): void {
    flushSync(() => setPage(filePageOf(attention.indexOf(entry))));
  }

  if (upload.done) return <ProjectDone done={upload.done} onOpen={onDone} />;
  if (sending.progress) return <UploadProgress progress={sending.progress} />;
  if (splitting.open) return <SplitView key={splitting.open} sourceId={splitting.open} onReady={splitting.ready} onClose={splitting.close} />;
  return (
    <>
      {children}
      {scope.id ? <FilesToSplit files={splitting.waiting} onOpen={splitting.show} /> : null}
      {splitting.error ? <InlineAlert tone="bad">{splitting.error}</InlineAlert> : null}
      <ProjectFiles entries={files.entries} codes={codes} onFiles={addFiles} drive={drive} />
      <SkippedFiles names={files.skipped} />
      <DriveStatus drive={drive} />
      {attention.length > 0 ? (
        <section aria-label={PROJECT_UPLOAD_TEXT.files.toCheck} className="flex flex-col gap-3">
          <h2 className="m-0 text-headline font-semibold">{PROJECT_UPLOAD_TEXT.files.toCheck}</h2>
          <FileTable
            entries={attention}
            references={references}
            reading={files.reading}
            page={page}
            onPage={setPage}
            onUpdate={files.update}
            onPlace={files.place}
            onPayer={files.choosePayer}
            onConfirm={files.confirm}
            onSplit={splitting.split}
            onConfirmAll={files.confirmAll}
            onRemove={files.remove}
          />
        </section>
      ) : null}
      {files.entries.length > 0 ? (
        <UploadBar
          entries={upload.scoped}
          count={upload.count}
          canStart={upload.canStart && ready}
          pending={upload.starting}
          error={sending.closed ? PROJECT_UPLOAD_TEXT.closed : sending.error}
          onStart={() => void start()}
          onReveal={reveal}
          startLabel={startLabel(upload.count)}
        />
      ) : null}
    </>
  );
}
