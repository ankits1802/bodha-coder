import { SHARED_TEXT } from "./strings";

export interface VisitFacts {
  patient: { name: string | null; age: number | null; sex: string | null };
  visit_type: string;
  place_name: string | null;
}

export function patientLine(visit: VisitFacts): string {
  const { name, age, sex } = visit.patient;
  const person = [age === null ? null : String(age), sex].filter((part) => part !== null && part !== "").join(", ");
  return [name ?? SHARED_TEXT.patient, person, visit.visit_type, visit.place_name].filter(Boolean).join(" · ");
}
