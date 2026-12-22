import { buildUploadForm } from "@/lib/api/uploads";
import type { FileDetail, PayerOption, Place, PreviewSameVisit, Provider } from "@/lib/api/types";
import { isIsoDate } from "@/lib/dates";
import { parseCodeList } from "@/lib/validation";
import type { PayerSource } from "./uploadPayers";

export type PageOne = "reading" | "read" | "unread" | "refused";

export interface SplitPart {
  id: string;
  sourceId: string;
  original: string;
  pages: readonly number[];
}

export interface UploadEntry {
  id: string;
  file: File;
  part: SplitPart | null;
  needsSplit: boolean;
  patientName: string | null;
  billed: string | null;
  noteCode: string | null;
  visitType: string | null;
  visitTypeChosen: boolean;
  providerId: string;
  serviceDate: string;
  placeCode: string;
  guessed: readonly PlacementField[];
  toCheck: readonly PlacementField[];
  pageOne: PageOne;
  refusal: string | null;
  payerId: string;
  payerSource: PayerSource | null;
  suggestedPayer: string | null;
  serverDuplicate: boolean;
  duplicate: boolean;
  keep: boolean;
  sameVisits: PreviewSameVisit[];
  uploadAnyway: boolean;
  codeSetGap: CodeSetGap | null;
}

export interface CodeSetGap {
  serviceDate: string;
  reason: string;
}

export interface CodeSetRange {
  from: string;
  through: string;
  visitRulesFrom: string;
}

export type Placement = Pick<UploadEntry, "providerId" | "serviceDate" | "placeCode">;
export type PlacementField = keyof Placement;
export type EntryField = PlacementField | "billed";
export type EntryEdit = Partial<Pick<UploadEntry, "billed" | "visitType" | "keep" | "uploadAnyway">>;
export type EntryStatus = "ready" | "check" | "fix" | "duplicate" | "uploaded" | "several" | "sameVisit" | "refused" | "noCodeSet" | "noCodes";

export interface References {
  providers: Provider[];
  places: Place[];
  payers: PayerOption[];
  codeSets: CodeSetRange;
}

export interface Blockers {
  placement: UploadEntry[];
  check: UploadEntry[];
  fix: UploadEntry[];
}

export const PLACEMENT_FIELDS: readonly PlacementField[] = ["providerId", "serviceDate", "placeCode"];

const LEFT_OUT: readonly EntryStatus[] = ["duplicate", "uploaded", "several", "sameVisit", "refused", "noCodeSet"];

export function newEntry(file: File, id: string): UploadEntry {
  return {
    id,
    file,
    part: null,
    needsSplit: false,
    patientName: null,
    billed: null,
    noteCode: null,
    visitType: null,
    visitTypeChosen: false,
    providerId: "",
    serviceDate: "",
    placeCode: "",
    guessed: [],
    toCheck: [],
    pageOne: "reading",
    refusal: null,
    payerId: "",
    payerSource: null,
    suggestedPayer: null,
    serverDuplicate: false,
    duplicate: false,
    keep: false,
    sameVisits: [],
    uploadAnyway: false,
    codeSetGap: null,
  };
}

export function withFields(fields: readonly PlacementField[], added: readonly PlacementField[]): PlacementField[] {
  return PLACEMENT_FIELDS.filter((field) => fields.includes(field) || added.includes(field));
}

export function withoutFields(fields: readonly PlacementField[], removed: readonly PlacementField[]): PlacementField[] {
  return fields.filter((field) => !removed.includes(field));
}

export function isStated(entry: UploadEntry, field: PlacementField): boolean {
  return Boolean(entry[field]) && !entry.guessed.includes(field);
}

export function withDuplicates(entries: UploadEntry[]): UploadEntry[] {
  const seen = new Set<string>();
  return entries.map((entry) => {
    const signature = entry.part?.id ?? `${entry.file.name}|${entry.file.size}`;
    const duplicate = seen.has(signature);
    seen.add(signature);
    return duplicate === entry.duplicate ? entry : { ...entry, duplicate, keep: duplicate && entry.keep };
  });
}

export function usualPlace(providerId: string, references: References): string | null {
  const provider = references.providers.find((item) => item.id === providerId);
  const code = provider?.place_code ?? null;
  return code && references.places.some((place) => place.code === code) ? code : null;
}

export function missingField(entry: UploadEntry): PlacementField | null {
  if (!entry.providerId) return "providerId";
  if (!isIsoDate(entry.serviceDate)) return "serviceDate";
  return entry.placeCode ? null : "placeCode";
}

