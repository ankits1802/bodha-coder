"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { OpenPdf } from "@/components/shared/pdf-view/pdfFile";
import { PdfPage } from "@/components/shared/pdf-view/PdfPage";
import { usePdfDocument, type LoadedPage } from "@/components/shared/pdf-view/usePdfDocument";
import { useNearPages } from "@/components/shared/pdf-view/usePageTracking";
import { Drawer } from "@/components/ui/Drawer";
import { InlineAlert } from "@/components/ui/InlineAlert";
import { LoadingState } from "@/components/ui/LoadingState";
import { getSourceDocument } from "@/lib/api/sources";
import type { SourceDetail } from "@/lib/api/types";
import { LeftOutPages } from "./LeftOutPages";
import { SplitNote } from "./SplitNote";
import { readAs } from "./splitPages";
import { SPLIT_TEXT } from "./strings";
import type { SplitEditor } from "./useSplitEditor";

const OPEN_WIDTH = 540;
const DRAWER_ROOM = 40;

interface SplitDocumentProps {
  source: SourceDetail;
  editor: SplitEditor;
  open?: OpenPdf;
}

function openScale(page: LoadedPage): number {
  return Math.min(OPEN_WIDTH, window.innerWidth - DRAWER_ROOM) / page.frame.width;
}

function PageDrawer({ pages, number, onClose }: { pages: readonly LoadedPage[]; number: number | null; onClose: () => void }) {
  const page = number === null ? undefined : pages[number - 1];
  return (
    <Drawer open={page !== undefined} onClose={onClose} title={number === null ? "" : SPLIT_TEXT.page.caption(number)} closeLabel={SPLIT_TEXT.page.close}>
      {page && number !== null ? (
        <div className="flex justify-center p-5">
          <PdfPage page={page} number={number} count={pages.length} scale={openScale(page)} near boxes={[]} />
        </div>
      ) : null}
    </Drawer>
  );
}

function SplitSections({ source, editor, loaded }: { source: SourceDetail; editor: SplitEditor; loaded: readonly LoadedPage[] }) {
  const root = useRef<HTMLDivElement>(null);
  const near = useNearPages(root, loaded.length, { within: "viewport", arranged: JSON.stringify(editor.notes) });
  const [opened, setOpened] = useState<number | null>(null);
  const pages = { loaded, near, onOpen: setOpened };
  const { notes, touched } = editor;

  useEffect(() => {
    const active = document.activeElement;
    if (touched === null || (active !== null && active !== document.body)) return;
    root.current?.querySelector<HTMLElement>(`[data-split-page="${touched}"]`)?.focus();
  }, [notes, touched]);

  return (
    <>
      <div ref={root} className="flex flex-col gap-4">
        {editor.notes.map((held, index) => (
          <SplitNote key={held[0]} editor={editor} index={index} read={readAs(held, source.proposed)} pages={pages} />
        ))}
        <LeftOutPages editor={editor} pages={pages} />
      </div>
      <PageDrawer pages={loaded} number={opened} onClose={() => setOpened(null)} />
    </>
  );
}

export function SplitDocument({ source, editor, open }: SplitDocumentProps) {
  const { id } = source;
  const load = useCallback((signal: AbortSignal) => getSourceDocument(id, signal), [id]);
  const document = usePdfDocument(load, { open });
  if (document.status === "loading") return <LoadingState label={SPLIT_TEXT.view.loading} />;
  if (document.status === "failed") return <InlineAlert tone="bad">{SPLIT_TEXT.view.documentFailed}</InlineAlert>;
  return <SplitSections source={source} editor={editor} loaded={document.pages} />;
}
