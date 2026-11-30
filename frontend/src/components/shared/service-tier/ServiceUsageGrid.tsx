import { monthLabel } from "@/components/shared/month-picker/months";
import { StatCell, StatGrid } from "@/components/ui/StatGrid";
import type { ServiceUsage } from "@/lib/api/types";
import { formatCents, formatCount } from "@/lib/format";
import { SERVICE_TIER_LABELS } from "@/lib/labels";
import { SERVICE_TEXT } from "./strings";

export function ServiceUsageGrid({ usage }: { usage: ServiceUsage }) {
  const words = SERVICE_TEXT;
  const tierRate = usage.custom_rate ? `${words.tierRate} ${formatCents(usage.default_rate_cents)}` : undefined;
  return (
    <StatGrid label={words.label}>
      <StatCell label={words.tier} value={SERVICE_TIER_LABELS[usage.tier]} />
      <StatCell label={words.rate} value={formatCents(usage.rate_cents)} note={tierRate} />
      <StatCell label={words.charts(monthLabel(usage.month))} value={formatCount(usage.charts)} />
      <StatCell label={words.amount} value={formatCents(usage.amount_cents)} />
    </StatGrid>
  );
}
