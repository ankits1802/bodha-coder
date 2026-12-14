"use client";

import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { ProgressBar } from "@/components/ui/ProgressBar";
import type { DriveFailure, DriveSkip } from "../driveImport";
import { UPLOAD_TEXT } from "../strings";
import type { DriveRun, GoogleDrive } from "../useGoogleDrive";
import { NAMES_LISTED } from "./UploadDone";

const words = UPLOAD_TEXT.drive;

function DriveGlyph() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeLinejoin="round">
      <path d="M1.5 4.5h4l1.5 1.5h7.5v7.5h-13z" strokeWidth="1.4" />
      <path d="M6 10.5h4.5a1.8 1.8 0 0 0 0-3.6 2.4 2.4 0 0 0-4.6.6A1.5 1.5 0 0 0 6 10.5z" strokeWidth="1.2" />
    </svg>
  );
}

export function DriveButton({ drive }: { drive: GoogleDrive }) {
  if (!drive.available) return null;
  return (
    <Button pending={drive.run.kind === "busy"} onClick={drive.open} onPointerEnter={drive.warm} onFocus={drive.warm}>
      {drive.run.kind === "busy" ? null : <DriveGlyph />}
      {words.button}
    </Button>
  );
}

function Lines({ lines }: { lines: string[] }) {
  return (
    <span className="flex flex-col gap-0.5">
      {lines.map((line, index) => (
        <span key={`${line}-${index}`}>{line}</span>
      ))}
    </span>
  );
}

function Skipped({ skipped }: { skipped: DriveSkip[] }) {
  if (skipped.length === 0) return null;
  if (skipped.length > NAMES_LISTED) return <InlineAlert tone="warn">{words.skippedCount(skipped.length)}</InlineAlert>;
  return (
    <InlineAlert tone="warn">
      <Lines lines={skipped.map((skip) => words.line(skip.name, words.skip[skip.reason]))} />
    </InlineAlert>
  );
}

function Failed({ failed }: { failed: DriveFailure[] }) {
  if (failed.length === 0) return null;
  if (failed.length > NAMES_LISTED) return <InlineAlert tone="bad">{words.failedCount(failed.length)}</InlineAlert>;
  return (
    <InlineAlert tone="bad">
      <Lines lines={failed.map((failure) => words.line(failure.name, words.fail[failure.reason]))} />
    </InlineAlert>
  );
}

function Fetching({ done, total }: { done: number; total: number }) {
  return (
    <div className="flex flex-col gap-2">
      <span className="text-subhead text-secondary tabular-nums">{words.progress(done, total)}</span>
      <ProgressBar label={words.progressLabel} value={done} max={total} />
    </div>
  );
}

export function DriveStatus({ run }: { run: DriveRun }) {
  if (run.kind === "busy") return run.total > 0 ? <Fetching done={run.done} total={run.total} /> : null;
  if (run.kind === "error") return <InlineAlert tone="bad">{run.message}</InlineAlert>;
  if (run.kind !== "done") return null;
  const { closedFolders, skipped, failed } = run.outcome;
  return (
    <>
      {closedFolders.length > 0 ? <InlineAlert tone="warn">{words.closedFolder(closedFolders.join(", "))}</InlineAlert> : null}
      <Failed failed={failed} />
      <Skipped skipped={skipped} />
    </>
  );
}
