import { request, requestNothing } from "./client";
import type { Created, FacilitiesView, FacilityInput } from "./types";

const FACILITIES = "/api/practice/facilities";
const facilityPath = (facilityId: string): string => `${FACILITIES}/${encodeURIComponent(facilityId)}`;

export function getFacilities(): Promise<FacilitiesView> {
  return request<FacilitiesView>(FACILITIES);
}

export function addFacility(facility: FacilityInput): Promise<Created> {
  return request<Created>(FACILITIES, { body: facility });
}

export function changeFacility(facilityId: string, facility: FacilityInput): Promise<void> {
  return requestNothing(facilityPath(facilityId), { method: "PUT", body: facility });
}

export function removeFacility(facilityId: string): Promise<void> {
  return requestNothing(facilityPath(facilityId), { method: "DELETE" });
}

export function saveClia(cliaNumber: string | null): Promise<void> {
  return requestNothing("/api/practice/clia", { method: "PUT", body: { clia_number: cliaNumber } });
}
