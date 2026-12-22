import type { ComplianceDecision } from "@/lib/api/types";
import { REVIEW_TEXT } from "./strings";
import type { Decisions } from "./useDecisions";
import type { ReviewActions } from "./useReviewActions";

export function afterDecisions(actions: ReviewActions, decisions: Pick<Decisions, "saved" | "claimVersion">): ReviewActions {
  return {
    ...actions,
    approve: async () => {
      if (await decisions.saved()) await actions.approve(decisions.claimVersion());
    },
    decideCompliance: async (decision: ComplianceDecision, reason: string | null) =>
      (await decisions.saved()) ? actions.decideCompliance(decision, reason, decisions.claimVersion()) : { ok: false as const, error: REVIEW_TEXT.decisionsNotSaved },
  };
}
