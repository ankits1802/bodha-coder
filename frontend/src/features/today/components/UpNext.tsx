import Link from "next/link";
import { NoteLinkRow } from "@/components/shared/NoteLinkRow";
import { SHARED_TEXT } from "@/components/shared/strings";
import { CodeChange } from "@/components/ui/CodeChange";
import { CodeChip } from "@/components/ui/CodeChip";
import { EmptyState } from "@/components/ui/EmptyState";
import { Panel } from "@/components/ui/Panel";
import { SectionHeader } from "@/components/ui/SectionHeader";
import type { PlaceNames } from "@/hooks/usePlaceNames";
import type { QueueRow } from "@/lib/api/types";
import { codeHint } from "../codeHint";
import { TODAY_TEXT } from "../strings";

function SuggestedCode({ row }: { row: QueueRow }) {
  const hint = codeHint(row.billed, row.suggested);
  if (!hint) return null;
  if (hint.before) {
    return (
      <CodeChange before={hint.before} after={hint.after} addedLabel={SHARED_TEXT.codeAdded} changedLabel={SHARED_TEXT.codeChanged} />
    );
  }
  return (
    <span>
      <span className="sr-only">{TODAY_TEXT.suggested}</span>
      <CodeChip code={hint.after} variant="new" />
    </span>
  );
}

export function UpNext({ rows, placeNames }: { rows: QueueRow[]; placeNames: PlaceNames }) {
  return (
    <section aria-labelledby="today-up-next" className="flex min-w-0 flex-[3_1_40rem] flex-col gap-3">
      <SectionHeader
        id="today-up-next"
        title={TODAY_TEXT.upNext}
        actions={
          <Link href="/queue" className="text-body text-secondary hover:underline">
            {TODAY_TEXT.seeAll}
          </Link>
        }
      />
      <Panel as="div">
        {rows.length === 0 ? (
          <EmptyState title={TODAY_TEXT.nothingNext} />
        ) : (
          <ul className="m-0 list-none divide-y divide-hairline p-0">
            {rows.map((row) => (
              <NoteLinkRow key={row.id} row={row} lane="coder" placeNames={placeNames} codes={<SuggestedCode row={row} />} />
            ))}
          </ul>
        )}
      </Panel>
    </section>
  );
}
