export const SERVICE_TEXT = {
  label: "Service tier",
  tier: "Service tier",
  rate: "Per chart",
  tierRate: "Tier rate",
  charts: (month: string) => `Charts read in ${month}`,
  amount: "This month",
  freeInTrial: "Free in your trial",
} as const;
