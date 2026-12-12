import { useId } from "react";
import type { CodeLinkingOpportunity, Finding } from "@/lib/api/types";
import { codeLinks, type MeatRow } from "../cdiView";
import { SECTIONS } from "../reviewTabs";
import { REVIEW_TEXT } from "../strings";
import type { ReviewTabProps } from "../tabProps";
import { BilledSection, RiskSection, SupportedSection } from "./DecisionSections";
import { DetailRow } from "./DetailRow";
import { GuidanceSection, MipsDetail, PlanSection } from "./DetailSections";
import { GapRow } from "./GuidanceRows";
import { CdiHeading } from "./CdiHeading";
import { ClaimChecksSection, DaySection } from "./RemoteSections";

const WORDS = REVIEW_TEXT.cdi;

function EducationSection({ rows }: { rows: MeatRow[] }) {
  const taught = rows.filter((row) => row.meat !== null);
  if (taught.length === 0) return null;
  return (
    <DetailRow id={SECTIONS.education} title={WORDS.education} aside={WORDS.conditions(taught.length)}>
      <ul className="m-0 flex list-none flex-col gap-3 p-0">
        {taught.map((row) => (
          <li key={row.finding.key} className="flex flex-col gap-0.5">
            <span className="font-medium">{row.finding.title}</span>
            <span className="text-body text-label-soft">{row.meat}</span>
          </li>
        ))}
      </ul>
    </DetailRow>
  );
}

function LinkItem({ link }: { link: CodeLinkingOpportunity }) {
  return (
    <li className="flex flex-col gap-1">
      <span className="font-semibold">{link.diagnosis}</span>
      <span className="text-body leading-relaxed">{link.suggestion}</span>
      {link.relatedFindings ? (
        <span className="flex flex-col gap-0.5 text-callout text-secondary">
          <span className="text-caption font-semibold">{WORDS.related}</span>
          <span>{link.relatedFindings}</span>
        </span>
      ) : null}
    </li>
  );
}

function LinksSection({ links }: { links: CodeLinkingOpportunity[] }) {
  if (links.length === 0) return null;
  return (
    <DetailRow id={SECTIONS.links} title={WORDS.links} aside={WORDS.linksAside(links.length)}>
      <ul className="m-0 flex list-none flex-col gap-4 p-0">
        {links.map((link, index) => (
          <LinkItem key={`${link.diagnosis}-${index}`} link={link} />
        ))}
      </ul>
    </DetailRow>
  );
}

export function GapList({ gaps }: { gaps: Finding[] }) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <CdiHeading id={headingId}>{WORDS.gaps}</CdiHeading>
      <div className="border-b border-hairline">
        {gaps.map((gap) => (
          <GapRow key={gap.key} gap={gap} />
        ))}
      </div>
    </section>
  );
}

export function CdiDetails(props: ReviewTabProps & { meat: MeatRow[] }) {
  const { detail } = props;
  return (
    <section aria-label={WORDS.moved} className="border-b border-hairline">
      <EducationSection rows={props.meat} />
      <PlanSection detail={detail} />
      <LinksSection links={codeLinks(detail)} />
      <GuidanceSection detail={detail} />
      <DaySection noteId={detail.note.id} />
      {detail.analysis ? <ClaimChecksSection noteId={detail.note.id} claim={detail.claim} /> : null}
      <RiskSection {...props} />
      <MipsDetail findings={detail.findings} />
      <SupportedSection {...props} />
      <BilledSection {...props} />
    </section>
  );
}
