import { useId } from "react";
import { Panel } from "@/components/ui/Panel";
import type { ProviderFix } from "@/lib/api/types";
import { fixKind, fixText, orderedFixes } from "./fixes";
import { RESPOND_TEXT } from "./strings";

const WORDS = RESPOND_TEXT.fixes;

export function FixCard({ fixes: given = [] }: { fixes?: readonly ProviderFix[] }) {
  const headingId = useId();
  const fixes = orderedFixes(given);
  if (fixes.length === 0) return null;
  return (
    <Panel aria-labelledby={headingId} className="flex flex-col px-inset pt-4.5 pb-2">
      <div className="flex items-baseline justify-between gap-3 pb-1.5">
        <h3 id={headingId} className="m-0 font-sans text-headline font-bold">
          {WORDS.title}
        </h3>
        <span className="text-subhead text-secondary tabular-nums">{fixes.length}</span>
      </div>
      <ul className="m-0 list-none p-0">
        {fixes.map((fix, index) => (
          <li key={`${index}-${fixText(fix)}`} className="flex flex-col gap-0.5 border-t border-hairline py-3">
            <span className="font-medium text-label">{fixText(fix)}</span>
            <span className="text-subhead text-secondary">{fixKind(fix)}</span>
          </li>
        ))}
      </ul>
    </Panel>
  );
}
