"use client";

import { useEffect, useRef, useState } from "react";
import { GoogleWindowError, type OpenPicker, type PickerSettings } from "@/lib/googleDrive/googlePicker";
import { loadGoogle, type GoogleNamespace } from "@/lib/googleDrive/googleScripts";
import { importFromDrive, type DriveImport } from "./driveImport";
import { reportDriveFailures } from "./driveReports";
import { UPLOAD_TEXT } from "./strings";

export type DriveRun =
  | { kind: "idle" }
  | { kind: "opening" }
  | { kind: "busy"; done: number; total: number }
  | { kind: "done"; outcome: Omit<DriveImport, "files"> }
  | { kind: "error"; message: string };

export interface GoogleDrive {
  available: boolean;
  run: DriveRun;
  warm: () => void;
  open: () => void;
}

const IDLE: DriveRun = { kind: "idle" };
const OPENING: DriveRun = { kind: "opening" };

function problemOf(error: unknown): string {
  return error instanceof GoogleWindowError ? UPLOAD_TEXT.drive.popup : UPLOAD_TEXT.drive.unavailable;
}

export function isPending(run: DriveRun): boolean {
  return run.kind === "opening" || run.kind === "busy";
}

export function useGoogleDrive(settings: PickerSettings | null | undefined, maxFileMb: number, onFiles: (files: File[]) => void): GoogleDrive {
  const [run, setRun] = useState<DriveRun>(IDLE);
  const loading = useRef<Promise<GoogleNamespace> | null>(null);
  const attempts = useRef(0);
  const shownPicker = useRef<OpenPicker | null>(null);

  useEffect(
    () => () => {
      attempts.current += 1;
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

  async function fetchFromDrive(chosen: PickerSettings): Promise<void> {
    shownPicker.current?.close();
    shownPicker.current = null;
    const attempt = (attempts.current += 1);
    const isCurrent = () => attempts.current === attempt;
    const before = run.kind === "done" ? run : IDLE;
    setRun(OPENING);
    try {
      const outcome = await importFromDrive(await warm(), chosen, maxFileMb, {
        shown: (picker) => {
          if (isCurrent()) {
            shownPicker.current = picker;
            setRun(before);
          } else picker.close();
        },
        progress: (done, total) => {
          if (isCurrent()) setRun({ kind: "busy", done, total });
        },
      });
      if (!isCurrent()) return;
      shownPicker.current = null;
      if (!outcome) {
        setRun(before);
        return;
      }
      const { files, ...rest } = outcome;
      if (files.length > 0) onFiles(files);
      setRun({ kind: "done", outcome: rest });
    } catch (error) {
      if (!isCurrent()) return;
      shownPicker.current = null;
      reportDriveFailures([error]);
      setRun({ kind: "error", message: problemOf(error) });
    }
  }

  return {
    available: Boolean(settings),
    run,
    warm: () => {
      if (settings) void warm().catch(() => undefined);
    },
    open: () => {
      if (settings && !isPending(run)) void fetchFromDrive(settings);
    },
  };
}