export function hasPlacement(entry: UploadEntry): boolean {
  return missingField(entry) === null;
}

export function billedText(entry: UploadEntry): string {
  return entry.billed ?? entry.noteCode ?? "";
}

export function fromNote(entry: UploadEntry): boolean {
  return entry.billed === null && entry.noteCode !== null;
}

export function invalidCodes(entry: UploadEntry): string[] {
  return parseCodeList(billedText(entry)).invalid;
}

export function needsConfirm(entry: UploadEntry): boolean {
  return hasPlacement(entry) && entry.toCheck.length > 0;
}

export function isReady(entry: UploadEntry): boolean {
  return hasPlacement(entry) && !needsConfirm(entry) && invalidCodes(entry).length === 0;
}

export function blockingField(entry: UploadEntry): EntryField | null {
  const missing = missingField(entry);
  if (missing) return missing;
  if (invalidCodes(entry).length > 0) return "billed";
  return entry.toCheck[0] ?? null;
}

export function sameVisitOf(entry: UploadEntry): PreviewSameVisit | null {
  return entry.sameVisits.find((visit) => visit.provider_id === entry.providerId && visit.service_date === entry.serviceDate) ?? null;
}

export function entryStatus(entry: UploadEntry): EntryStatus {
  if (entry.pageOne === "refused") return "refused";
  if (entry.needsSplit) return entry.serverDuplicate ? "uploaded" : "several";
  if (entry.codeSetGap?.serviceDate === entry.serviceDate) return "noCodeSet";
  if (entry.duplicate && !entry.keep) return "duplicate";
  if (entry.serverDuplicate) return "uploaded";
  if (!entry.uploadAnyway && sameVisitOf(entry)) return "sameVisit";
  const parsed = parseCodeList(billedText(entry));
  if (parsed.invalid.length > 0) return "fix";
  if (entry.toCheck.length > 0 || !hasPlacement(entry)) return "check";
  return parsed.codes.length > 0 ? "ready" : "noCodes";
}

export function isLeftOut(status: EntryStatus): boolean {
  return LEFT_OUT.includes(status);
}

export function includedEntries(entries: UploadEntry[]): UploadEntry[] {
  return entries.filter((entry) => !isLeftOut(entryStatus(entry)));
}

export function blockers(entries: UploadEntry[]): Blockers {
  const included = includedEntries(entries);
  return {
    placement: included.filter((entry) => !hasPlacement(entry)),
    check: included.filter(needsConfirm),
    fix: included.filter((entry) => invalidCodes(entry).length > 0),
  };
}

export function readyEntries(entries: UploadEntry[]): UploadEntry[] {
  return includedEntries(entries).filter(isReady);
}

export function canStartUpload(entries: UploadEntry[]): boolean {
  const included = includedEntries(entries);
  return included.length > 0 && included.every(isReady);
}

export function uploadDetail(entry: UploadEntry): FileDetail {
  return {
    billed: entry.billed === null ? null : entry.billed.trim(),
    visit_type: entry.visitType,
    provider_id: entry.providerId,
    service_date: entry.serviceDate,
    place_code: entry.placeCode,
    payer: entry.payerId || null,
    upload_anyway: entry.uploadAnyway,
  };
}

export function uploadDetails(entries: UploadEntry[]): FileDetail[] {
  return includedEntries(entries).map(uploadDetail);
}

export function makeUploadForm(visitType: string, entries: UploadEntry[], run: string | null = null, projectId: string | null = null): FormData {
  const included = includedEntries(entries);
  return buildUploadForm(visitType, included.map((entry) => entry.file), uploadDetails(entries), run, projectId);
}

export function countByStatus(entries: UploadEntry[]): Record<EntryStatus, number> {
  const counts: Record<EntryStatus, number> = { ready: 0, check: 0, fix: 0, duplicate: 0, uploaded: 0, several: 0, sameVisit: 0, refused: 0, noCodeSet: 0, noCodes: 0 };
  for (const entry of entries) counts[entryStatus(entry)] += 1;
  return counts;
}

export function countOnPageOne(entries: UploadEntry[], state: PageOne): number {
  return entries.filter((entry) => entry.pageOne === state).length;
}

export function sharedValue(entries: UploadEntry[], key: PlacementField): string {
  const values = new Set(includedEntries(entries).map((entry) => entry[key]));
  const [only] = values;
  return values.size === 1 && only ? only : "";
}
