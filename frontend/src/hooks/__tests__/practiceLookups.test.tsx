import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { getPayers } from "@/lib/api/notes";
import { getProviders } from "@/lib/api/uploads";
import { forgetPracticeLookups, usePayerList, useProviderList } from "../practiceLookups";

vi.mock("@/lib/api/notes", () => ({ getPayers: vi.fn() }));
vi.mock("@/lib/api/uploads", () => ({ getProviders: vi.fn() }));

describe("the practice's payors and providers", () => {
  it("reads them again once Setup has changed them", async () => {
    vi.mocked(getPayers).mockResolvedValueOnce([]).mockResolvedValueOnce([{ id: "payer-1", name: "Aetna" }] as never);
    vi.mocked(getProviders).mockResolvedValue([]);
    const before = renderHook(() => [usePayerList(), useProviderList()] as const);
    await waitFor(() => expect(before.result.current[0].state).toEqual({ status: "success", data: [] }));
    before.unmount();

    forgetPracticeLookups();

    const after = renderHook(() => usePayerList());
    await waitFor(() => expect(after.result.current.state).toEqual({ status: "success", data: [{ id: "payer-1", name: "Aetna" }] }));
    expect(getPayers).toHaveBeenCalledTimes(2);
    expect(getProviders).toHaveBeenCalledTimes(1);
  });
});
