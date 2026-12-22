import type { FilePreview } from "@/lib/api/types";
import type { PageOneOutcome } from "./previewChunks";
import {
  isStated,
  PLACEMENT_FIELDS,
  usualPlace,
  withFields,
  withoutFields,
  type CodeSetGap,
  type EntryEdit,
  type PageOne,
  type Placement,
  type PlacementField,
  type References,
  type UploadEntry,
} from "./uploadEntries";
import { previewPayer, providerPayer } from "./uploadPayers";

type PageOneField = FilePreview["to_check"][number];

const PAGE_ONE_FIELDS: Record<PlacementField, PageOneField> = { providerId: "provider", serviceDate: "service_date", placeCode: "place" };
const VISIT_FIELDS: readonly PlacementField[] = ["providerId", "serviceDate"];

function pageOneValues(preview: FilePreview): Placement {
  return {
    providerId: preview.provider_id ?? "",
    serviceDate: preview.service_date ?? "",
    placeCode: preview.place_read ? (preview.place_code ?? "") : "",
  };
}

function withPageOne(entry: UploadEntry, preview: FilePreview): UploadEntry {
  const found = pageOneValues(preview);
  const taken = PLACEMENT_FIELDS.filter((field) => found[field] && !isStated(entry, field));
  const unsure = taken.filter((field) => preview.to_check.includes(PAGE_ONE_FIELDS[field]));
  const next = { ...entry, guessed: withoutFields(entry.guessed, taken), toCheck: withFields(withoutFields(entry.toCheck, taken), unsure) };
  for (const field of taken) next[field] = found[field];
  return next;
}

function codeSetGapOf(preview: FilePreview): CodeSetGap | null {
  return preview.code_set_gap && preview.service_date ? { serviceDate: preview.service_date, reason: preview.code_set_gap } : null;
}

export function applyPreview(entries: UploadEntry[], ids: string[], previews: FilePreview[], references: References): UploadEntry[] {
  const byId = new Map(ids.map((id, index) => [id, previews[index]]));
  return entries.map((entry): UploadEntry => {
    const preview = byId.get(entry.id);
    if (!preview) return entry;
    const read = withPageOne(entry, preview);
    const billed = entry.billed ?? preview.cpt;
    return {
      ...read,
      ...previewPayer(entry, preview, read.providerId, references),
      patientName: entry.patientName ?? preview.patient_name,
      billed,
      noteCode: preview.note_code,
      pageOne: "read",
      refusal: null,
      serverDuplicate: preview.duplicate,
      needsSplit: preview.needs_split,
      sameVisits: preview.same_visits,
      codeSetGap: codeSetGapOf(preview),
    };
  });
}

function notRead(entries: UploadEntry[], ids: string[], refusal: string | null): UploadEntry[] {
  const failed = new Set(ids);
  const pageOne: PageOne = refusal === null ? "unread" : "refused";
  return entries.map((entry) => (failed.has(entry.id) ? { ...entry, pageOne, refusal } : entry));
}

export function afterPageOne(entries: UploadEntry[], ids: string[], outcome: PageOneOutcome, references: References): UploadEntry[] {
  if (outcome.kind === "read") return applyPreview(entries, ids, outcome.previews, references);
  return notRead(entries, ids, outcome.kind === "refused" ? outcome.reason : null);
}

function followingPlace(entry: UploadEntry, providerId: string, references: References): Partial<UploadEntry> {
  const usual = usualPlace(providerId, references);
  if (!usual || isStated(entry, "placeCode")) return {};
  return { placeCode: usual, guessed: withFields(entry.guessed, ["placeCode"]), toCheck: withoutFields(entry.toCheck, ["placeCode"]) };
}

function movedVisit(entry: UploadEntry, change: Partial<Placement>): boolean {
  return VISIT_FIELDS.some((field) => change[field] !== undefined && change[field] !== entry[field]);
}

export function placed(entry: UploadEntry, change: Partial<Placement>, references: References): UploadEntry {
  const fields = PLACEMENT_FIELDS.filter((field) => change[field] !== undefined);
  const uploadAnyway = entry.uploadAnyway && !movedVisit(entry, change);
  const next = { ...entry, ...change, uploadAnyway, guessed: withoutFields(entry.guessed, fields), toCheck: withoutFields(entry.toCheck, fields) };
  if (change.providerId === undefined) return next;
  const payer = providerPayer(entry, change.providerId, references);
  if (change.placeCode !== undefined) return { ...next, ...payer };
  return { ...next, ...payer, ...followingPlace(next, change.providerId, references) };
}

export function edited(entry: UploadEntry, change: EntryEdit): UploadEntry {
  const next = { ...entry, ...change };
  return change.visitType !== undefined ? { ...next, visitTypeChosen: true } : next;
}

export function confirmed(entry: UploadEntry): UploadEntry {
  return { ...entry, guessed: [], toCheck: [] };
}

export function pinnedProvider(entry: UploadEntry, providerId: string): UploadEntry {
  const fields: PlacementField[] = ["providerId"];
  return { ...entry, providerId, guessed: withoutFields(entry.guessed, fields), toCheck: withoutFields(entry.toCheck, fields) };
}
