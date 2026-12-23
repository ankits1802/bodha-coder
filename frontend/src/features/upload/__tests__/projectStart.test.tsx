import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createAuditProject } from "@/lib/api/audits";
import { ApiError } from "@/lib/api/errors";
import type { AuditProject, Provider } from "@/lib/api/types";
import { EVERY_VISIT, type ProjectDraft } from "../projectDraft";
import type { References } from "../uploadEntries";
import { useNewProject } from "../useNewProject";
import { useProjectUpload } from "../useProjectUpload";
import { CODE_SETS, held } from "./uploadFixtures";

vi.mock("@/lib/api/audits", async (original) => ({ ...(await original<typeof import("@/lib/api/audits")>()), createAuditProject: vi.fn() }));

const DRAFT: ProjectDraft = { name: "Ortiz 2025", providerId: "prov-1", codes: EVERY_VISIT, otherCodes: "", start: "2025-01-01", end: "2025-12-31" };
const PROJECT = { id: "project-1" } as AuditProject;
const REFERENCES: References = {
  providers: [{ id: "prov-1", name: "Elena Varga", credential: "MD", place_code: "11", payer: null, active: true } as Provider],
  places: [{ code: "11", name: "Office" }],
  payers: [],
  codeSets: CODE_SETS,
};

beforeEach(() => {
  vi.mocked(createAuditProject).mockReset();
});

describe("creating a new project", () => {
  it("creates the project once when it is asked for again while being created, and locks the form from then on", async () => {
    const creating = held();
    vi.mocked(createAuditProject).mockImplementation(async () => {
      await creating.wait;
      return PROJECT;
    });
    const { result } = renderHook(() => useNewProject(DRAFT));
    let first: Promise<string | null> = Promise.resolve(null);
    let second: Promise<string | null> = Promise.resolve(null);

    act(() => {
      first = result.current.prepare();
      second = result.current.prepare();
    });
    expect(result.current.locked).toBe(true);
    await act(async () => {
      creating.release();
      await first;
    });

    await expect(first).resolves.toBe("project-1");
    await expect(second).resolves.toBe("project-1");
    await expect(result.current.prepare()).resolves.toBe("project-1");
    expect(createAuditProject).toHaveBeenCalledTimes(1);
    expect(result.current.id).toBe("project-1");
    expect(result.current.locked).toBe(true);
  });

  it("unlocks the form after a failed creation and creates the project on the next start", async () => {
    vi.mocked(createAuditProject).mockRejectedValueOnce(new ApiError(409, "conflict", "Name taken")).mockResolvedValueOnce(PROJECT);
    const { result } = renderHook(() => useNewProject(DRAFT));
    let outcome: string | null = "not asked";

    await act(async () => {
      outcome = await result.current.prepare();
    });
    expect([outcome, result.current.error, result.current.locked]).toEqual([null, "Name taken", false]);

    await act(async () => {
      outcome = await result.current.prepare();
    });
    expect([outcome, result.current.error, result.current.locked]).toEqual(["project-1", null, true]);
    expect(createAuditProject).toHaveBeenCalledTimes(2);
  });

  it("creates nothing and shows the form's problems while the draft is incomplete", async () => {
    const { result } = renderHook(() => useNewProject({ ...DRAFT, name: " " }));
    let outcome: string | null = "not asked";

    await act(async () => {
      outcome = await result.current.prepare();
    });

    expect([outcome, result.current.problems, result.current.locked]).toEqual([null, ["name"], false]);
    expect(createAuditProject).not.toHaveBeenCalled();
  });
});

describe("starting a project upload", () => {
  it("ignores a second start while the first is still finding its project", async () => {
    const finding = held();
    const projectOf = vi.fn(async () => {
      await finding.wait;
      return null;
    });
    const { result } = renderHook(() => useProjectUpload(REFERENCES, 40, { id: null, providerId: "prov-1" }, null));
    let first: Promise<string | null> = Promise.resolve(null);
    let second: Promise<string | null> = Promise.resolve("not asked");

    act(() => {
      first = result.current.start(projectOf);
      second = result.current.start(projectOf);
    });
    expect(result.current.starting).toBe(true);
    await expect(second).resolves.toBeNull();
    await act(async () => {
      finding.release();
      await first;
    });

    expect(projectOf).toHaveBeenCalledTimes(1);
    expect(result.current.starting).toBe(false);
  });
});
