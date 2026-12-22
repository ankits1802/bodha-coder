import type { ReactNode } from "react";
import { Button } from "@/components/ui/Button";
import { Chevron } from "@/components/ui/Chevron";
import { SegmentedControl } from "@/components/ui/SegmentedControl";
import { REVIEW_TEXT } from "../strings";
import type { ReviewPane, ReviewPanes } from "../useReviewPane";

const WORDS = REVIEW_TEXT.panes;
const PANES = [
  { value: "note" as const, label: WORDS.note },
  { value: "findings" as const, label: WORDS.findings },
];

export function PaneSwitch({ panes }: { panes: Pick<ReviewPanes, "pane" | "canReturn" | "choose" | "goBack"> }) {
  return (
    <div
      data-pane-switch=""
      className="sticky top-14 z-9 flex flex-none items-center justify-between gap-3 border-t border-b border-separator bg-surface px-4 py-1.5 lg:hidden short:top-0"
    >
      <SegmentedControl size="sm" label={WORDS.label} value={panes.pane} segments={PANES} onChange={panes.choose} />
      {panes.canReturn ? (
        <Button variant="plain" size="sm" onClick={panes.goBack}>
          <Chevron direction="left" className="flex-none" />
          {WORDS.back}
        </Button>
      ) : null}
    </div>
  );
}

export function PaneSlot({ pane, shown, children }: { pane: ReviewPane; shown: ReviewPane; children: ReactNode }) {
  return <div className={`contents ${pane === shown ? "" : "max-lg:hidden"}`}>{children}</div>;
}
