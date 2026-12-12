import { Disclosure } from "@/components/ui/Disclosure";
import type { Finding } from "@/lib/api/types";
import { REVIEW_TEXT } from "../strings";
import type { VisitLevel } from "../visitLevel";
import { needsGroups, nextLevelLines, type NeedsGroup } from "../whyView";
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

function groupTitle(group: NeedsGroup, billed: string | null): string {
  if (group.element) return WORDS.tables[group.element];
  return billed ? REVIEW_TEXT.level.needsOneOf(billed) : WORDS.nextHeading;
}

export function WhyNeedsRow({ em, level }: { em: Finding; level: VisitLevel | null }) {
  const groups = needsGroups(em, level);
  const next = nextLevelLines(em);
  if (groups.length === 0 && next.length === 0) return null;
  const short = groups.length > 0 && em.code_before !== null;
  const title = short && em.code_before ? WORDS.needsTitle(em.code_before) : WORDS.nextTitle;
  const aside = short ? REVIEW_TEXT.cdi.notMet : WORDS.items(next.length);
  return (
    <Disclosure title={<span className="font-semibold">{title}</span>} aside={aside} heading="h4">
      {groups.map((group, index) => (
        <WhyPart key={`${group.element ?? "any"}-${index}`} title={groupTitle(group, em.code_before)}>
          {group.qualify !== null && group.element ? <span className="text-callout text-secondary">{WORDS.anyOf(group.qualify)}</span> : null}
          <Lines lines={group.lines} />
        </WhyPart>
      ))}
      {next.length > 0 ? (
        <WhyPart title={WORDS.nextHeading}>
          <Lines lines={next} />
        </WhyPart>
      ) : null}
    </Disclosure>
  );
}
