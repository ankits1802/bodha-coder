import type { ClaimDetailsInput, ClaimDetailsView, ClaimDrug, ClaimVisitNeeds, DrugUnit } from "@/lib/api/types";
import { isNpiShaped } from "@/lib/validation";
import { NDC_PREFIX } from "./claimStatus";
import { CLAIM_DETAILS_TEXT } from "./strings";

export const DRUG_UNITS = Object.keys(CLAIM_DETAILS_TEXT.drugUnits) as DrugUnit[];

const NDC_PATTERN = /^(\d{11}|\d{4,5}-\d{3,4}-\d{1,2})$/;
const QUANTITY_PATTERN = /^\d{1,7}(\.\d{1,3})?$/;
const CLIA_PATTERN = /^\d{2}D\d{7}$/i;

export interface VisitDraft {
  facility_id: string;
  admission_date: string | null;
  referring_last: string;
  referring_first: string;
  referring_npi: string;
  clia_number: string;
  drugs: ClaimDrug[];
}

export type DrugErrors = Partial<Record<"ndc" | "quantity", string>>;
export type VisitErrors = Partial<Record<Exclude<keyof VisitDraft, "drugs">, string>> & { drugs?: Record<string, DrugErrors> };
export type VisitChange = (change: Partial<VisitDraft>) => void;
export type VisitInput = Pick<ClaimDetailsInput, keyof VisitDraft>;

export function visitDraftFrom({ details, visit }: ClaimDetailsView): VisitDraft {
  const isListed = visit.facilities.some((facility) => facility.id === details?.facility_id);
  return {
    facility_id: (isListed ? details?.facility_id : visit.suggested_facility) ?? "",
    admission_date: details?.admission_date ?? null,
    referring_last: details?.referring_last ?? "",
    referring_first: details?.referring_first ?? "",
    referring_npi: details?.referring_npi ?? "",
    clia_number: details?.clia_number ?? visit.clia_number ?? "",
    drugs: visit.drugs.map(({ code }) => details?.drugs.find((drug) => drug.code === code) ?? { code, ndc: "", quantity: "", unit: "ML" }),
  };
}

export function validateVisit(draft: VisitDraft, needs: ClaimVisitNeeds): VisitErrors {
  const words = CLAIM_DETAILS_TEXT.errors;
  const errors: VisitErrors = {};
  if (isReferred(draft)) {
    if (!draft.referring_last.trim()) errors.referring_last = words.required;
    if (!draft.referring_first.trim()) errors.referring_first = words.required;
    if (!isNpiShaped(draft.referring_npi)) errors.referring_npi = words.npi;
  }
  if (needs.has_lab && draft.clia_number.trim() && !CLIA_PATTERN.test(draft.clia_number.trim())) errors.clia_number = words.clia;
  const drugs = Object.fromEntries(draft.drugs.map((drug) => [drug.code, drugErrors(drug)] as const).filter(([, found]) => Object.keys(found).length > 0));
  if (Object.keys(drugs).length > 0) errors.drugs = drugs;
  return errors;
}

export function visitInputFrom(draft: VisitDraft): VisitInput {
  return {
    facility_id: draft.facility_id || null,
    admission_date: draft.admission_date,
    referring_last: draft.referring_last.trim() || null,
    referring_first: draft.referring_first.trim() || null,
    referring_npi: draft.referring_npi.trim() || null,
    clia_number: draft.clia_number.trim().toUpperCase() || null,
    drugs: draft.drugs.filter((drug) => drug.ndc.trim()).map((drug) => ({ ...drug, ndc: drug.ndc.trim(), quantity: drug.quantity.trim() })),
  };
}

export function stillMissing(missing: readonly string[], draft: VisitDraft): string[] {
  const filled = new Set(draft.drugs.filter((drug) => drug.ndc.trim() && drug.quantity.trim()).map((drug) => `${NDC_PREFIX}${drug.code}`));
  if (draft.facility_id) filled.add("facility");
  if (draft.admission_date) filled.add("admission_date");
  if (draft.clia_number.trim()) filled.add("clia");
  return missing.filter((key) => !filled.has(key));
}

function isReferred(draft: VisitDraft): boolean {
  return [draft.referring_last, draft.referring_first, draft.referring_npi].some((part) => part.trim() !== "");
}

function drugErrors(drug: ClaimDrug): DrugErrors {
  const words = CLAIM_DETAILS_TEXT.errors;
  const errors: DrugErrors = {};
  if (!drug.ndc.trim() && !drug.quantity.trim()) return errors;
  if (!NDC_PATTERN.test(drug.ndc.trim())) errors.ndc = words.ndc;
  if (!QUANTITY_PATTERN.test(drug.quantity.trim()) || Number(drug.quantity) <= 0) errors.quantity = words.quantity;
  return errors;
}
