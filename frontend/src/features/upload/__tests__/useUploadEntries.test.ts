import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { FilePreview, Provider } from "@/lib/api/types";
import { previewFiles } from "@/lib/api/uploads";
import { entryStatus, includedEntries, type References } from "../uploadEntries";
import { useUploadEntries } from "../useUploadEntries";
import { CODE_SETS, held } from "./uploadFixtures";

vi.mock("@/lib/api/uploads", async (original) => ({ ...(await original<typeof import("@/lib/api/uploads")>()), previewFiles: vi.fn() }));

const MAX_FILE_MB = 40;
const OLDER_RULES = "Visit levels before 1 Jan 2023 follow the older E/M rules";
const REFERENCES: References = {
  providers: [{ id: "prov-1", name: "Elena Varga", credential: "MD", place_code: "11", payer: null, active: true } as Provider],
  places: [{ code: "11", name: "Office" }],
  payers: [],
  codeSets: CODE_SETS,
};

const READ: FilePreview = {
  file_name: "visit.pdf",
  cpt: "99213",
  note_code: null,
  duplicate: false,
  needs_split: false,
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

function pdfs(count: number): File[] {
  return Array.from({ length: count }, (_, index) => new File([`%PDF ${index}`], `visit-${index}.pdf`, { type: "application/pdf" }));
}

function answeredLater(): () => void {
  const answers = held();
  vi.mocked(previewFiles).mockImplementation(async (files) => {
    await answers.wait;
    return files.map((file) => ({ ...READ, file_name: file.name }));
  });
  return answers.release;
}

function signalsSent(): (AbortSignal | undefined)[] {
  return vi.mocked(previewFiles).mock.calls.map(([, , signal]) => signal);
}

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
    expect(result.current.entries[0]?.codeSetGap?.reason).toBe(OLDER_RULES);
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

    act(() => result.current.refuse(id, `Visit.pdf: ${OLDER_RULES}`));

    expect(result.current.entries.map((entry) => [entryStatus(entry), entry.refusal])).toEqual([["refused", `Visit.pdf: ${OLDER_RULES}`]]);
  });
});

describe("page-one reads no longer wanted", () => {
  it("stop when the upload page goes away, and nothing more is sent", async () => {
    const release = answeredLater();
    const { result, unmount } = renderHook(() => useUploadEntries(REFERENCES, MAX_FILE_MB));
    let adding: Promise<void> = Promise.resolve();
    act(() => {
      adding = result.current.addFiles(pdfs(60));
    });
    expect(previewFiles).toHaveBeenCalledTimes(2);

    unmount();
    release();
    await adding;

    expect(previewFiles).toHaveBeenCalledTimes(2);
    expect(signalsSent().map((signal) => signal?.aborted)).toEqual([true, true]);
  });

  it("stop when Upload more starts again", async () => {
    const release = answeredLater();
    const { result } = renderHook(() => useUploadEntries(REFERENCES, MAX_FILE_MB));
    let adding: Promise<void> = Promise.resolve();
    act(() => {
      adding = result.current.addFiles(pdfs(60));
    });

    act(() => result.current.reset());
    await act(async () => {
      release();
      await adding;
    });

    expect(previewFiles).toHaveBeenCalledTimes(2);
    expect(signalsSent().map((signal) => signal?.aborted)).toEqual([true, true]);
    expect(result.current.entries).toEqual([]);
  });

  it("leave out the file of a row removed before its request went", async () => {
    const release = answeredLater();
    const files = pdfs(60);
    const { result } = renderHook(() => useUploadEntries(REFERENCES, MAX_FILE_MB));
    let adding: Promise<void> = Promise.resolve();
    act(() => {
      adding = result.current.addFiles(files);
    });
    const last = result.current.entries.find((entry) => entry.file === files[59]);

    act(() => result.current.remove(last?.id ?? ""));
    await act(async () => {
      release();
      await adding;
    });

    expect(vi.mocked(previewFiles).mock.calls.map(([sent]) => sent.length)).toEqual([20, 20, 19]);
    expect(vi.mocked(previewFiles).mock.calls[2]?.[0].map((file) => file.name)).toEqual(files.slice(40, 59).map((file) => file.name));
  });
});
