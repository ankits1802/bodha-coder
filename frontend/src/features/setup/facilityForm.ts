import type { Facility, FacilityInput } from "@/lib/api/types";
import { isNpiShaped } from "@/lib/validation";
import { fieldError } from "./setupModel";
import { FACILITY_TEXT } from "./strings";

export interface FacilityDraft {
  name: string;
  place_code: string;
  npi: string;
  street: string;
  street_2: string;
  city: string;
  state: string;
  zip_code: string;
}

export type FacilityErrors = Partial<Record<keyof FacilityDraft, string>>;

const REQUIRED = ["name", "place_code", "street", "city", "state", "zip_code"] as const;
const ZIP_DIGITS = 5;
const ZIP_PLUS_FOUR = /^\d{5}-?\d{4}$/;

export function shownZip(zip: string): string {
  return zip.length > ZIP_DIGITS && !zip.includes("-") ? `${zip.slice(0, ZIP_DIGITS)}-${zip.slice(ZIP_DIGITS)}` : zip;
}

export function facilityDraftFrom(facility: Facility | null): FacilityDraft {
  return {
    name: facility?.name ?? "",
    place_code: facility?.place_code ?? "",
    npi: facility?.npi ?? "",
    street: facility?.street ?? "",
    street_2: facility?.street_2 ?? "",
    city: facility?.city ?? "",
    state: facility?.state ?? "",
    zip_code: shownZip(facility?.zip_code ?? ""),
  };
}

export function validateFacility(draft: FacilityDraft): FacilityErrors {
  const words = FACILITY_TEXT.dialog.errors;
  const errors: FacilityErrors = {};
  const state = fieldError("state", draft.state);
  if (state) errors.state = state;
  if (!ZIP_PLUS_FOUR.test(draft.zip_code.trim())) errors.zip_code = words.zip;
  if (draft.npi.trim() && !isNpiShaped(draft.npi)) errors.npi = words.npi;
  for (const field of REQUIRED) if (!draft[field].trim()) errors[field] = words.required;
  return errors;
}

export function facilityInputFrom(draft: FacilityDraft): FacilityInput {
  return {
    name: draft.name.trim(),
    place_code: draft.place_code,
    npi: draft.npi.trim() || null,
    street: draft.street.trim(),
    street_2: draft.street_2.trim() || null,
    city: draft.city.trim(),
    state: draft.state.trim().toUpperCase(),
    zip_code: draft.zip_code.trim(),
  };
}

export function facilityAddress(facility: Facility): string {
  const street = [facility.street, facility.street_2].filter(Boolean).join(", ");
  return FACILITY_TEXT.address(street, facility.city, facility.state, shownZip(facility.zip_code));
}
