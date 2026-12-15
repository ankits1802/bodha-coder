import { beforeEach, describe, expect, it, vi } from "vitest";
import { getPayers } from "@/lib/api/notes";
import { ApiError } from "@/lib/api/errors";
import type { Place, Provider, UploadLimits } from "@/lib/api/types";
import { getPickerConfig, getPlaces, getProviders, getUploadLimits } from "@/lib/api/uploads";
import { reportError } from "@/lib/errorReports/client";
import { loadReferences } from "../uploadReferences";
import { PICKER } from "./googleDriveFakes";

vi.mock("@/lib/errorReports/client", () => ({ reportError: vi.fn() }));
vi.mock("@/lib/api/notes", () => ({ getPayers: vi.fn() }));
vi.mock("@/lib/api/uploads", () => ({ getPickerConfig: vi.fn(), getPlaces: vi.fn(), getProviders: vi.fn(), getUploadLimits: vi.fn() }));

const PROVIDERS = [
  { id: "provider-1", active: true },
  { id: "provider-2", active: false },
] as Provider[];
const PLACES: Place[] = [{ code: "31", name: "Skilled nursing facility" }];
const LIMITS: UploadLimits = { max_file_mb: 50, code_sets_from: "2023-01-01", code_sets_through: "2026-12-31", visit_rules_from: "2023-01-01" };

beforeEach(() => {
  vi.mocked(reportError).mockClear();
  vi.mocked(getProviders).mockResolvedValue(PROVIDERS);
  vi.mocked(getPlaces).mockResolvedValue(PLACES);
  vi.mocked(getPayers).mockResolvedValue([]);
  vi.mocked(getUploadLimits).mockResolvedValue(LIMITS);
  vi.mocked(getPickerConfig).mockResolvedValue(PICKER);
});

describe("the Google Drive settings on the upload screens", () => {
  it("passes the Picker settings on when the server answers", async () => {
    const references = await loadReferences();
    expect(references.picker).toEqual(PICKER);
    expect(reportError).not.toHaveBeenCalled();
  });

  it("hides Google Drive and keeps the rest of the screen when the Picker settings fail, reporting only the status", async () => {
    vi.mocked(getPickerConfig).mockRejectedValue(new ApiError(503, "unavailable", "Service unavailable"));

    const references = await loadReferences();

    expect(references.picker).toBeNull();
    expect(references.maxFileMb).toBe(50);
    expect(references.providers.map((provider) => provider.id)).toEqual(["provider-1"]);
    expect(references.places).toEqual(PLACES);
    expect(vi.mocked(reportError).mock.calls.map(([error]) => (error as Error).name)).toEqual(["GoogleDrive ApiError 503"]);
  });

  it("still fails the screen when the upload limits fail", async () => {
    vi.mocked(getUploadLimits).mockRejectedValue(new ApiError(500, "error", "Server error"));
    await expect(loadReferences()).rejects.toMatchObject({ status: 500 });
  });
});
