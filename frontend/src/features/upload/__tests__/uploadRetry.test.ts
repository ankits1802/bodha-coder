import { describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/errors";
import { pause, withRetries } from "../uploadRetry";

function failing(errors: unknown[], value = "sent") {
  const send = vi.fn(async () => {
    const error = errors.shift();
    if (error !== undefined) throw error;
    return value;
  });
  return send;
}

describe("withRetries", () => {
  it("tries a lost connection and a busy server again after 2 and 8 seconds", async () => {
    const wait = vi.fn(async () => undefined);
    const send = failing([new TypeError("Failed to fetch"), new ApiError(503, "unavailable", "busy")]);
    await expect(withRetries(send, wait)).resolves.toBe("sent");
    expect(send).toHaveBeenCalledTimes(3);
    expect(wait.mock.calls).toEqual([[2_000], [8_000]]);
  });

  it("gives up after the third attempt", async () => {
    const wait = vi.fn(async () => undefined);
    const send = failing([429, 502, 504].map((status) => new ApiError(status, "error", "later")));
    await expect(withRetries(send, wait)).rejects.toMatchObject({ status: 504 });
    expect(send).toHaveBeenCalledTimes(3);
  });

  it("does not repeat a request the server refused", async () => {
    const wait = vi.fn(async () => undefined);
    const send = failing([new ApiError(422, "invalid", "scan.pdf is not a PDF")]);
    await expect(withRetries(send, wait)).rejects.toMatchObject({ status: 422 });
    expect(send).toHaveBeenCalledTimes(1);
    expect(wait).not.toHaveBeenCalled();
  });

  it("stops trying once the work is stopped while it waits", async () => {
    const stop = new AbortController();
    const wait = vi.fn(async () => stop.abort());
    const send = failing([new ApiError(503, "unavailable", "busy")]);
    await expect(withRetries(send, wait, undefined, stop.signal)).rejects.toMatchObject({ name: "AbortError" });
    expect(send).toHaveBeenCalledTimes(1);
  });
});

describe("pause", () => {
  it("ends at once when the work is stopped", async () => {
    const stop = new AbortController();
    const waiting = pause(60_000, stop.signal);
    stop.abort();
    await expect(waiting).resolves.toBeUndefined();
  });
});
