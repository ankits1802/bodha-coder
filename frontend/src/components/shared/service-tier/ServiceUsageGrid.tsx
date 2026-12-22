import { monthLabel } from "@/components/shared/month-picker/months";
import { StatCell, StatGrid } from "@/components/ui/StatGrid";
import type { ServiceUsage } from "@/lib/api/types";
import { formatCents, formatCount } from "@/lib/format";
import { serviceLabel } from "@/lib/labels";
import { SERVICE_TEXT } from "./strings";

export function ServiceUsageGrid({ usage, trial = false }: { usage: ServiceUsage; trial?: boolean }) {
  const words = SERVICE_TEXT;
  const tierRate = usage.custom_rate ? `${words.tierRate} ${formatCents(usage.default_rate_cents)}` : undefined;
  return (
    <StatGrid label={words.label}>
      <StatCell label={words.tier} value={serviceLabel(usage)} />
      <StatCell label={words.rate} value={formatCents(usage.rate_cents)} note={tierRate} />
      <StatCell label={words.charts(monthLabel(usage.month))} value={formatCount(usage.charts)} />
      <StatCell label={words.amount} value={trial ? words.freeInTrial : formatCents(usage.amount_cents)} />
    </StatGrid>
  );
}
