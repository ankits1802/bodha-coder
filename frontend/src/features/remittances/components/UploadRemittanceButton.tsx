"use client";

import { FileButton } from "@/components/ui/FileButton";
import type { Action } from "@/hooks/useAction";
import type { RemittanceUpload } from "@/lib/api/types";
import { REMITTANCE_TEXT } from "../strings";

interface UploadRemittanceButtonProps {
  upload: Action<[File], RemittanceUpload>;
  onUploaded: (result: RemittanceUpload) => void;
}

export function UploadRemittanceButton({ upload, onUploaded }: UploadRemittanceButtonProps) {
  async function pick([file]: File[]): Promise<void> {
    if (!file) return;
    const outcome = await upload.run(file);
    if (outcome.ok) onUploaded(outcome.value);
  }

  return (
    <FileButton
      label={REMITTANCE_TEXT.upload}
      accept=".835,.edi,.txt,.x12"
      variant="primary"
      pending={upload.pending}
      onFiles={(files) => void pick(files)}
    />
  );
}
