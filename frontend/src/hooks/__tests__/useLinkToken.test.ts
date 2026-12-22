import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { ApiError } from "@/lib/api/errors";
import { forgetLinkToken, forgettingRefusedLink, useLinkToken } from "../useLinkToken";

function openAt(address: string): void {
  window.history.replaceState(null, "", address);
}

function tokenAfterReloadOf(path: string): string | null | undefined {
  openAt("/another-page");
  renderHook(useLinkToken).unmount();
  openAt(path);
  return renderHook(useLinkToken).result.current;
}

describe("useLinkToken", () => {
  beforeEach(() => window.sessionStorage.clear());

  it("takes the token out of the address and still has it after a reload", () => {
    openAt("/respond#link-1");
    const page = renderHook(useLinkToken);
    expect(page.result.current).toBe("link-1");
    expect(window.location.hash).toBe("");
    page.unmount();

    expect(tokenAfterReloadOf("/respond")).toBe("link-1");
  });

  it("keeps each page's token to that page", () => {
    openAt("/respond#link-1");
    renderHook(useLinkToken).unmount();
    expect(tokenAfterReloadOf("/set-password")).toBeNull();
  });

  it("follows a second link pasted into the same tab", async () => {
    openAt("/respond#link-1");
    const page = renderHook(useLinkToken);

    act(() => {
      window.location.hash = "#link-2";
    });

    await waitFor(() => expect(page.result.current).toBe("link-2"));
    expect(window.location.hash).toBe("");
  });

  it("keeps the link when the skip link moves to the content", () => {
    openAt("/respond#link-1");
    const page = renderHook(useLinkToken);
    const content = document.createElement("main");
    content.id = "main";
    document.body.append(content);

    act(() => {
      window.location.hash = "#main";
      window.dispatchEvent(new HashChangeEvent("hashchange"));
    });

    expect(page.result.current).toBe("link-1");
    content.remove();
  });

  it("forgets a used link", () => {
    openAt("/set-password#invite-1");
    renderHook(useLinkToken).unmount();

    forgetLinkToken();

    expect(tokenAfterReloadOf("/set-password")).toBeNull();
  });
});

describe("forgettingRefusedLink", () => {
  beforeEach(() => window.sessionStorage.clear());

  it.each([
    [401, 0],
    [404, 0],
    [429, 1],
    [503, 1],
  ])("after a %i keeps %i links", async (status, kept) => {
    openAt("/respond");
    window.sessionStorage.setItem("bodha:link:/respond", "link-1");
    const refusal = new ApiError(status, "error", "no");

    await expect(forgettingRefusedLink(Promise.reject(refusal))).rejects.toBe(refusal);

    expect(window.sessionStorage.length).toBe(kept);
  });
});
