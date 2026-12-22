import type { SourceDetail } from "@/lib/api/types";
import { newEntry, type UploadEntry } from "../../uploadEntries";

export function heldFile(change: Partial<SourceDetail> = {}): SourceDetail {
  return {
    id: "source-1",
    file_name: "clinic.pdf",
    channel: "upload",
    project_id: null,
    pages: 4,
    state: "waiting",
    error: null,
    created_at: "2026-12-22T10:00:00+00:00",
    notes: 2,
    revision: 0,
    proposed: [
      { pages: [2, 3], patient: "Ana Cole", birth_date: "1959-03-14", service_date: "2026-11-20", provider: "Elena Varga", problems: [] },
      { pages: [4], patient: "Ben Hart", birth_date: null, service_date: "2026-11-21", provider: "Elena Varga", problems: ["same_visit"] },
    ],
    left_out: [1],
    chosen: [],
    parts: [],
    ...change,
  };
}

export const SPLIT_FILE = heldFile({
  state: "placing",
  revision: 1,
  chosen: [[2, 3], [4]],
  parts: [
    { id: "part-1", name: "Note 1 of 2, pages 2-3.pdf", pages: [2, 3], outcome: null, note_id: null },
    { id: "part-2", name: "Note 2 of 2, page 4.pdf", pages: [4], outcome: null, note_id: null },
  ],
});

export function partEntry(id: string, change: Partial<UploadEntry> = {}): UploadEntry {
  const entry = newEntry(new File([], `${id}.pdf`, { type: "application/pdf" }), `file-${id}`);
  const part = { id, sourceId: "source-1", original: "clinic.pdf", pages: [2, 3] };
  return { ...entry, part, providerId: "prov-a", serviceDate: "2026-11-20", placeCode: "11", billed: "99213", pageOne: "read", ...change };
}
