import type { PracticeSummary } from "@/lib/api/types";

export const COMPLETE_TIER: Pick<PracticeSummary, "service_tier" | "entitled_checks" | "check_tiers" | "can_ask_providers"> = {
  service_tier: "complete",
  entitled_checks: { em: true, icd: true, cdi: true, audit: true, mips: true, hcc: true },
  check_tiers: { em: "coding", icd: "coding", cdi: "complete", audit: "coding", mips: "complete", hcc: "complete" },
  can_ask_providers: true,
};
