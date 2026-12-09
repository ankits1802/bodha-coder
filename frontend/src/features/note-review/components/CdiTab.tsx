"use client";

import { useId, type ReactNode } from "react";
import type { CodeLinkingOpportunity } from "@/lib/api/types";
import { cdiScore, codeLinks, medicalNecessity, meatRows, specificityGaps } from "../cdiView";
import { REVIEW_TEXT } from "../strings";
import type { ReviewTabProps } from "../tabProps";
import { DetailRow } from "./DetailRow";
import { GapRow } from "./GuidanceRows";
import { MeatList } from "./MeatList";
import { NecessityHero } from "./NecessityHero";
import { SectionLabel } from "./SectionLabel";

const WORDS = REVIEW_TEXT.cdi;

function Group({ label, children }: { label: string; children: ReactNode }) {
  const headingId = useId();
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2">
      <SectionLabel id={headingId}>{label}</SectionLabel>
      <div className="border-b border-hairline">{children}</div>
    </section>
  );
}

function LinkRow({ link, index }: { link: CodeLinkingOpportunity; index: number }) {
  return (
    <DetailRow id={`link:${index}`} title={link.diagnosis}>
      <p className="m-0 text-body leading-relaxed">{link.suggestion}</p>
      {link.relatedFindings ? (
        <p className="m-0 flex flex-col gap-0.5 text-callout text-secondary">
          <span className="text-caption font-semibold">{WORDS.related}</span>
          <span>{link.relatedFindings}</span>
        </p>
      ) : null}
    </DetailRow>
  );
}

export function CdiTab({ detail }: Pick<ReviewTabProps, "detail">) {
  const necessity = medicalNecessity(detail);
  const score = cdiScore(detail);
  const meat = meatRows(detail.findings);
  const gaps = specificityGaps(detail.findings);
  const links = codeLinks(detail);
  const empty = necessity === null && score === null && meat.length === 0 && gaps.length === 0 && links.length === 0;
  return (
    <div className="flex flex-col gap-9">
      {necessity !== null || score !== null ? <NecessityHero necessity={necessity} score={score} /> : null}
      {meat.length > 0 ? <MeatList rows={meat} /> : null}
      {gaps.length > 0 ? (
        <Group label={WORDS.gaps}>
          {gaps.map((gap) => (
            <GapRow key={gap.key} gap={gap} />
          ))}
        </Group>
      ) : null}
      {links.length > 0 ? (
        <Group label={WORDS.links}>
          {links.map((link, index) => (
            <LinkRow key={`${link.diagnosis}-${index}`} link={link} index={index} />
          ))}
        </Group>
      ) : null}
      {empty ? <p className="m-0 py-6 text-secondary">{REVIEW_TEXT.nothingHere}</p> : null}
    </div>
  );
}
