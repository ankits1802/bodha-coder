"use client";

import { InlineAlert } from "@/components/ui/InlineAlert";
import { TextButton } from "@/components/ui/TextButton";
import type { DriveImport, DriveFailure, DriveSkip, FolderOutcome } from "../driveImport";
import { UPLOAD_TEXT } from "../strings";
import { NAMES_LISTED } from "./UploadDone";

const words = UPLOAD_TEXT.drive;

function Lines({ lines }: { lines: string[] }) {
  return (
    <span className="flex flex-col gap-0.5">
      {lines.map((line, index) => (
        <span key={`${line}-${index}`}>{line}</span>
      ))}
    </span>
  );
}

function skippedCounts(skipped: DriveSkip[]): string[] {
  const tooLarge = skipped.filter((skip) => skip.reason === "tooLarge").length;
  const notNotes = skipped.length - tooLarge;
  return [notNotes > 0 ? words.skippedCount(notNotes) : null, tooLarge > 0 ? words.tooLargeCount(tooLarge) : null].filter((line) => line !== null);
}

function Skipped({ skipped }: { skipped: DriveSkip[] }) {
  if (skipped.length === 0) return null;
  const lines = skipped.length > NAMES_LISTED ? skippedCounts(skipped) : skipped.map((skip) => words.line(skip.name, words.skip[skip.reason]));
  return (
    <InlineAlert tone="warn">
      <Lines lines={lines} />
    </InlineAlert>
  );
}

function Failed({ failed }: { failed: DriveFailure[] }) {
  if (failed.length === 0) return null;
  const tooLarge = failed.filter((failure) => failure.reason === "exportTooLarge");
  const listed = failed.length > NAMES_LISTED ? tooLarge : failed;
  const lines = listed.map((failure) => words.line(failure.name, words.fail[failure.reason]));
  if (listed !== failed) lines.push(words.failedCount(failed.length));
  return (
    <InlineAlert tone="bad">
      <Lines lines={lines} />
    </InlineAlert>
  );
}

function Folder({ folder, onReopen }: { folder: FolderOutcome; onReopen: (folder: FolderOutcome) => void }) {
  const open = <TextButton onClick={() => onReopen(folder)}>{words.openFolder}</TextButton>;
  return (
    <InlineAlert tone={folder.refused ? "warn" : "ok"} action={open}>
      {words.line(folder.name, folder.refused ? words.folderRefused : words.folderFound(folder.found))}
    </InlineAlert>
  );
}

export function DriveOutcome({ outcome, onReopen }: { outcome: Omit<DriveImport, "files">; onReopen: (folder: FolderOutcome) => void }) {
  return (
    <>
      {outcome.folders.map((folder) => (
        <Folder key={folder.id} folder={folder} onReopen={onReopen} />
      ))}
      <Failed failed={outcome.failed} />
      <Skipped skipped={outcome.skipped} />
    </>
  );
}
