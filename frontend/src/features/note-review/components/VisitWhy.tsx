import { useId } from "react";
import { Disclosure } from "@/components/ui/Disclosure";
import type { Finding } from "@/lib/api/types";
import { emDetail, textValue } from "../findings";
import { findingWhy } from "../findingWhy";
import { REVIEW_TEXT } from "../strings";
import { isConfirmed, visitLevel, type VisitLevel } from "../visitLevel";
import { tablesShown, whySummary, whyTables } from "../whyView";
import { MAJOR_HEADING } from "./MajorHeading";
import { WhyBody } from "./WhyPanel";
import { WhyNeedsRow } from "./WhyNeedsRow";
import { WhyTableRow } from "./WhyTableRow";

const WORDS = REVIEW_TEXT.visitWhy;
const LEVEL = REVIEW_TEXT.level;
const TIME = "time";

function factLines(em: Finding, level: VisitLevel | null): string[] {
  const alternative = emDetail(em).alternativeCode;
  const reason = textValue(em.detail.alternative_reason);
  return [
    level?.rail ? LEVEL.rails[level.rail.kind](level.rail.code) : null,
    level?.blocked ? LEVEL.blocked[level.blocked.reason](level.blocked.code) : null,
    alternative ? [REVIEW_TEXT.alternative(alternative), reason].filter(Boolean).join(" · ") : null,
  ].filter((line): line is string => line !== null);
}

export function VisitWhy({ em }: { em: Finding }) {
  const headingId = useId();
  const level = visitLevel(em);
  const tables = whyTables(em, level);
  const shown = tablesShown(tables, level);
  const why = findingWhy(em);
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-3">
      <div className="flex flex-col gap-1.5">
        <h2 id={headingId} className={MAJOR_HEADING}>
          {WORDS.title(isConfirmed(em) ? em.code_after : null)}
        </h2>
        {em.reasoning ? <p className="m-0 text-body-lg text-label-soft">{shown ? whySummary(em.reasoning, tables) : em.reasoning}</p> : null}
        {factLines(em, level).map((line) => (
          <p key={line} className="m-0 text-callout text-secondary">
            {line}
          </p>
        ))}
      </div>
      <div className="border-b border-hairline">
        {shown ? tables.map((table) => <WhyTableRow key={table.element} table={table} billed={em.code_before} defaultOpen={table.element !== TIME} />) : null}
        <WhyNeedsRow em={em} level={level} />
        {why ? (
          <Disclosure title={<span className="font-semibold">{WORDS.rules}</span>} heading="h4">
            <WhyBody why={why} />
          </Disclosure>
        ) : null}
      </div>
    </section>
  );
}
