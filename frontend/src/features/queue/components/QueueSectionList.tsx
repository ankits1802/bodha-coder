"use client";

import type { ReactNode } from "react";
import { FoldSection } from "@/components/ui/FoldSection";
import { Panel } from "@/components/ui/Panel";
import { RemoteView, type RemoteStatus, type RemoteText } from "@/components/ui/RemoteView";
import type { QueuePage } from "@/lib/api/types";
import type { QueueSection } from "../queueSections";
import { QUEUE_TEXT } from "../strings";
import { QueueSkeleton } from "./QueueSkeleton";
import { SectionActions, type QueueSectionActions } from "./SectionActions";

interface QueueSectionListProps {
  sections: QueueSection[];
  openId: string | null;
  folded: boolean;
  rows: RemoteStatus<QueuePage>;
  text: RemoteText;
  actions: QueueSectionActions;
  onRetryRows: () => void;
  footer: (page: QueuePage) => ReactNode;
  children: (page: QueuePage) => ReactNode;
}

export function QueueSectionList({ sections, openId, folded, rows, text, actions, onRetryRows, footer, children }: QueueSectionListProps) {
  return (
    <Panel as="div" className="w-full">
      {sections.map((section) => (
        <FoldSection
          key={section.id}
          title={section.name}
          facts={QUEUE_TEXT.batches.counts(section)}
          open={section.id === openId && !folded}
          onToggle={() => actions.onToggle(section.id)}
          actions={<SectionActions section={section} actions={actions} />}
        >
          <RemoteView state={rows} text={text} skeleton={<QueueSkeleton />} isEmpty={(page) => page.items.length === 0} onRetry={onRetryRows}>
            {children}
          </RemoteView>
          {rows.status === "success" ? footer(rows.data) : null}
        </FoldSection>
      ))}
    </Panel>
  );
}
