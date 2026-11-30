import type { ReactNode } from "react";
import type { PlanTier } from "@/lib/api/types";
import { SERVICE_TIER_LABELS } from "@/lib/labels";
import { CardFrame } from "./CardFrame";
import { tierLines, tierPrice } from "./planPrice";

interface TierCardProps {
  tier: PlanTier;
  rateCents?: number;
  title?: ReactNode;
  detailsId?: string;
  className?: string;
  children?: ReactNode;
}

export function TierCard({ tier, rateCents, title, detailsId, className, children }: TierCardProps) {
  return (
    <CardFrame
      title={title ?? SERVICE_TIER_LABELS[tier.tier]}
      price={tierPrice(tier, rateCents)}
      lines={tierLines(tier)}
      detailsId={detailsId}
      className={className}
    >
      {children}
    </CardFrame>
  );
}
