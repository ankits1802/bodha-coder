"use client";

import type { FocusEvent } from "react";
import { ARROW_REGION } from "@/components/shared/shortcuts/registry";
import type { ReviewTab } from "../reviewView";
import type { ReviewTabProps } from "../tabProps";
import { FINDING_KEY_ATTRIBUTE } from "../useFindingFocus";
import { AuditSection } from "./AuditSection";
import { CdiTab } from "./CdiTab";
import { FixTab } from "./FixTab";
import { OverviewTab } from "./OverviewTab";

function Body({ tab, props }: { tab: ReviewTab; props: ReviewTabProps }) {
  if (tab === "cdi") return <CdiTab {...props} />;
  if (tab === "fix") return <FixTab {...props} />;
  if (tab === "audit") return <AuditSection detail={props.detail} groups={props.groups} alone />;
  return <OverviewTab {...props} />;
}

export function ReviewTabBody({ tab, props }: { tab: ReviewTab; props: ReviewTabProps }) {
  function onFocus(event: FocusEvent<HTMLDivElement>): void {
    const key = (event.target as HTMLElement).closest(`[${FINDING_KEY_ATTRIBUTE}]`)?.getAttribute(FINDING_KEY_ATTRIBUTE);
    if (key) props.onFocusFinding(key);
  }

  return (
    <div {...{ [ARROW_REGION]: "" }} onFocus={onFocus}>
      <Body tab={tab} props={props} />
    </div>
  );
}
