"use client";

import { useEffect, useEffectEvent, useState } from "react";
import type { OpenPdf } from "@/components/shared/pdf-view/pdfFile";
import { Button } from "@/components/ui/Button";
import { EmptyState } from "@/components/ui/EmptyState";
import { LoadingState } from "@/components/ui/LoadingState";
import { RemoteView } from "@/components/ui/RemoteView";
import { SectionHeader } from "@/components/ui/SectionHeader";
import { useRemote } from "@/hooks/useRemote";
import { useWhileReading } from "@/hooks/useWhileReading";
import { getSource } from "@/lib/api/sources";
import type { SourceDetail } from "@/lib/api/types";
import { SplitEditorView } from "./SplitEditorView";
import { SPLIT_TEXT } from "./strings";

const words = SPLIT_TEXT.view;
const TEXT = { loading: words.loading, empty: words.empty, retry: words.retry };

interface SplitViewProps {
  sourceId: string;
  open?: OpenPdf;
  changing?: boolean;
  onEdited?: (edited: boolean) => void;
  onReady: (source: SourceDetail) => void;
  onClose: () => void;
}

function isWorking(source: SourceDetail | null): boolean {
  return source?.state === "reading" || source?.state === "splitting";
}

function Waiting({ source, onClose }: { source: SourceDetail; onClose: () => void }) {
  const back = <Button onClick={onClose}>{words.back}</Button>;
  return (
    <>
      <SectionHeader title={<span className="wrap-anywhere">{source.file_name}</span>} actions={back} />
      <LoadingState label={source.state === "reading" ? words.reading : words.splitting} />
    </>
  );
}

export function SplitView({ sourceId, open, changing = false, onEdited, onReady, onClose }: SplitViewProps) {
  const [reopened, setReopened] = useState(changing);
  const remote = useRemote(`source:${sourceId}`, () => getSource(sourceId));
  const source = remote.state.status === "success" ? remote.state.data : null;
  const ready = useEffectEvent(onReady);
  useWhileReading(isWorking(source), remote.reload);

  useEffect(() => {
    if (source?.state === "placing" && !reopened) ready(source);
  }, [source, reopened]);

  function changed(next: SourceDetail): void {
    setReopened(false);
    remote.replace(next);
  }

  return (
    <RemoteView state={remote.state} text={TEXT} onRetry={remote.reload}>
      {(found) => {
        if (isWorking(found) || (found.state === "placing" && !reopened)) return <Waiting source={found} onClose={onClose} />;
        if (found.state === "waiting" || found.state === "failed" || found.state === "placing") {
          return <SplitEditorView key={found.revision} source={found} open={open} onEdited={onEdited} onChanged={changed} onClose={onClose} />;
        }
        return <EmptyState title={words.empty} action={<Button onClick={onClose}>{words.back}</Button>} />;
      }}
    </RemoteView>
  );
}
