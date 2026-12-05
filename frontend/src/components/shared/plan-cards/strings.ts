export const PLAN_CARD_TEXT = {
  free: "Free",
  trialLength: (days: number) => `for ${days} days`,
  custom: "Custom",
  customUnit: "for larger groups",
  perChart: "per chart",
  users: (count: number | null) => (count === null ? "Unlimited users" : `Up to ${count} users`),
  providers: (count: number | null) => (count === null ? "Unlimited providers" : `Up to ${count} providers`),
  everything: "Every feature included",
  arranged: "Rate arranged with Bodha",
} as const;
