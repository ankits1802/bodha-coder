import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useAction } from "../useAction";

describe("an action on the server", () => {
  it("ignores a second start while the first is still running, then runs again once it has finished", async () => {
    let finish: (value: string) => void = () => undefined;
    const send = vi.fn(() => new Promise<string>((resolve) => (finish = resolve)));
    const { result } = renderHook(() => useAction(send));

    let first: Promise<unknown> = Promise.resolve();
    act(() => {
      first = result.current.run();
      void result.current.run();
    });
    expect(send).toHaveBeenCalledTimes(1);

    await act(async () => {
      finish("closed");
      await first;
    });
    await expect(first).resolves.toEqual({ ok: true, value: "closed" });

    act(() => void result.current.run());
    expect(send).toHaveBeenCalledTimes(2);
  });
});
