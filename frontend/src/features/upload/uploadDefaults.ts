import {
  includedEntries,
  isStated,
  newEntry,
  usualPlace,
  withFields,
  type PlacementField,
  type References,
  type UploadEntry,
} from "./uploadEntries";
import { providerPayer } from "./uploadPayers";

interface BatchValue {
  most: string;
  shared: string;
}

type BatchValues = Record<PlacementField, BatchValue>;

export function soleProvider(references: References): string | null {
  const [only] = references.providers;
  return references.providers.length === 1 && only ? only.id : null;
}

export function startingEntry(file: File, id: string, references: References): UploadEntry {
  const entry = newEntry(file, id);
  const only = soleProvider(references);
  if (!only) return entry;
  return { ...entry, ...providerPayer(entry, only, references), providerId: only, guessed: ["providerId"] };
}

function batchValue(entries: UploadEntry[], field: PlacementField): BatchValue {
  const votes = new Map<string, number>();
  for (const entry of entries) {
    if (isStated(entry, field)) votes.set(entry[field], (votes.get(entry[field]) ?? 0) + 1);
  }
  const [leader] = [...votes].sort((first, second) => second[1] - first[1]);
  const most = leader && leader[1] * 2 > entries.length ? leader[0] : "";
  return { most, shared: votes.size === 1 ? most : "" };
}

function guessed(entry: UploadEntry, field: PlacementField, value: string): UploadEntry {
  if (entry[field] || !value) return entry;
  return { ...entry, [field]: value, guessed: withFields(entry.guessed, [field]), toCheck: withFields(entry.toCheck, [field]) };
}

function withProvider(entry: UploadEntry, value: string, references: References): UploadEntry {
  const next = guessed(entry, "providerId", value);
  return next === entry ? entry : { ...next, ...providerPayer(entry, next.providerId, references) };
}

function withPlace(entry: UploadEntry, place: BatchValue, references: References): UploadEntry {
  if (entry.placeCode) return entry;
  if (place.shared) return guessed(entry, "placeCode", place.shared);
  const usual = usualPlace(entry.providerId, references);
  return usual ? { ...entry, placeCode: usual, guessed: withFields(entry.guessed, ["placeCode"]) } : entry;
}

function flagged(entry: UploadEntry, batch: BatchValues): UploadEntry {
  const disagreeing = entry.guessed.filter((field) => batch[field].most && batch[field].most !== entry[field]);
  return disagreeing.length === 0 ? entry : { ...entry, toCheck: withFields(entry.toCheck, disagreeing) };
}

function filled(entry: UploadEntry, batch: BatchValues, references: References): UploadEntry {
  const provided = withProvider(entry, batch.providerId.shared, references);
  const dated = guessed(provided, "serviceDate", batch.serviceDate.shared);
  return flagged(withPlace(dated, batch.placeCode, references), batch);
}

export function withBatchDefaults(entries: UploadEntry[], references: References): UploadEntry[] {
  const included = includedEntries(entries);
  const batch: BatchValues = {
    providerId: batchValue(included, "providerId"),
    serviceDate: batchValue(included, "serviceDate"),
    placeCode: batchValue(included, "placeCode"),
  };
  const fillable = new Set(included.filter((entry) => entry.pageOne === "read"));
  return entries.map((entry) => (fillable.has(entry) ? filled(entry, batch, references) : entry));
}
