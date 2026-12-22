import type { FilePreview, UploadResult } from "@/lib/api/types";
import { newEntry, type CodeSetRange, type UploadEntry } from "../uploadEntries";

export const CODE_SETS: CodeSetRange = { from: "2023-01-01", through: "2027-09-30", visitRulesFrom: "2023-01-01" };

export function filePreview(change: Partial<FilePreview> = {}): FilePreview {
  return {
    file_name: "a.pdf",
    cpt: null,
    note_code: null,
    duplicate: false,
    same_visits: [],
    provider_id: null,
    service_date: null,
    code_set_gap: null,
    place_code: null,
    place_read: false,
    needs_split: false,
    patient_name: null,
    confidence: { provider: 0, service_date: 0, place: 0, patient: 0 },
    overall: 0,
    to_check: [],
    payer_id: null,
    payer_confidence: 0,
    payer_confident: false,
    ...change,
  };
}

export function acceptedAll(form: FormData): UploadResult {
  const names = (form.getAll("files") as File[]).map((file) => file.name);
  return { batch_id: "batch-1", batch_ids: ["batch-1"], run_id: "run-1", accepted: names, duplicates: [], same_visits: [], outside_codes: [] };
}

export function held(): { wait: Promise<void>; release: () => void } {
  let release: () => void = () => undefined;
  const wait = new Promise<void>((resolve) => {
    release = resolve;
  });
  return { wait, release };
}

export function sendableEntry(index: number): UploadEntry {
  const file = new File([`%PDF ${index}`], `visit-${index}.pdf`, { type: "application/pdf" });
  return { ...newEntry(file, `file-${index}`), providerId: "prov-a", serviceDate: "2026-01-01", placeCode: "11", billed: "99213", pageOne: "read" };
}
