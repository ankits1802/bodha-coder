import type { ReactNode } from "react";
import type { PlanTerms } from "@/lib/api/types";
import { PLAN_LABELS } from "@/lib/labels";
import { CardFrame } from "./CardFrame";
import { cardPrice, limitLines } from "./planPrice";

interface PlanCardProps {
  terms: PlanTerms;
  trialDays: number;
  children?: ReactNode;
}

export function PlanCard({ terms, trialDays, children }: PlanCardProps) {
  return (
    <CardFrame title={PLAN_LABELS[terms.key]} price={cardPrice(terms, trialDays)} lines={limitLines(terms)}>
      {children}
    </CardFrame>
  );
}
