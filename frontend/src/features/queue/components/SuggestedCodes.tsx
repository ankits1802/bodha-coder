import { CodeChip } from "@/components/ui/CodeChip";
import { EmptyValue } from "@/components/ui/EmptyValue";
import type { QueueRow } from "@/lib/api/types";
import { suggestedChips } from "../queueBatches";

export function SuggestedCodes({ row }: { row: Pick<QueueRow, "visit_code" | "suggested"> }) {
  const chips = suggestedChips(row);
  if (!chips.visit && chips.others.length === 0) return <EmptyValue />;
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      {chips.visit ? <CodeChip code={chips.visit} variant="inverse" /> : null}
      {chips.others.map((code) => (
        <CodeChip key={code} code={code} />
      ))}
      {chips.hidden > 0 ? <span className="text-footnote text-tertiary">+{chips.hidden}</span> : null}
    </span>
  );
}
