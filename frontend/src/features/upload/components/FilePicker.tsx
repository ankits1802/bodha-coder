"use client";

import { useRef } from "react";
import { Button } from "@/components/ui/Button";
import { NOTE_FILE_ACCEPT } from "@/lib/noteFiles";
import { UPLOAD_TEXT } from "../strings";
import type { GoogleDrive } from "../useGoogleDrive";
import { DriveButton } from "./GoogleDrive";

export type PickerKind = "files" | "folder";

interface FilePickerProps {
  onFiles: (files: File[]) => void;
  label: string;
  variant?: "secondary" | "primary";
  kind?: PickerKind;
}

export function FilePicker({ onFiles, label, variant = "secondary", kind = "files" }: FilePickerProps) {
  const input = useRef<HTMLInputElement>(null);

  function choose(): void {
    if (!input.current) return;
    input.current.webkitdirectory = kind === "folder";
    input.current.click();
  }

  return (
    <>
      <input
        ref={input}
        type="file"
        accept={NOTE_FILE_ACCEPT}
        multiple
        tabIndex={-1}
        aria-hidden="true"
        className="hidden"
        onChange={(event) => {
          onFiles(Array.from(event.target.files ?? []));
          event.target.value = "";
        }}
      />
      <Button variant={variant} onClick={choose}>
        {label}
      </Button>
    </>
  );
}

function UploadGlyph({ size }: { size: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 15V4" />
      <path d="M7.5 8.5 12 4l4.5 4.5" />
      <path d="M4 14.5V18a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3.5" />
    </svg>
  );
}

interface DropZoneProps {
  onFiles: (files: File[]) => void;
  compact?: boolean;
  drive?: GoogleDrive;
}

const OUTLINE = "rounded-field border-[1.5px] border-dashed border-field-border transition-colors hover:border-outline";

export function DropZone({ onFiles, compact = false, drive }: DropZoneProps) {
  const words = UPLOAD_TEXT.files;
  if (compact) {
    return (
      <section aria-label={words.addMore} className={`flex flex-wrap items-center justify-between gap-4 bg-surface px-5 py-3.5 ${OUTLINE}`}>
        <span className="flex items-center gap-3 text-secondary">
          <UploadGlyph size={18} />
          <span className="text-body font-medium text-label pointer-coarse:hidden">{words.dropMore}</span>
        </span>
        <span className="flex flex-wrap items-center gap-2">
          {drive ? <DriveButton drive={drive} /> : null}
          <FilePicker onFiles={onFiles} label={words.add} />
        </span>
      </section>
    );
  }
  return (
    <section aria-label={words.label} className="rounded-panel bg-surface p-2 shadow-panel">
      <div className={`flex min-h-88 flex-col items-center justify-center gap-5 bg-page px-6 py-14 text-center ${OUTLINE}`}>
        <span className="flex size-18 items-center justify-center rounded-full bg-surface text-secondary shadow-panel">
          <UploadGlyph size={30} />
        </span>
        <span className="flex flex-col gap-1.5">
          <span className="text-title3 font-semibold text-label pointer-coarse:hidden">{words.drop}</span>
          <span className="text-body text-secondary">{words.formats}</span>
        </span>
        <span className="flex flex-wrap items-center justify-center gap-2.5">
          {drive ? <DriveButton drive={drive} /> : null}
          <FilePicker onFiles={onFiles} label={words.choose} variant="primary" />
        </span>
      </div>
    </section>
  );
}
