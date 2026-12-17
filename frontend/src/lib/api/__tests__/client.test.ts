import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { login } from "@/lib/api/auth";
import { RENEW_AGAIN_AFTER_MS, refreshSession, request } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import type { User } from "@/lib/api/types";
import { replacePage } from "@/lib/openPage";
import { clearSession, getAccessToken, setSession } from "@/lib/session/store";
import { COMPLETE_TIER } from "@/lib/api/__tests__/serviceTier";

vi.mock("@/lib/openPage", () => ({ reloadPage: vi.fn(), replacePage: vi.fn() }));

const coder: User = {
  id: "u1",
  name: "Priya Nair",
  email: "priya@example.com",
  role: "coder",
  billing_only: false,
  practice: { id: "p1", name: "Lakeside", checks: { em: true, icd: true, cdi: true, audit: true, mips: false, hcc: false }, ...COMPLETE_TIER, can_send_texts: true, idle_minutes: 15, time_zone: "America/Chicago", ask_lower_acceptance: true, ask_raise_approval: false },
  practices: [],
};

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function authorizationOf(call: unknown[] | undefined): string | null {
  const init = call?.[1] as RequestInit | undefined;
  return new Headers(init?.headers).get("Authorization");
}

describe("API client session handling", () => {
  const fetchMock = vi.fn<typeof fetch>();
  const ended = vi.mocked(replacePage);

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
    ended.mockReset();
    setSession({ access_token: "old-token", user: coder });
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    Reflect.deleteProperty(navigator, "locks");
    clearSession();
    window.history.replaceState(null, "", "/");
  });

  it("refreshes once on 401 and retries with the new token", async () => {
    fetchMock
      .mockResolvedValueOnce(json(401, { error: "unauthorized", message: "session expired" }))
      .mockResolvedValueOnce(json(200, { access_token: "new-token", user: coder }))
      .mockResolvedValueOnce(json(200, { waiting: 3 }));

    await expect(request("/api/today")).resolves.toEqual({ waiting: 3 });

    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(fetchMock.mock.calls[1]?.[0]).toBe("/api/auth/refresh");
    expect(authorizationOf(fetchMock.mock.calls[0])).toBe("Bearer old-token");
    expect(authorizationOf(fetchMock.mock.calls[2])).toBe("Bearer new-token");
    expect(ended).not.toHaveBeenCalled();
  });

  it("ends the session and goes to sign-in, returning to the page, when the refresh is refused twice", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout"] });
    window.history.replaceState(null, "", "/today?lane=coder");
    fetchMock
      .mockResolvedValueOnce(json(401, { error: "unauthorized", message: "session expired" }))
      .mockResolvedValueOnce(json(401, { error: "unauthorized", message: "sign in again" }))
      .mockResolvedValueOnce(json(401, { error: "unauthorized", message: "sign in again" }));

    const refused = expect(request("/api/today")).rejects.toMatchObject({ status: 401 });
    await vi.advanceTimersByTimeAsync(RENEW_AGAIN_AFTER_MS);
    await refused;

    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(ended).toHaveBeenCalledTimes(1);
    expect(ended).toHaveBeenCalledWith(`/sign-in?next=${encodeURIComponent("/today?lane=coder")}`);
    expect(getAccessToken()).toBeNull();
  });

  it("asks once more, a moment later and one tab at a time, for every request waiting on a refused refresh", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout"] });
    const locked: string[] = [];
    Object.defineProperty(navigator, "locks", {
      configurable: true,
      value: {
        request: (name: string, work: () => Promise<unknown>) => {
          locked.push(name);
          return work();
        },
      },
    });
    const renewals = [json(401, { error: "unauthorized", message: "sign in again" }), json(200, { access_token: "new-token", user: coder })];
    fetchMock.mockImplementation(async (input, init) => {
      if (input === "/api/auth/refresh") return renewals.shift() ?? json(401, { error: "unauthorized", message: "sign in again" });
      if (authorizationOf([input, init]) === "Bearer new-token") return json(200, { path: input });
      return json(401, { error: "unauthorized", message: "session expired" });
    });

    const answered = expect(Promise.all([request("/api/today"), request("/api/compliance")])).resolves.toEqual([{ path: "/api/today" }, { path: "/api/compliance" }]);
    await vi.advanceTimersByTimeAsync(RENEW_AGAIN_AFTER_MS);
    await answered;

    expect(fetchMock.mock.calls.filter((call) => call[0] === "/api/auth/refresh")).toHaveLength(2);
    expect(locked).toEqual(["bodha-session", "bodha-session"]);
    expect(ended).not.toHaveBeenCalled();
  });

  it("answers at once, without asking again, when a tab holding no session is refused a refresh", async () => {
    clearSession();
    fetchMock.mockResolvedValueOnce(json(401, { error: "unauthorized", message: "sign in again" }));

    await expect(refreshSession()).resolves.toBe(false);

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("renews the session when the practice's plan has ended, so the app can move to the plan page", async () => {
    const ended403 = json(403, { error: "plan_ended", message: "This practice's plan ended on 2026-11-01" });
    fetchMock.mockResolvedValueOnce(ended403).mockResolvedValueOnce(json(200, { access_token: "billing-token", user: { ...coder, billing_only: true } }));

    await expect(request("/api/today")).rejects.toMatchObject({ status: 403 });

    expect(fetchMock.mock.calls[1]?.[0]).toBe("/api/auth/refresh");
    expect(getAccessToken()).toBe("billing-token");
    expect(ended).not.toHaveBeenCalled();
  });

  it("ends the session when the plan has ended and the session cannot be renewed", async () => {
    fetchMock
      .mockResolvedValueOnce(json(403, { error: "plan_ended", message: "This practice's plan ended on 2026-11-01" }))
      .mockResolvedValueOnce(json(403, { error: "plan_ended", message: "This practice's plan ended on 2026-11-01" }));

    await expect(request("/api/today")).rejects.toMatchObject({ status: 403 });

    expect(ended).toHaveBeenCalledTimes(1);
  });

  it("does not refresh a second time when the retry is also refused", async () => {
    fetchMock
      .mockResolvedValueOnce(json(401, { error: "unauthorized", message: "session expired" }))
      .mockResolvedValueOnce(json(200, { access_token: "new-token", user: coder }))
      .mockResolvedValueOnce(json(401, { error: "unauthorized", message: "session ended" }));

    await expect(request("/api/today")).rejects.toBeInstanceOf(ApiError);

    expect(fetchMock).toHaveBeenCalledTimes(3);
    expect(fetchMock.mock.calls.filter((call) => call[0] === "/api/auth/refresh")).toHaveLength(1);
    expect(ended).toHaveBeenCalledTimes(1);
  });

  it("shares one refresh between requests rejected at the same time", async () => {
    let refreshed = false;
    fetchMock.mockImplementation(async (input) => {
      if (input === "/api/auth/refresh") {
        refreshed = true;
        return json(200, { access_token: "new-token", user: coder });
      }
      return refreshed ? json(200, { path: input }) : json(401, { error: "unauthorized", message: "session expired" });
    });

    const results = await Promise.all([request("/api/today"), request("/api/compliance")]);

    expect(results).toEqual([{ path: "/api/today" }, { path: "/api/compliance" }]);
    expect(fetchMock.mock.calls.filter((call) => call[0] === "/api/auth/refresh")).toHaveLength(1);
    expect(ended).not.toHaveBeenCalled();
  });

  it("never refreshes for sign-in requests and shows the server message", async () => {
    clearSession();
    fetchMock.mockResolvedValueOnce(json(401, { error: "unauthorized", message: "email or password is not correct" }));

    await expect(login("priya@example.com", "wrong-password")).rejects.toMatchObject({
      status: 401,
      message: "email or password is not correct",
    });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(ended).not.toHaveBeenCalled();
  });
});
