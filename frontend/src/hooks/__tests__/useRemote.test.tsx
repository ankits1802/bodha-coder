import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { loadRemote } from "../remoteCache";
import { useRemote } from "../useRemote";

describe("remote data on screen", () => {
  it("keeps the data on screen when a reload fails, with the error beside it", async () => {
    const load = vi.fn<() => Promise<string[]>>().mockResolvedValueOnce(["Batch 1"]).mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const { result } = renderHook(() => useRemote("uploads-reloaded", load));
    await waitFor(() => expect(result.current.state).toEqual({ status: "success", data: ["Batch 1"] }));

    act(() => result.current.reload());

    await waitFor(() =>
      expect(result.current.state).toEqual({
        status: "success",
        data: ["Batch 1"],
        reloadError: "Can't reach Bodha Assure. Check your connection and try again.",
      }),
    );
    expect(result.current.refreshing).toBe(false);
  });

  it("shows the copy another screen read for the same entry", async () => {
    const { result } = renderHook(() => useRemote("plan-status-shared", () => Promise.resolve({ plan: "trial" }), 60));
    await waitFor(() => expect(result.current.state).toEqual({ status: "success", data: { plan: "trial" } }));

    await act(() => loadRemote("plan-status-shared", () => Promise.resolve({ plan: "growth" }), 60, false));

    expect(result.current.state).toEqual({ status: "success", data: { plan: "growth" } });
  });

  it("keeps a change made while a reload was out, then reads the entry again", async () => {
    const answers: ((value: string[]) => void)[] = [];
    const load = vi.fn(() => new Promise<string[]>((resolve) => answers.push(resolve)));
    const { result } = renderHook(() => useRemote("findings-changed", load));
    await act(async () => answers[0]?.(["undecided"]));
    act(() => result.current.reload());
    await waitFor(() => expect(load).toHaveBeenCalledTimes(2));

    act(() => result.current.replace(["accepted"]));
    await act(async () => answers[1]?.(["undecided"]));

    expect(result.current.state).toEqual({ status: "success", data: ["accepted"] });
    await waitFor(() => expect(load).toHaveBeenCalledTimes(3));
    await act(async () => answers[2]?.(["accepted", "new payer"]));
    expect(result.current.state).toEqual({ status: "success", data: ["accepted", "new payer"] });
    expect(result.current.refreshing).toBe(false);
    expect(load).toHaveBeenCalledTimes(3);
  });

  it("reads the entry again when a change was made before the first load answered", async () => {
    const answers: ((value: string[]) => void)[] = [];
    const load = vi.fn(() => new Promise<string[]>((resolve) => answers.push(resolve)));
    const { result } = renderHook(() => useRemote("comments-changed", load));

    act(() => result.current.edit((items) => [...items, "mine"]));
    await act(async () => answers[0]?.([]));
    await waitFor(() => expect(load).toHaveBeenCalledTimes(2));
    await act(async () => answers[1]?.(["mine"]));

    expect(result.current.state).toEqual({ status: "success", data: ["mine"] });
  });
});
