import { Fragment } from "react";
import type { LoadedPage } from "@/components/shared/pdf-view/usePdfDocument";
import { MenuButton, type MenuItem } from "@/components/ui/MenuButton";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import { StatusDot } from "@/components/ui/StatusDot";
import type { ProposedNote } from "@/lib/api/types";
import { formatCalendarDay } from "@/lib/format";
import { pageRuns } from "@/lib/pageRuns";
import { nearestNotes } from "./splitPages";
import { SplitPage } from "./SplitPage";
import { SPLIT_TEXT } from "./strings";
import type { SplitEditor } from "./useSplitEditor";

const words = SPLIT_TEXT.note;
const pageWords = SPLIT_TEXT.page;

export interface SplitPages {
  loaded: readonly LoadedPage[];
  near: ReadonlySet<number>;
  onOpen: (page: number) => void;
}

interface SplitNoteProps {
  editor: SplitEditor;
  index: number;
  read: ProposedNote | null;
  pages: SplitPages;
}

function pageItems(editor: SplitEditor, page: number, first: boolean): MenuItem[] {
  const start = { key: "start", label: pageWords.startHere, onSelect: () => editor.startAt(page) };
  const moves = nearestNotes(editor.notes, page).map((target) => ({
    key: `note-${target}`,
    label: pageWords.moveTo(target + 1),
    onSelect: () => editor.move(page, target),
  }));
  return [...(first ? [] : [start]), ...moves, { key: "out", label: pageWords.leaveOut, onSelect: () => editor.leaveOut([page]) }];
}

function CutLine({ page, onCut }: { page: number; onCut: (page: number) => void }) {
  return (
    <button
      type="button"
      aria-label={pageWords.startAt(page)}
      title={pageWords.startHere}
      onClick={() => onCut(page)}
      className="group flex w-6 cursor-pointer items-stretch justify-center self-stretch border-0 bg-transparent p-0 pointer-coarse:w-11"
    >
      <span aria-hidden="true" className="w-px bg-separator group-hover:w-0.5 group-hover:bg-label group-focus-visible:w-0.5 group-focus-visible:bg-label" />
    </button>
  );
}

function ReadLine({ read }: { read: ProposedNote | null }) {
  const day = read?.service_date ? formatCalendarDay(read.service_date, "year") : null;
  const parts = [read?.patient ?? words.noPatient, read?.provider, day].filter(Boolean);
  return <span className="text-subhead text-secondary">{parts.join(" · ")}</span>;
}

export function SplitNote({ editor, index, read, pages }: SplitNoteProps) {
  const held = editor.notes[index] ?? [];
  const items: MenuItem[] = [
    { key: "join", label: words.join(index), onSelect: () => editor.join(index), disabled: index === 0 },
    { key: "out", label: words.leaveOut, onSelect: () => editor.leaveOut(held), disabled: editor.notes.length === 1 },
  ];
  const title = words.title(index + 1);
  return (
    <Panel aria-label={title}>
      <PanelHeader title={title} actions={<MenuButton label={words.actions(index + 1)} items={index === 0 ? items.slice(1) : items} />} />
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 px-inset pb-3">
        <ReadLine read={read} />
        <span className="text-subhead text-secondary tabular-nums">{words.pages(pageRuns(held), held.length)}</span>
        {read?.problems.map((problem) => (
          <StatusDot key={problem} tone="warn">
            {words.problems[problem]}
          </StatusDot>
        ))}
      </div>
      <div className="flex flex-wrap items-start gap-y-4 px-inset pb-4">
        {held.map((page, position) => {
          const loaded = pages.loaded[page - 1];
          return (
            <Fragment key={page}>
              {position > 0 ? <CutLine page={page} onCut={editor.startAt} /> : null}
              {loaded ? (
                <SplitPage
                  page={loaded}
                  number={page}
                  count={pages.loaded.length}
                  near={pages.near.has(page)}
                  items={pageItems(editor, page, position === 0)}
                  onOpen={pages.onOpen}
                />
              ) : null}
            </Fragment>
          );
        })}
      </div>
    </Panel>
  );
}
