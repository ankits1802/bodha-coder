import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import type { User } from "@/lib/api/types";

vi.mock("@/lib/openPage", () => ({ openPage: vi.fn(), replacePage: vi.fn(), reloadPage: vi.fn() }));

const fetchMock = vi.fn<typeof fetch>();

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

async function freshTab() {
  vi.resetModules();
  const client = await import("@/lib/api/client");
  const store = await import("@/lib/session/store");
  const pages = await import("@/lib/openPage");
  store.setSession({ access_token: "lakeside-token", user: CODER });
  return { client, store, pages };
}

const ANOTHER_PRACTICE: User = { ...CODER, practice: CODER.practice && { ...CODER.practice, id: "practice-2", name: "Hillside Family Care" } };
const ANOTHER_PERSON: User = { ...CODER, id: "user-2", name: "Omar Haddad", email: "omar.haddad@example.com" };

describe("a session renewed for someone else", () => {
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    Reflect.deleteProperty(navigator, "locks");
  });

  it.each([
    ["another practice", ANOTHER_PRACTICE],
    ["another person", ANOTHER_PERSON],
  ])("never sends a request again for %s, and reloads the tab instead", async (_, renewedFor) => {
    const { client, store, pages } = await freshTab();
    vi.useFakeTimers({ toFake: ["setTimeout"] });
    fetchMock
      .mockResolvedValueOnce(json(401, { error: "unauthorized", message: "session expired" }))
      .mockResolvedValueOnce(json(200, { access_token: "other-token", user: renewedFor }));

    void client.request("/api/team", { body: { email: "nurse@example.com", role: "coder" } });

    await vi.waitFor(() => expect(pages.reloadPage).toHaveBeenCalledTimes(1));
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls[1]?.[0]).toBe("/api/auth/refresh");
    expect(store.getAccessToken()).toBe("lakeside-token");
    expect(store.getSession().user).toEqual(CODER);
  });

  it("fails the refused request, still unsent, when the tab stays open, and renews afresh the next time", async () => {
    const { client, store, pages } = await freshTab();
    vi.useFakeTimers({ toFake: ["setTimeout"] });
    fetchMock
      .mockResolvedValueOnce(json(401, { error: "unauthorized", message: "session expired" }))
      .mockResolvedValueOnce(json(200, { access_token: "other-token", user: ANOTHER_PRACTICE }))
      .mockResolvedValueOnce(json(200, { access_token: "lakeside-renewed", user: CODER }));

    const sent = client.request("/api/team", { body: { email: "nurse@example.com", role: "coder" } });
    const refused = expect(sent).rejects.toMatchObject({ status: 409, code: "session_changed" });
    await vi.waitFor(() => expect(pages.reloadPage).toHaveBeenCalledTimes(1));
    await vi.advanceTimersByTimeAsync(client.RELOAD_WAIT_MS);
    await refused;

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(pages.replacePage).not.toHaveBeenCalled();
    expect(store.getAccessToken()).toBe("lakeside-token");
    await expect(client.refreshSession()).resolves.toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(store.getAccessToken()).toBe("lakeside-renewed");
  });

  it("renews the session in one tab at a time", async () => {
    const { client } = await freshTab();
    const asked: string[] = [];
    const refreshesInside: number[] = [];
    Object.defineProperty(navigator, "locks", {
      configurable: true,
      value: {
        request: async (name: string, work: () => Promise<unknown>) => {
          asked.push(name);
          const before = fetchMock.mock.calls.length;
          const result = await work();
          refreshesInside.push(fetchMock.mock.calls.length - before);
          return result;
        },
      },
    });
    fetchMock.mockResolvedValueOnce(json(200, { access_token: "renewed-token", user: CODER }));

    await expect(client.refreshSession()).resolves.toBe(true);

    expect(asked).toEqual(["bodha-session"]);
    expect(refreshesInside).toEqual([1]);
  });
});

describe("a page that has handed its session to the next one", () => {
  it("does not renew the session, and does not sign the person out", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout"] });
    const { client, store, pages } = await freshTab();
    fetchMock.mockResolvedValue(json(401, { error: "unauthorized", message: "session expired" }));
    client.leaveSessionToNextPage();

    const refused = expect(client.request("/api/places")).rejects.toMatchObject({ status: 409 });
    await vi.advanceTimersByTimeAsync(client.RELOAD_WAIT_MS);
    await refused;

    expect(fetchMock.mock.calls.map((call) => call[0])).toEqual(["/api/places"]);
    expect(store.getAccessToken()).toBe("lakeside-token");
    expect(pages.replacePage).not.toHaveBeenCalled();
  });
});
