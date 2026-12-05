import { VISIT_TYPES } from "@/lib/labels";
import { parseCodeList } from "@/lib/validation";

const [ESTABLISHED, NEW_PATIENT] = VISIT_TYPES;

const NEW_PATIENT_CODES = new Set([
  "99202",
  "99203",
  "99204",
  "99205",
  "99341",
  "99342",
  "99344",
  "99345",
  "99381",
  "99382",
  "99383",
  "99384",
  "99385",
  "99386",
  "99387",
]);

const ESTABLISHED_CODES = new Set([
  "99211",
  "99212",
  "99213",
  "99214",
  "99215",
  "99347",
  "99348",
  "99349",
  "99350",
  "99391",
  "99392",
  "99393",
  "99394",
  "99395",
  "99396",
  "99397",
]);

export function visitTypeFor(billed: string | null): string | null {
  const codes = parseCodeList(billed ?? "").codes;
  if (codes.some((code) => NEW_PATIENT_CODES.has(code))) return NEW_PATIENT;
  if (codes.some((code) => ESTABLISHED_CODES.has(code))) return ESTABLISHED;
  return null;
}
