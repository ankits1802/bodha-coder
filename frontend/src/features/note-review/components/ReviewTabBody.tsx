"use client";

import type { FocusEvent } from "react";
import { ARROW_REGION } from "@/components/shared/shortcuts/registry";
import type { ReviewTab } from "../reviewView";
import type { ReviewTabProps } from "../tabProps";
import { FINDING_KEY_ATTRIBUTE } from "../useFindingFocus";
import { AuditTab } from "./AuditTab";
import { CdiTab } from "./CdiTab";
import { OverviewTab } from "./OverviewTab";
import { QuestionsTab } from "./QuestionsTab";

export function ReviewTabBody({ tab, props }: { tab: ReviewTab; props: ReviewTabProps }) {
  if (tab === "cdi") return <CdiTab detail={props.detail} />;
  if (tab === "audit") return <AuditTab detail={props.detail} groups={props.groups} />;

  function onFocus(event: FocusEvent<HTMLDivElement>): void {
    const key = (event.target as HTMLElement).closest(`[${FINDING_KEY_ATTRIBUTE}]`)?.getAttribute(FINDING_KEY_ATTRIBUTE);
    if (key) props.onFocusFinding(key);
  }

  return (
    <div {...{ [ARROW_REGION]: "" }} onFocus={onFocus}>
      {tab === "questions" ? <QuestionsTab {...props} /> : <OverviewTab {...props} />}
    </div>
  );
}
