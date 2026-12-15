import type { ReactNode } from "react";
import { FoldIconButton } from "@/components/ui/FoldButton";
import type { EmAction, NoteHeader } from "@/lib/api/types";
import { REVIEW_TEXT } from "../strings";
import { CompactNoteHeading } from "./NoteHeading";

interface CompactReviewHeaderProps {
  note: NoteHeader;
  emAction: EmAction | null;
  banner: ReactNode;
  onExpand: () => void;
}

export function CompactReviewHeader({ note, emAction, banner, onExpand }: CompactReviewHeaderProps) {
  return (
    <div data-usage-step="summary" className="flex flex-none flex-col gap-2 bg-surface px-4 py-2 sm:px-7">
      <div className="flex min-w-0 items-center gap-3">
        <CompactNoteHeading note={note} emAction={emAction} />
        <FoldIconButton open={false} label={REVIEW_TEXT.showHeader} onToggle={onExpand} />
      </div>
      {banner}
    </div>
  );
}
