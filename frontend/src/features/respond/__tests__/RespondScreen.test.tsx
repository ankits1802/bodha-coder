import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { forgetProviderDevice, getProviderRequests, openProviderLink } from "@/lib/api/respond";
import type { RespondLink } from "@/lib/api/types";
import { RespondScreen } from "../RespondScreen";
import { CHECK_EVERY_MS } from "../sessionEnd";
import { providerRequest, providerRequests } from "./requestFixture";

vi.mock("@/lib/api/respond", () => ({
  openProviderLink: vi.fn(),
  sendProviderCode: vi.fn(),
  verifyProviderCode: vi.fn(),
  getProviderRequests: vi.fn(),
  forgetProviderDevice: vi.fn(),
  renewProviderSession: vi.fn(),
  saveProviderDraft: vi.fn(),
  signProviderRequests: vi.fn(),
  getProviderDocument: vi.fn(),
  answerLevelChange: vi.fn(),
}));

const TWO_HOURS = 7_200;
const LINK: RespondLink = { practice_name: "Lakeside", provider_name: "Elena Varga, MD", open_requests: 1, closed: [], can_verify: true, provider_token: null };

function tokenFor(seconds: number): string {
  return `header.${btoa(JSON.stringify({ iat: 1_000, exp: 1_000 + seconds }))}.signature`;
}

async function openLink(token: string): Promise<void> {
  await act(async () => {
    window.location.hash = token;
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  });
}

let visits = 0;

beforeEach(() => {
  visits += 1;
  window.history.replaceState(null, "", `/respond/${visits}`);
  vi.resetAllMocks();
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  vi.mocked(getProviderRequests).mockResolvedValue(providerRequests([providerRequest({ id: "r-1", questions: [] })]));
});

afterEach(() => vi.useRealTimers());

describe("the provider's page", () => {
  it("opens a second link pasted into the same tab and takes it out of the address", async () => {
    vi.mocked(openProviderLink).mockResolvedValue(LINK);
    render(<RespondScreen />);
    await openLink("first-link");
    await waitFor(() => expect(openProviderLink).toHaveBeenLastCalledWith("first-link"));

    await openLink("second-link");

    await waitFor(() => expect(openProviderLink).toHaveBeenLastCalledWith("second-link"));
    expect(window.location.hash).toBe("");
  });

  it("asks for the code again once the device is forgotten", async () => {
    vi.mocked(openProviderLink).mockResolvedValueOnce({ ...LINK, provider_token: tokenFor(TWO_HOURS) }).mockResolvedValue(LINK);
    vi.mocked(forgetProviderDevice).mockResolvedValue(undefined);
    render(<RespondScreen />);
    await openLink("remembered-link");

    await userEvent.setup().click(await screen.findByRole("button", { name: "Forget this device" }));

    expect(await screen.findByRole("button", { name: "Send code" })).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Visit 25 Nov 2026" })).not.toBeInTheDocument();
  });

  it("hides the note when the session's time is over, without a request", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.mocked(openProviderLink).mockResolvedValueOnce({ ...LINK, provider_token: tokenFor(TWO_HOURS) }).mockResolvedValue(LINK);
    render(<RespondScreen />);
    await openLink("unattended-link");
    const visit = await screen.findByRole("region", { name: "Visit 25 Nov 2026" });
    await act(() => vi.advanceTimersByTimeAsync(TWO_HOURS * 1_000 - 2 * CHECK_EVERY_MS));
    expect(visit).toBeVisible();

    await act(() => vi.advanceTimersByTimeAsync(3 * CHECK_EVERY_MS));

    expect(visit).not.toBeVisible();
    expect(await screen.findByRole("button", { name: "Send code" })).toBeInTheDocument();
  });
});
