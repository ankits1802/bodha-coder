import { afterEach, describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { request } from "@/lib/api/client";
import { clearSession, setSession } from "@/lib/session/store";
import { editRemote, forgetRemote, holdRemote, keepRemote, loadRemote, prefetchRemote, readRemote, watchRemote, writeRemote } from "../remoteCache";
import { rememberedParams } from "../useRememberedParams";

describe("remote cache", () => {
  it("serves an entry until it expires", () => {
    keepRemote("places", ["11"], 60, 1_000);
    expect(readRemote("places", 60_999)).toEqual(["11"]);
    expect(readRemote("places", 61_000)).toBeUndefined();
    expect(readRemote("places", 1_000)).toBeUndefined();
  });

  it("changes only entries it holds", () => {
    writeRemote("missing", 1);
    expect(readRemote("missing")).toBeUndefined();
    keepRemote("order", [1, 2, 3], 60);
    editRemote<number[]>("order", (items) => items.filter((item) => item !== 2));
    expect(readRemote("order")).toEqual([1, 3]);
    writeRemote("order", [9]);
    expect(readRemote("order")).toEqual([9]);
    forgetRemote("order");
    expect(readRemote("order")).toBeUndefined();
  });

  it("loads a prefetched note once and shares the request still running", async () => {
    const load = vi.fn(() => Promise.resolve({ id: "note-1" }));
    prefetchRemote("note:note-1", load);
    prefetchRemote("note:note-1", load);
    await expect(loadRemote("note:note-1", load, 0)).resolves.toEqual({ id: "note-1" });
    expect(load).toHaveBeenCalledTimes(1);
    expect(readRemote("note:note-1")).toEqual({ id: "note-1" });
  });

  it("starts a fresh request when asked not to join", async () => {
    const load = vi.fn(() => Promise.resolve(1));
    const first = loadRemote("today", load, 0);
    const second = loadRemote("today", load, 0, false);
    await Promise.all([first, second]);
    expect(load).toHaveBeenCalledTimes(2);
    expect(readRemote("today")).toBeUndefined();
  });

  it("never keeps a read that started before the entry was forgotten", async () => {
    let answer: (payers: string[]) => void = () => undefined;
    const read = loadRemote("payers", () => new Promise<string[]>((resolve) => (answer = resolve)), 300);
    forgetRemote("payers");
    answer(["Aetna"]);
    await read;
    expect(readRemote("payers")).toBeUndefined();
  });

  it("forgets every entry once another practice or person holds the session", () => {
    setSession({ access_token: "first-token", user: CODER });
    keepRemote("practice-payers", ["Aetna"], 300);
    setSession({ access_token: "renewed-token", user: CODER });
    expect(readRemote("practice-payers")).toEqual(["Aetna"]);

    setSession({ access_token: "hillside-token", user: { ...CODER, practice: CODER.practice && { ...CODER.practice, id: "practice-2" } } });
    expect(readRemote("practice-payers")).toBeUndefined();

    keepRemote("practice-payers", ["Cigna"], 300);
    setSession({ access_token: "omar-token", user: { ...CODER, id: "user-2", practice: CODER.practice && { ...CODER.practice, id: "practice-2" } } });
    expect(readRemote("practice-payers")).toBeUndefined();
    clearSession();
  });

  it("tells whoever watches an entry when a read keeps a new copy", async () => {
    const listener = vi.fn();
    const stop = watchRemote("plan-status", listener);
    await loadRemote("plan-status", () => Promise.resolve({ plan: "growth" }), 60);
    expect(listener).toHaveBeenCalledTimes(1);
    stop();
  });
});

describe("reads nobody waits for", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("stops a read once nobody waits for it, and lets a shared read run on", async () => {
    const signals: AbortSignal[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((_url: string, init?: RequestInit) => {
        if (init?.signal) signals.push(init.signal);
        return new Promise<Response>(() => undefined);
      }),
    );
    const alone = holdRemote("left-alone", () => request("/api/today"), 0);
    alone.release();
    const shared = holdRemote("shared", () => request("/api/today"), 0);
    const joined = holdRemote("shared", () => request("/api/today"), 0);
    shared.release();
    await Promise.resolve();
    expect(signals.map((signal) => signal.aborted)).toEqual([true, false]);

    joined.release();
    await Promise.resolve();
    expect(signals[1]?.aborted).toBe(true);
  });
});

describe("remembered filters", () => {
  it("keeps only the named filters, never the search text", () => {
    const search = new URLSearchParams("lane=coder&search=reyes&assigned=me&offset=50");
    expect(rememberedParams(search, ["lane", "assigned", "provider_id"])).toBe("lane=coder&assigned=me");
    expect(rememberedParams(new URLSearchParams(""), ["lane"])).toBe("");
  });
});
