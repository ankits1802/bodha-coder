import { formatCount } from "@/lib/format";

export const VISIT_PATTERN_TEXT = {
  standing: { far_above: "Above practice", above: "Above practice", in_range: "In range", few: "Few visits", no_baseline: "No practice baseline" },
  visits: (count: number) => (count === 1 ? "1 visit" : `${formatCount(count)} visits`),
  coded: (coded: number, visits: number) => `${formatCount(coded)} of ${formatCount(visits)}`,
  patientsLabel: "Patients Seen Often",
  monthsLabel: "Months",
  facts: (first: string, second: string) => `${first} · ${second}`,
} as const;
