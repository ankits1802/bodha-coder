import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { FilePreview, Provider } from "@/lib/api/types";
import { previewFiles } from "@/lib/api/uploads";
import { entryStatus, includedEntries, type References } from "../uploadEntries";
import { useUploadEntries } from "../useUploadEntries";

vi.mock("@/lib/api/uploads", async (original) => ({ ...(await original<typeof import("@/lib/api/uploads")>()), previewFiles: vi.fn() }));

const MAX_FILE_MB = 40;
const REFERENCES: References = {
  providers: [{ id: "prov-1", name: "Elena Varga", credential: "MD", place_code: "11", payer: null, active: true } as Provider],
  places: [{ code: "11", name: "Office" }],
  payers: [],
  codeSets: { from: "2023-01-01", through: "2027-09-30" },
};

const READ: FilePreview = {
  file_name: "visit.pdf",
  cpt: "99213",
  duplicate: false,
  same_visits: [],
  provider_id: "prov-1",
  service_date: "2026-11-24",
  code_set_gap: null,
  place_code: "11",
  place_read: true,
  patient_name: "Marisol Reyes",
  confidence: { provider: 1, service_date: 1, place: 1, patient: 1 },
  overall: 1,
  to_check: [],
  payer_id: null,
  payer_confidence: 0,
  payer_confident: false,
};

beforeEach(() => {
  vi.mocked(previewFiles).mockReset();
});

describe("useUploadEntries", () => {
  it("shows No code set on a row whose date is moved outside the code sets the server serves, and takes it back once corrected", async () => {
    vi.mocked(previewFiles).mockResolvedValue([READ]);
    const { result } = renderHook(() => useUploadEntries(REFERENCES, MAX_FILE_MB));
    await act(async () => {
      await result.current.addFiles([new File(["%PDF-1.7"], "visit.pdf", { type: "application/pdf" })]);
    });
    const id = result.current.entries[0]?.id ?? "";
    expect(result.current.entries.map(entryStatus)).not.toEqual(["noCodeSet"]);

    act(() => result.current.place(id, { serviceDate: "2022-12-31" }));
    expect(result.current.entries.map(entryStatus)).toEqual(["noCodeSet"]);
    expect(result.current.entries[0]?.codeSetGap?.reason).toBe("No code set for dates of service before 1 Jan 2023");
    expect(includedEntries(result.current.entries)).toEqual([]);

    act(() => result.current.place(id, { serviceDate: "2023-01-03" }));
    expect(result.current.entries.map(entryStatus)).not.toEqual(["noCodeSet"]);
    expect(includedEntries(result.current.entries)).toHaveLength(1);
  });

  it("leaves a file the server refused while sending out of the upload with the server's reason", async () => {
    vi.mocked(previewFiles).mockResolvedValue([READ]);
    const { result } = renderHook(() => useUploadEntries(REFERENCES, MAX_FILE_MB));
    await act(async () => {
      await result.current.addFiles([new File(["%PDF-1.7"], "visit.pdf", { type: "application/pdf" })]);
    });
    const id = result.current.entries[0]?.id ?? "";

    act(() => result.current.refuse(id, "Visit.pdf: No code set for dates of service before 1 Jan 2023"));

    expect(result.current.entries.map((entry) => [entryStatus(entry), entry.refusal])).toEqual([
      ["refused", "Visit.pdf: No code set for dates of service before 1 Jan 2023"],
    ]);
  });
});
