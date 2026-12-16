import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { openProviderLink, sendProviderCode, verifyProviderCode } from "@/lib/api/respond";
import type { RespondLink } from "@/lib/api/types";
import { LinkGate } from "../LinkGate";

vi.mock("@/lib/api/respond", () => ({ openProviderLink: vi.fn(), sendProviderCode: vi.fn(), verifyProviderCode: vi.fn() }));

function link(changes: Partial<RespondLink>): RespondLink {
  return {
    practice_name: "Lakeside",
    provider_name: "Elena Varga, MD",
    open_requests: 2,
    closed: [],
    can_verify: true,
    provider_token: null,
    ...changes,
  };
}

beforeEach(() => {
  vi.mocked(openProviderLink).mockReset();
  vi.mocked(sendProviderCode).mockReset();
  vi.mocked(verifyProviderCode).mockReset();
});

describe("opening the secure link", () => {
  it("says a closed request is closed at once, without asking for a code", async () => {
    vi.mocked(openProviderLink).mockResolvedValue(
      link({ open_requests: 0, can_verify: false, closed: [{ status: "cancelled", at: "2026-12-04T15:00:00+00:00" }] }),
    );
    render(<LinkGate token="link-token" expired={false} onVerified={vi.fn()} />);

    expect(await screen.findByRole("heading", { name: "This request is closed." })).toBeInTheDocument();
    expect(screen.getByText("Cancelled by the practice on 4 Dec 2026")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Send code" })).not.toBeInTheDocument();
  });

  it("goes straight in on a remembered device", async () => {
    const onVerified = vi.fn();
    vi.mocked(openProviderLink).mockResolvedValue(link({ provider_token: "provider-token" }));
    render(<LinkGate token="link-token" expired={false} onVerified={onVerified} />);

    await waitFor(() => expect(onVerified).toHaveBeenCalledWith("provider-token"));
    expect(sendProviderCode).not.toHaveBeenCalled();
  });

  it("asks for a code, remembers the device when ticked after the code and names how many notes wait", async () => {
    const user = userEvent.setup();
    const onVerified = vi.fn();
    vi.mocked(openProviderLink).mockResolvedValue(link({}));
    vi.mocked(sendProviderCode).mockResolvedValue({ sent_to: "va••••om" });
    vi.mocked(verifyProviderCode).mockResolvedValue({ provider_token: "provider-token" });
    render(<LinkGate token="link-token" expired={false} onVerified={onVerified} />);

    expect(await screen.findByText("Lakeside · 2 visit notes need your answers")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Send code" }));
    await user.click(screen.getByLabelText("Digit 1", { exact: true }));
    await user.paste("123456");
    expect(verifyProviderCode).not.toHaveBeenCalled();
    const remember = screen.getByRole("checkbox", { name: "Remember this device for 30 days" });
    expect(remember).not.toBeChecked();
    await user.click(remember);
    await user.click(screen.getByRole("button", { name: "Verify" }));

    await waitFor(() => expect(onVerified).toHaveBeenCalledWith("provider-token"));
    expect(verifyProviderCode).toHaveBeenCalledWith("link-token", "123456", true);
  });
});
