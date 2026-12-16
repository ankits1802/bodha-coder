import type { ComplianceDecision } from "@/lib/api/types";
import { REVIEW_TEXT } from "./strings";
import type { Decisions } from "./useDecisions";
import type { ReviewActions } from "./useReviewActions";

export function afterDecisions(actions: ReviewActions, decisions: Pick<Decisions, "saved">): ReviewActions {
  return {
    ...actions,
    approve: async () => {
      if (await decisions.saved()) await actions.approve();
    },
    decideCompliance: async (decision: ComplianceDecision, reason: string | null) =>
      (await decisions.saved()) ? actions.decideCompliance(decision, reason) : { ok: false as const, error: REVIEW_TEXT.decisionsNotSaved },
  };
}
