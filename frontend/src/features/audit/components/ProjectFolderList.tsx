"use client";

import type { ReactNode } from "react";
import { folderName } from "@/components/shared/visit-folders/visitFolders";
import { FoldSection } from "@/components/ui/FoldSection";
import { Panel } from "@/components/ui/Panel";
import { RemoteView, type RemoteText } from "@/components/ui/RemoteView";
import type { AuditNotePage } from "@/lib/api/types";
import { AUDIT_TEXT } from "../strings";
import type { AuditNotes } from "../useAuditNotes";

const words = AUDIT_TEXT.notes;

interface ProjectFolderListProps {
  notes: AuditNotes;
  text: RemoteText;
  children: (page: AuditNotePage) => ReactNode;
}

export function ProjectFolderList({ notes, text, children }: ProjectFolderListProps) {
  const { folders, kind, openId, folded, toggle } = notes;
  return (
    <RemoteView panel state={folders.state} text={text} isEmpty={(data) => data.folders.length === 0} onRetry={folders.reload}>
      {(data) => (
        <Panel as="div" className="w-full">
          {data.folders.map((folder) => (
            <FoldSection
              key={folder.id}
              level="h3"
              title={folderName(folder, kind)}
              facts={words.folderCounts(folder)}
              open={folder.id === openId && !folded}
              onToggle={() => toggle(folder.id)}
            >
              <RemoteView state={notes.notes.state} text={text} isEmpty={(page) => page.items.length === 0} onRetry={notes.notes.reload}>
                {children}
              </RemoteView>
            </FoldSection>
          ))}
        </Panel>
      )}
    </RemoteView>
  );
}
