import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { FilePreview, PreviewSameVisit, Provider } from "@/lib/api/types";
import { previewFiles } from "@/lib/api/uploads";
import { entryStatus, type References } from "../uploadEntries";
import { useUploadEntries, type ProjectScope } from "../useUploadEntries";
import { CODE_SETS, filePreview, held } from "./uploadFixtures";

vi.mock("@/lib/api/uploads", async (original) => ({ ...(await original<typeof import("@/lib/api/uploads")>()), previewFiles: vi.fn() }));

const PROVIDERS: Provider[] = [
  { id: "prov-1", name: "Elena Varga", credential: "MD", place_code: "11", payer: null, active: true } as Provider,
  { id: "prov-2", name: "Rena Ortiz", credential: "DO", place_code: "31", payer: null, active: true } as Provider,
];
const PLACES = [
  { code: "11", name: "Office" },
  { code: "31", name: "Skilled nursing facility" },
];
const HELD: PreviewSameVisit = { note_id: "note-9", provider_id: "prov-1", service_date: "2026-11-25", file_name: "visit.pdf" };

function onlyProvider(id: string): References {
  return { providers: PROVIDERS.filter((provider) => provider.id === id), places: PLACES, payers: [], codeSets: CODE_SETS };
}

function pdf(name: string): File {
  return new File([`%PDF ${name}`], name, { type: "application/pdf" });
}

function preview(file: File, change: Partial<FilePreview> = {}): FilePreview {
  return filePreview({ file_name: file.name, cpt: "99310", provider_id: "prov-1", service_date: "2026-11-25", ...change });
}

interface HookProps {
  references: References;
  project: ProjectScope;
}

function renderEntries(project: ProjectScope) {
  return renderHook(({ references, project: scope }: HookProps) => useUploadEntries(references, 40, scope), {
    initialProps: { references: onlyProvider(project.providerId), project },
  });
}

beforeEach(() => {
  vi.mocked(previewFiles).mockReset();
});

describe("a project's files on page one", () => {
  it("keeps a file regular work already holds in a new project, which holds no notes yet, and still marks a second copy of a chosen file", async () => {
    vi.mocked(previewFiles).mockImplementation(async (files) => files.map((file) => preview(file, { duplicate: true, same_visits: [HELD] })));
    const { result } = renderEntries({ id: null, providerId: "prov-1" });

    await act(async () => {
      await result.current.addFiles([pdf("visit.pdf"), pdf("visit.pdf")]);
    });

    expect(vi.mocked(previewFiles).mock.calls[0]?.[1]).toBeUndefined();
    expect(result.current.entries.map(entryStatus)).toEqual(["ready", "duplicate"]);
    expect(result.current.entries.map((entry) => [entry.serverDuplicate, entry.sameVisits])).toEqual([
      [false, []],
      [false, []],
    ]);
  });

  it("reads page one within an existing project and keeps the files that project already holds left out", async () => {
    vi.mocked(previewFiles).mockImplementation(async (files) => files.map((file) => preview(file, { duplicate: true })));
    const { result } = renderEntries({ id: "project-1", providerId: "prov-1" });
    const visit = pdf("visit.pdf");

    await act(async () => {
      await result.current.addFiles([visit]);
    });

    expect(previewFiles).toHaveBeenCalledWith([visit], "project-1", expect.any(AbortSignal));
    expect(result.current.entries.map(entryStatus)).toEqual(["uploaded"]);
  });

  it("keeps the chosen files when the new project's provider changes, moving them and their place, even those still being read", async () => {
    const reading = held();
    vi.mocked(previewFiles).mockImplementation(async (files) => {
      await reading.wait;
      return files.map((file) => preview(file));
    });
    const { result, rerender } = renderEntries({ id: null, providerId: "prov-1" });
    let adding: Promise<void> = Promise.resolve();
    act(() => {
      adding = result.current.addFiles([pdf("a.pdf"), pdf("b.pdf")]);
    });

    rerender({ references: onlyProvider("prov-2"), project: { id: null, providerId: "prov-2" } });
    await act(async () => {
      reading.release();
      await adding;
    });

    expect(result.current.entries.map((entry) => [entry.file.name, entry.providerId, entry.placeCode])).toEqual([
      ["a.pdf", "prov-2", "31"],
      ["b.pdf", "prov-2", "31"],
    ]);

    rerender({ references: onlyProvider("prov-1"), project: { id: null, providerId: "prov-1" } });

    expect(result.current.entries.map((entry) => [entry.providerId, entry.placeCode, entryStatus(entry)])).toEqual([
      ["prov-1", "11", "ready"],
      ["prov-1", "11", "ready"],
    ]);
  });
});
