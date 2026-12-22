import { PdfPage } from "@/components/shared/pdf-view/PdfPage";
import type { LoadedPage } from "@/components/shared/pdf-view/usePdfDocument";
import { MenuButton, type MenuItem } from "@/components/ui/MenuButton";
import { SPLIT_TEXT } from "./strings";

const words = SPLIT_TEXT.page;
const THUMB_WIDTH = 132;

interface SplitPageProps {
  page: LoadedPage;
  number: number;
  count: number;
  near: boolean;
  items: MenuItem[];
  dimmed?: boolean;
  onOpen: (page: number) => void;
}

export function SplitPage({ page, number, count, near, items, dimmed = false, onOpen }: SplitPageProps) {
  return (
    <div className="flex flex-col gap-1">
      <button
        type="button"
        data-split-page={number}
        aria-label={words.open(number)}
        onClick={() => onOpen(number)}
        className={`cursor-pointer border-0 bg-transparent p-0 ${dimmed ? "opacity-50" : ""}`}
      >
        <PdfPage page={page} number={number} count={count} scale={THUMB_WIDTH / page.frame.width} near={near} boxes={[]} />
      </button>
      <span className="flex items-center justify-between gap-1 text-footnote text-secondary tabular-nums">
        {words.caption(number)}
        <MenuButton label={words.actions(number)} items={items} />
      </span>
    </div>
  );
}
