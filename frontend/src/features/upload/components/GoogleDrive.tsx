"use client";

import { Button } from "@/components/ui/Button";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { ProgressBar } from "@/components/ui/ProgressBar";
import { TextButton } from "@/components/ui/TextButton";
import { UPLOAD_TEXT } from "../strings";
import { isPending, type GoogleDrive } from "../useGoogleDrive";
import { DriveOutcome } from "./DriveOutcome";

const words = UPLOAD_TEXT.drive;

function DriveMark() {
  return (
    <svg aria-hidden="true" viewBox="0 0 87.3 78" className="size-4 flex-none">
      <path className="fill-drive-blue-deep" d="m6.6 66.85 3.85 6.65c.8 1.4 1.95 2.5 3.3 3.3l13.75-23.8h-27.5c0 1.55.4 3.1 1.2 4.5z" />
      <path className="fill-drive-green" d="m43.65 25-13.75-23.8c-1.35.8-2.5 1.9-3.3 3.3l-25.4 44a9.06 9.06 0 0 0 -1.2 4.5h27.5z" />
      <path className="fill-google-red" d="m73.55 76.8c1.35-.8 2.5-1.9 3.3-3.3l1.6-2.75 7.65-13.25c.8-1.4 1.2-2.95 1.2-4.5h-27.502l5.852 11.5z" />
      <path className="fill-drive-green-deep" d="m43.65 25 13.75-23.8c-1.35-.8-2.9-1.2-4.5-1.2h-18.5c-1.6 0-3.15.45-4.5 1.2z" />
      <path className="fill-drive-blue" d="m59.8 53h-32.3l-13.75 23.8c1.35.8 2.9 1.2 4.5 1.2h50.8c1.6 0 3.15-.45 4.5-1.2z" />
      <path className="fill-drive-yellow" d="m73.4 26.5-12.7-22c-.8-1.4-1.95-2.5-3.3-3.3l-13.75 23.8 16.15 28h27.45c0-1.55-.4-3.1-1.2-4.5z" />
    </svg>
  );
}

export function DriveButton({ drive }: { drive: GoogleDrive }) {
  if (!drive.available) return null;
  const pending = isPending(drive.run);
  return (
    <Button pending={pending} onClick={drive.open} onPointerEnter={drive.warm} onFocus={drive.warm}>
      {pending ? null : <DriveMark />}
      {drive.account.kind === "connected" ? words.choose : words.connect}
    </Button>
  );
}

function Account({ drive }: { drive: GoogleDrive }) {
  if (!drive.available || drive.account.kind !== "connected") return null;
  return (
    <div className="flex flex-wrap items-center gap-3 text-subhead text-secondary">
      <span>{words.connectedAs(drive.account.email)}</span>
      <TextButton onClick={drive.disconnect} disabled={isPending(drive.run)}>
        {words.disconnect}
      </TextButton>
    </div>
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

function RunStatus({ drive }: { drive: GoogleDrive }) {
  const { run } = drive;
  if (run.kind === "listing") return <span className="text-subhead text-secondary tabular-nums">{words.listing(run.found)}</span>;
  if (run.kind === "busy") return run.total > 0 ? <Fetching done={run.done} total={run.total} /> : null;
  if (run.kind === "error") return <InlineAlert tone="bad">{run.message}</InlineAlert>;
  return run.kind === "done" ? <DriveOutcome outcome={run.outcome} onReopen={drive.reopen} /> : null;
}

export function DriveStatus({ drive }: { drive: GoogleDrive }) {
  return (
    <>
      <Account drive={drive} />
      <RunStatus drive={drive} />
    </>
  );
}
