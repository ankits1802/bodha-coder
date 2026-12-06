"use client";

import type { ButtonSize } from "@/components/ui/buttonStyles";
import { DownloadButton } from "@/components/ui/DownloadButton";
import { downloadDefensePacket } from "@/lib/api/defensibility";
import { DEFENSE_TEXT } from "./strings";

interface DefensePacketButtonProps {
  noteId: string;
  size?: ButtonSize;
}

export function DefensePacketButton({ noteId, size = "md" }: DefensePacketButtonProps) {
  return (
    <DownloadButton
      label={DEFENSE_TEXT.download}
      ariaLabel={DEFENSE_TEXT.downloadLabel}
      fileName={DEFENSE_TEXT.fileName}
      size={size}
      download={() => downloadDefensePacket(noteId)}
    />
  );
}
