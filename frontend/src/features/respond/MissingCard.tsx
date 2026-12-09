import { useId } from "react";
import { Panel } from "@/components/ui/Panel";
import type { MissingKind } from "@/lib/api/types";
import { missingLines } from "./missing";
import { RESPOND_TEXT } from "./strings";

const WORDS = RESPOND_TEXT.missing;

export function MissingCard({ missing }: { missing: readonly MissingKind[] }) {
  const headingId = useId();
  if (missing.length === 0) return null;
  return (
    <Panel aria-labelledby={headingId} className="flex flex-col gap-3 px-5 py-4.5">
      <h3 id={headingId} className="m-0 font-sans text-body-lg font-semibold">
        {WORDS.title}
      </h3>
      <dl className="m-0 flex flex-col gap-3">
        {missing.map((group) => (
          <div key={group.kind} className="flex flex-col gap-1">
            <dt className="text-footnote font-semibold text-secondary">{WORDS.kinds[group.kind]}</dt>
            {missingLines(group).map((line) => (
              <dd key={line} className="m-0 text-body-lg text-label">
                {line}
              </dd>
            ))}
          </div>
        ))}
      </dl>
    </Panel>
  );
}
