"use client";

import { FileButton } from "@/components/ui/FileButton";
import { useAction } from "@/hooks/useAction";
import { uploadAcknowledgment } from "@/lib/api/claims";
import type { AckUpload } from "@/lib/api/types";
import { CLAIM_FILE_TEXT } from "../strings";

function uploadNotice(result: AckUpload): string {
  if (result.kind === "duplicate") return CLAIM_FILE_TEXT.duplicate;
  return CLAIM_FILE_TEXT.uploaded(result.kind, result.accepted, result.rejected);
}

export function AckUploadButton({ onUploaded }: { onUploaded: (notice: string) => void }) {
  const upload = useAction(uploadAcknowledgment);

  async function pick([file]: File[]): Promise<void> {
    if (!file) return;
    const outcome = await upload.run(file);
    if (outcome.ok) onUploaded(uploadNotice(outcome.value));
  }

  return (
    <>
      <FileButton
        label={CLAIM_FILE_TEXT.upload}
        accept=".txt,.x12,.999,.277,.edi"
        size="sm"
        pending={upload.pending}
        onFiles={(files) => void pick(files)}
      />
      {upload.error ? (
        <span role="alert" className="basis-full text-footnote text-bad-text">
          {upload.error}
        </span>
      ) : null}
    </>
  );
}
