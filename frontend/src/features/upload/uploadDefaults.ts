import { VISIT_TYPES } from "@/lib/labels";
import { parseCodeList } from "@/lib/validation";
import { includedEntries, newEntry, placed, usualPlace, type Placement, type References, type UploadEntry } from "./uploadEntries";
import { providerPayer } from "./uploadPayers";

type Fillable = keyof Placement;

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

export function soleProvider(references: References): string | null {
  const [only] = references.providers;
  return references.providers.length === 1 && only ? only.id : null;
}

export function startingEntry(file: File, id: string, references: References): UploadEntry {
  const entry = newEntry(file, id);
  const only = soleProvider(references);
  return only ? { ...placed(entry, { providerId: only }, references), placeCode: "" } : entry;
}

function soleValue(entries: UploadEntry[], key: Fillable): string {
  const filled = entries.map((entry) => entry[key]).filter(Boolean);
  const values = new Set(filled);
  const [only] = values;
  return values.size === 1 && only && filled.length * 2 > entries.length ? only : "";
}

function filled(entry: UploadEntry, shared: Record<Fillable, string>, references: References): UploadEntry {
  const providerId = entry.providerId || shared.providerId;
  const usual = entry.placeCode || usualPlace(providerId, references) || "";
  const placeCode = usual || shared.placeCode;
  const serviceDate = entry.serviceDate || shared.serviceDate;
  const guessed = providerId !== entry.providerId || placeCode !== usual || serviceDate !== entry.serviceDate;
  if (!guessed && placeCode === entry.placeCode) return entry;
  const payer = providerId === entry.providerId ? {} : providerPayer(entry, providerId, references);
  return { ...entry, ...payer, providerId, placeCode, serviceDate, check: entry.check || guessed };
}

function withVisitTypes(entries: UploadEntry[], ids: readonly string[]): UploadEntry[] {
  const read = new Set(ids);
  return entries.map((entry) =>
    read.has(entry.id) && entry.visitType === null ? { ...entry, visitType: visitTypeFor(entry.billed) } : entry,
  );
}

export function previewDefaults(entries: UploadEntry[], ids: readonly string[], references: References): UploadEntry[] {
  return withBatchDefaults(withVisitTypes(entries, ids), references);
}

export function withBatchDefaults(entries: UploadEntry[], references: References): UploadEntry[] {
  const included = new Set(includedEntries(entries));
  const shared: Record<Fillable, string> = {
    providerId: soleValue([...included], "providerId"),
    serviceDate: soleValue([...included], "serviceDate"),
    placeCode: soleValue([...included], "placeCode"),
  };
  return entries.map((entry) => (included.has(entry) ? filled(entry, shared, references) : entry));
}
