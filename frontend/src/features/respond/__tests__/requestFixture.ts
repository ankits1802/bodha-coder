import type { ProviderRequest, ProviderRequests } from "@/lib/api/types";
import { SAVED_SIGNATURE } from "./signatureFixture";

export function providerRequest(changes: Partial<ProviderRequest> = {}): ProviderRequest {
  return {
    id: "request-1",
    status: "sent",
    purpose: "questions",
    patient: { name: "Reyes Marisol", age: 67, sex: "female" },
    service_date: "2026-11-25",
    visit_type: "Established patient",
    place_code: "11",
    place_name: "Office",
    requested_by: "Cora Lin",
    requested_at: "2026-12-03T15:00:00+00:00",
    answered_at: null,
    expires_at: "2026-12-06T15:00:00+00:00",
    questions: [
      { key: "dx:N18.30", text: "What stage is the kidney disease?", topic: "CKD, stable", context: [], options: ["Stage 3a", "Other"] },
    ],
    texts: [{ revision: 1, source: "document", text: "CKD, stable." }],
    addendum_text: null,
    attestation: "This is clinically accurate",
    level_change: null,
    level_rows: null,
    missing: [{ kind: "diagnosis", count: 1, elements: [] }],
    fixes: [{ kind: "diagnosis", text: "What stage is the kidney disease?", element: null, section: "questions" }],
    draft: null,
    preview: null,
    ...changes,
  };
}

export function providerRequests(requests: ProviderRequest[], signature = SAVED_SIGNATURE as typeof SAVED_SIGNATURE | null): ProviderRequests {
  return { practice_name: "Lakeside", provider_name: "Elena Varga, MD", signature, requests };
}
