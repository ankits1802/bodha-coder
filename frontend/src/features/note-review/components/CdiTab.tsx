"use client";

import { cdiScore, medicalNecessity, meatRows, specificityGaps } from "../cdiView";
import type { ReviewTabProps } from "../tabProps";
import { CdiDetails, ClaimSection, GapList, GuidanceSection } from "./CdiSections";
import { DocumentedSection } from "./DecisionSections";
import { MeatList } from "./MeatList";
import { NecessityHero } from "./NecessityHero";

export function CdiTab(props: ReviewTabProps) {
  const { detail } = props;
  const necessity = medicalNecessity(detail);
  const score = cdiScore(detail);
  const meat = meatRows(detail.findings);
  const gaps = specificityGaps(detail.findings);
  return (
    <div className="flex flex-col gap-10">
      {necessity !== null || score !== null ? <NecessityHero necessity={necessity} score={score} /> : null}
      {meat.length > 0 ? <MeatList rows={meat} /> : null}
      {gaps.length > 0 ? <GapList gaps={gaps} /> : null}
      <DocumentedSection {...props} />
      <GuidanceSection detail={detail} />
      <ClaimSection {...props} />
      <CdiDetails {...props} />
    </div>
  );
}
