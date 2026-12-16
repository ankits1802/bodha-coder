"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api/errors";
import { isDriveDisconnected } from "@/lib/googleDrive/driveTokens";
import { GoogleWindowError, type OpenPicker, type PickerPlace, type PickerSettings } from "@/lib/googleDrive/googlePicker";
import { loadGoogle, type GoogleNamespace } from "@/lib/googleDrive/googleScripts";
import { importFromDrive, type DriveImport, type DriveSteps } from "./driveImport";
import { reportDriveFailures } from "./driveReports";
import { UPLOAD_TEXT } from "./strings";
import { useDriveConnection, type DriveAccount } from "./useDriveConnection";

export type DriveRun =
  | { kind: "idle" }
  | { kind: "opening" }
  | { kind: "listing"; found: number }
  | { kind: "busy"; done: number; total: number }
  | { kind: "done"; outcome: Omit<DriveImport, "files"> }
  | { kind: "error"; message: string };

export interface GoogleDrive {
  available: boolean;
  account: DriveAccount;
  run: DriveRun;
  warm: () => void;
  open: () => void;
  reopen: (folder: PickerPlace) => void;
  disconnect: () => void;
}

const IDLE: DriveRun = { kind: "idle" };
const OPENING: DriveRun = { kind: "opening" };
const CONSENT_AGAIN = "drive_consent_again";
const ACCOUNT_IN_USE = "drive_account_in_use";

function asksToConnectAgain(error: unknown): boolean {
  return isDriveDisconnected(error) || (error instanceof ApiError && error.code === CONSENT_AGAIN);
}

function isAccountInUse(error: unknown): boolean {
  return error instanceof ApiError && error.code === ACCOUNT_IN_USE;
}

function problemOf(error: unknown): string {
  if (error instanceof GoogleWindowError) return UPLOAD_TEXT.drive.popup;
  if (isAccountInUse(error)) return UPLOAD_TEXT.drive.accountInUse;
  return asksToConnectAgain(error) ? UPLOAD_TEXT.drive.reconnect : UPLOAD_TEXT.drive.unavailable;
}

export function isPending(run: DriveRun): boolean {
  return run.kind === "opening" || run.kind === "listing" || run.kind === "busy";
}

export function useGoogleDrive(settings: PickerSettings | null | undefined, maxFileMb: number, onFiles: (files: File[]) => void): GoogleDrive {
  const [run, setRun] = useState<DriveRun>(IDLE);
  const connection = useDriveConnection(Boolean(settings));
  const loading = useRef<Promise<GoogleNamespace> | null>(null);
  const attempts = useRef(0);
  const shownPicker = useRef<OpenPicker | null>(null);
  const downloads = useRef<AbortController | null>(null);

  useEffect(
    () => () => {
      attempts.current += 1;
      downloads.current?.abort();
      downloads.current = null;
      shownPicker.current?.close();
      shownPicker.current = null;
    },
    [],
  );

  function warm(): Promise<GoogleNamespace> {
    if (!loading.current) {
      const started = loadGoogle();
      started.catch(() => {
        if (loading.current === started) loading.current = null;
      });
      loading.current = started;
    }
    return loading.current;
  }

  function closePicker(): number {
    shownPicker.current?.close();
    shownPicker.current = null;
    return (attempts.current += 1);
  }

  function stepsFor(isCurrent: () => boolean, before: DriveRun): DriveSteps {
    return {
      shown: (picker) => {
        if (!isCurrent()) return picker.close();
        shownPicker.current = picker;
        setRun(before);
      },
      listing: (found) => {
        if (isCurrent()) setRun({ kind: "listing", found });
      },
      progress: (done, total) => {
        if (isCurrent()) setRun({ kind: "busy", done, total });
      },
    };
  }

  async function pickAndFetch(chosen: PickerSettings, within: PickerPlace | null, steps: DriveSteps): Promise<DriveImport | null> {
    const google = await warm();
    if (connection.account.kind !== "connected" && !(await connection.connect(google, chosen.client_id))) return null;
    downloads.current ??= new AbortController();
    return importFromDrive({ google, settings: chosen, tokens: connection.tokens(), signal: downloads.current.signal }, maxFileMb, steps, within);
  }

  function finish(outcome: DriveImport | null, before: DriveRun): void {
    shownPicker.current = null;
    if (!outcome) return setRun(before);
    const { files, ...rest } = outcome;
    if (files.length > 0) onFiles(files);
    if (rest.failed.some((failure) => failure.reason === "disconnected")) connection.lost();
    setRun({ kind: "done", outcome: rest });
  }

  function fail(error: unknown): void {
    shownPicker.current = null;
    if (isDriveDisconnected(error)) connection.lost();
    if (!asksToConnectAgain(error) && !isAccountInUse(error)) reportDriveFailures([error]);
    setRun({ kind: "error", message: problemOf(error) });
  }

  async function fetchFromDrive(chosen: PickerSettings, within: PickerPlace | null): Promise<void> {
    const attempt = closePicker();
    const isCurrent = () => attempts.current === attempt;
    const before = run.kind === "done" ? run : IDLE;
    setRun(OPENING);
    try {
      const outcome = await pickAndFetch(chosen, within, stepsFor(isCurrent, before));
      if (isCurrent()) finish(outcome, before);
    } catch (error) {
      if (isCurrent()) fail(error);
    }
  }

  async function disconnect(): Promise<void> {
    const attempt = closePicker();
    setRun(OPENING);
    try {
      await connection.disconnect();
      if (attempts.current === attempt) setRun(IDLE);
    } catch (error) {
      if (attempts.current === attempt) fail(error);
    }
  }

  function start(within: PickerPlace | null): void {
    if (settings && !isPending(run)) void fetchFromDrive(settings, within);
  }

  return {
    available: Boolean(settings) && connection.account.kind !== "loading",
    account: connection.account,
    run,
    warm: () => {
      if (settings) void warm().catch(() => undefined);
    },
    open: () => start(null),
    reopen: (folder) => start({ id: folder.id, name: folder.name }),
    disconnect: () => {
      if (!isPending(run)) void disconnect();
    },
  };
}
