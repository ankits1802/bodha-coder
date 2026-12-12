import { Disclosure } from "@/components/ui/Disclosure";
import type { Finding } from "@/lib/api/types";
import { REVIEW_TEXT } from "../strings";
import type { VisitLevel } from "../visitLevel";
import { whyNeeds } from "../whyView";
import { WhyPart } from "./WhyTableRow";

const WORDS = REVIEW_TEXT.visitWhy;

function Lines({ lines }: { lines: string[] }) {
  return (
    <ul className="m-0 flex flex-col gap-0.5 pl-4.5 text-callout">
      {lines.map((line, index) => (
        <li key={`${index}-${line}`}>{line}</li>
      ))}
    </ul>
  );
}

export function WhyNeedsRow({ em, level }: { em: Finding; level: VisitLevel | null }) {
  const needs = whyNeeds(em, level);
  const count = needs.next.length + needs.gaps.length + (needs.recommendation ? 1 : 0);
  if (count === 0) return null;
  const title = needs.billed ? WORDS.needsTitle(needs.billed) : WORDS.nextTitle;
  const aside = needs.billed ? REVIEW_TEXT.cdi.notMet : WORDS.items(count);
  return (
    <Disclosure title={<span className="font-semibold">{title}</span>} aside={aside} heading="h4">
      {needs.recommendation ? <p className="m-0 text-callout">{needs.recommendation}</p> : null}
      {needs.gaps.length > 0 ? (
        <WhyPart title={em.code_before ? REVIEW_TEXT.level.needsOneOf(em.code_before) : REVIEW_TEXT.nextLevel}>
          <Lines lines={needs.gaps} />
        </WhyPart>
      ) : null}
      {needs.next.length > 0 ? (
        <WhyPart title={REVIEW_TEXT.nextLevel}>
          <Lines lines={needs.next} />
        </WhyPart>
      ) : null}
    </Disclosure>
  );
}
