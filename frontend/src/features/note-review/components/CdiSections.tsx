import { useId, type ReactNode } from "react";
import type { CodeLinkingOpportunity, Finding } from "@/lib/api/types";
import { codeLinks } from "../cdiView";
import { SECTIONS } from "../reviewTabs";
import { REVIEW_TEXT } from "../strings";
import type { ReviewTabProps } from "../tabProps";
import { BilledSection, RiskSection, SupportedSection } from "./DecisionSections";
import { DetailRow } from "./DetailRow";
import { MipsDetail } from "./DetailSections";
import { GapRow } from "./GuidanceRows";
import { MajorHeading } from "./MajorHeading";
import { ClaimChecksSection, DaySection } from "./RemoteSections";

const WORDS = REVIEW_TEXT.cdi;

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
    <DetailRow id={SECTIONS.links} title={WORDS.links} aside={WORDS.linksAside(links.length)} defaultOpen>
      <ul className="m-0 flex list-none flex-col gap-4 p-0">
        {links.map((link, index) => (
          <LinkItem key={`${link.diagnosis}-${index}`} link={link} />
        ))}
      </ul>
    </DetailRow>
  );
}

function CdiSection({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <MajorHeading id={headingId} aside={aside}>
        {title}
      </MajorHeading>
      {children}
    </section>
  );
}

export function GapList({ gaps }: { gaps: Finding[] }) {
  return (
    <CdiSection title={WORDS.gaps}>
      <div className="border-b border-hairline">
        {gaps.map((gap) => (
          <GapRow key={gap.key} gap={gap} />
        ))}
      </div>
    </CdiSection>
  );
}

export function GuidanceSection({ detail }: Pick<ReviewTabProps, "detail">) {
  const guidance = detail.analysis?.cdi.summaryGuidance?.trim();
  if (!guidance) return null;
  return (
    <CdiSection title={REVIEW_TEXT.details.guidance}>
      <p className="m-0 text-body-lg leading-relaxed text-label-soft">{guidance}</p>
    </CdiSection>
  );
}

export function ClaimSection(props: ReviewTabProps) {
  const { detail } = props;
  return (
    <CdiSection title={WORDS.claims}>
      <div className="border-b border-hairline">
        {detail.analysis ? <ClaimChecksSection noteId={detail.note.id} claim={detail.claim} /> : null}
        <DaySection noteId={detail.note.id} />
        <BilledSection {...props} />
      </div>
    </CdiSection>
  );
}

export function CdiDetails(props: ReviewTabProps) {
  const { detail } = props;
  return (
    <section aria-label={WORDS.moved} className="border-b border-hairline empty:hidden">
      <LinksSection links={codeLinks(detail)} />
      <RiskSection {...props} />
      <MipsDetail findings={detail.findings} />
      <SupportedSection {...props} />
    </section>
  );
}
