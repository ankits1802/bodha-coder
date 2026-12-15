import { useId } from "react";
import { listedWords, type FixRun } from "@/components/shared/fixListing";
import { Panel } from "@/components/ui/Panel";
import type { ProviderFix } from "@/lib/api/types";
import { fixKind, fixLines, fixText } from "./fixes";
import { RESPOND_TEXT } from "./strings";

const WORDS = RESPOND_TEXT.fixes;

function FixLine({ line }: { line: FixRun<ProviderFix> }) {
  const [first] = line.items;
  return (
    <li className="flex flex-col gap-0.5 border-t border-hairline py-3">
      <span className="font-medium text-label">{line.lead ?? fixText(first)}</span>
      {line.lead ? (
        <ul className="m-0 flex list-disc flex-col gap-0.5 py-0.5 pl-5 marker:text-secondary">
          {line.items.map((fix, index) => (
            <li key={`${index}-${fixText(fix)}`} className="text-label">
              {listedWords(fix, fixText(fix))}
            </li>
          ))}
        </ul>
      ) : null}
      {first.detail ? <span className="text-body text-label-soft">{first.detail}</span> : null}
      <span className="text-subhead text-secondary">{fixKind(first)}</span>
    </li>
  );
}

export function FixCard({ fixes: given = [] }: { fixes?: readonly ProviderFix[] }) {
  const headingId = useId();
  if (given.length === 0) return null;
  return (
    <Panel aria-labelledby={headingId} className="flex flex-col px-inset pt-4.5 pb-2">
      <div className="flex items-baseline justify-between gap-3 pb-1.5">
        <h3 id={headingId} className="m-0 font-sans text-headline font-bold">
          {WORDS.title}
        </h3>
        <span className="text-subhead text-secondary tabular-nums">{given.length}</span>
      </div>
      <ul className="m-0 list-none p-0">
        {fixLines(given).map((line, index) => (
          <FixLine key={`${index}-${line.lead ?? fixText(line.items[0])}`} line={line} />
        ))}
      </ul>
    </Panel>
  );
}
