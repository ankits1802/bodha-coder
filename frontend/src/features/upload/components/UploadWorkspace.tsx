"use client";

import { useState } from "react";
import { flushSync } from "react-dom";
import { useLeaveGuard } from "@/components/shared/leave-guard/useLeaveGuard";
import { useDroppedFiles } from "@/components/shared/upload-drop/droppedFiles";
import { InlineAlert } from "@/components/ui/InlineAlert";
import type { PickerConfig, UploadResult } from "@/lib/api/types";
import { VISIT_TYPES } from "@/lib/labels";
import { FilesToSplit } from "../split/FilesToSplit";
import { SplitView } from "../split/SplitView";
import { useFileSplit } from "../split/useFileSplit";
import { UPLOAD_TEXT } from "../strings";
import { canStartUpload, includedEntries, type References, type UploadEntry } from "../uploadEntries";
import { refusedFiles } from "../uploadLimits";
import { useUploadEntries } from "../useUploadEntries";
import { useGoogleDrive } from "../useGoogleDrive";
import { useUploadSending } from "../useUploadSending";
import { DropZone } from "./FilePicker";
import { DriveStatus } from "./GoogleDrive";
import { FileTable, filePageOf } from "./FileTable";
import { PlanPanel } from "./PlanPanel";
import { SkippedFiles } from "./SkippedFiles";
import { UploadBar } from "./UploadBar";
import { UploadDone } from "./UploadDone";
import { UploadProgress } from "./UploadProgress";

interface UploadWorkspaceProps {
  references: References;
  maxFileMb: number;
  picker?: PickerConfig | null;
  onUploaded: () => void;
}

export function UploadWorkspace({ references, maxFileMb, picker, onUploaded }: UploadWorkspaceProps) {
  const [visitType, setVisitType] = useState<string>(VISIT_TYPES[0]);
  const [result, setResult] = useState<UploadResult | null>(null);
  const [page, setPage] = useState(0);
  const files = useUploadEntries(references, maxFileMb);
  const sending = useUploadSending(files.removeSent, files.refuse);
  const splitting = useFileSplit(files, null);
  const included = includedEntries(files.entries);

  function more(): void {
    files.reset();
    sending.clear();
    setResult(null);
    setPage(0);
  }

  function addFiles(chosen: File[]): void {
    if (sending.progress) return;
    if (result) more();
    void files.addFiles(chosen);
  }

  useLeaveGuard(files.entries.length > 0 && !result && !sending.progress ? UPLOAD_TEXT.leavePrepared : null);
  useDroppedFiles(addFiles);
  const drive = useGoogleDrive(picker, maxFileMb, addFiles);

  async function start(): Promise<void> {
    const outcome = await sending.send(visitType, files.entries);
    if (!outcome.complete || !outcome.sent) return;
    setResult(outcome.sent);
    onUploaded();
  }

  function reveal(entry: UploadEntry): void {
    flushSync(() => setPage(filePageOf(files.entries.indexOf(entry))));
  }

  if (result) return <UploadDone result={result} refused={refusedFiles(files.entries)} onMore={more} />;
  if (sending.progress) return <UploadProgress progress={sending.progress} />;
  if (splitting.open) return <SplitView key={splitting.open} sourceId={splitting.open} onReady={splitting.ready} onClose={splitting.close} />;
  const toSplit = <FilesToSplit files={splitting.waiting} onOpen={splitting.show} />;
  if (files.entries.length === 0) {
    return (
      <>
        {toSplit}
        <SkippedFiles names={files.skipped} />
        <DriveStatus drive={drive} />
        <DropZone onFiles={addFiles} drive={drive} />
      </>
    );
  }

  return (
    <>
      {toSplit}
      {splitting.error ? <InlineAlert tone="bad">{splitting.error}</InlineAlert> : null}
      <PlanPanel
        entries={files.entries}
        references={references}
        visitType={visitType}
        onPlace={files.placeAll}
        onPayer={files.choosePayerAll}
        onVisitType={setVisitType}
      />
      {sending.sent ? <InlineAlert tone="ok">{UPLOAD_TEXT.done.accepted(sending.sent.accepted.length)}</InlineAlert> : null}
      <SkippedFiles names={files.skipped} />
      {files.unread > 0 ? <InlineAlert tone="warn">{UPLOAD_TEXT.files.previewFailed(files.unread)}</InlineAlert> : null}
      <FileTable
        entries={files.entries}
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
      <DriveStatus drive={drive} />
      <DropZone onFiles={addFiles} drive={drive} compact />
      <UploadBar
        entries={files.entries}
        count={included.length}
        canStart={canStartUpload(files.entries) && files.reading === 0}
        error={sending.error}
        onStart={() => void start()}
        onReveal={reveal}
      />
    </>
  );
}
