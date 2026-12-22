import type { MenuItem } from "@/components/ui/MenuButton";
import { Panel, PanelHeader } from "@/components/ui/Panel";
import type { SplitPages } from "./SplitNote";
import { nearestNotes } from "./splitPages";
import { SplitPage } from "./SplitPage";
import { SPLIT_TEXT } from "./strings";
import type { SplitEditor } from "./useSplitEditor";

const words = SPLIT_TEXT.page;

function putBackItems(editor: SplitEditor, page: number): MenuItem[] {
  const moves = nearestNotes(editor.notes, page).map((target) => ({
    key: `note-${target}`,
    label: words.moveTo(target + 1),
    onSelect: () => editor.move(page, target),
  }));
  return [...moves, { key: "own", label: words.ownNote, onSelect: () => editor.ownNote(page) }];
}

export function LeftOutPages({ editor, pages }: { editor: SplitEditor; pages: SplitPages }) {
  if (editor.leftOut.length === 0) return null;
  return (
    <Panel aria-label={SPLIT_TEXT.leftOut}>
      <PanelHeader title={SPLIT_TEXT.leftOut} />
      <div className="flex flex-wrap items-start gap-4 px-inset pb-4">
        {editor.leftOut.map((page) => {
          const loaded = pages.loaded[page - 1];
          return loaded ? (
            <SplitPage
              key={page}
              page={loaded}
              number={page}
              count={pages.loaded.length}
              near={pages.near.has(page)}
              items={putBackItems(editor, page)}
              dimmed
              onOpen={pages.onOpen}
            />
          ) : null;
        })}
      </div>
    </Panel>
  );
}
