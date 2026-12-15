import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { createAuditProject } from "@/lib/api/audits";
import { ApiError } from "@/lib/api/errors";
import type { AuditProject } from "@/lib/api/types";
import { emptyDraft, type ProjectDraft } from "../projectDraft";
import { useNewProject } from "../useNewProject";

vi.mock("@/lib/api/audits", () => ({ createAuditProject: vi.fn() }));

const READY: ProjectDraft = { ...emptyDraft("provider-1"), name: "Two-year chart review", start: "2025-01-01", end: "2026-11-30" };

afterEach(() => {
  window.history.replaceState(null, "", "/");
  vi.mocked(createAuditProject).mockReset();
});

describe("a new project", () => {
  it("moves the address to the project's own upload once it exists, so leaving or reloading finds it instead of making another", async () => {
    window.history.replaceState(null, "", "/audit/new");
    vi.mocked(createAuditProject).mockResolvedValue({ id: "p1" } as AuditProject);
    const { result } = renderHook(() => useNewProject(READY));

    let first: string | null = null;
    let second: string | null = null;
    await act(async () => {
      first = await result.current.prepare();
      second = await result.current.prepare();
    });

    expect([first, second]).toEqual(["p1", "p1"]);
    expect(createAuditProject).toHaveBeenCalledTimes(1);
    expect(window.location.pathname).toBe("/audit/p1/upload");
  });

  it("stays on the new project's address when the project could not be made", async () => {
    window.history.replaceState(null, "", "/audit/new");
    vi.mocked(createAuditProject).mockRejectedValue(new ApiError(422, "invalid", "Provider not found."));
    const { result } = renderHook(() => useNewProject(READY));

    await act(async () => {
      await result.current.prepare();
    });

    expect(window.location.pathname).toBe("/audit/new");
    expect(result.current.error).toBe("Provider not found.");
  });
});
