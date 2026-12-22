import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { inviteProviderToSignIn, removeProviderSignIn, resendProviderInvite } from "@/lib/api/practice";
import type { Provider } from "@/lib/api/types";
import { ProviderSignInCell, signInStep } from "../ProviderSignInCell";

vi.mock("@/lib/api/practice", () => ({
  inviteProviderToSignIn: vi.fn(),
  resendProviderInvite: vi.fn(),
  removeProviderSignIn: vi.fn(),
}));

const VARGA: Provider = {
  id: "prov-1",
  name: "Elena Varga",
  last_name: null,
  first_name: null,
  name_suffix: null,
  credential: "MD",
  specialty: null,
  npi: null,
  place_code: null,
  payer: null,
  email: "varga@clinic.example.com",
  phone: null,
  channel: "email",
  sign_in: null,
  sign_in_email: null,
  active: true,
  details: {
    taxonomy_code: null,
    license_number: null,
    license_state: null,
    dea_number: null,
    bills_under: null,
    group_npi: null,
    supervising_physician: null,
    signature_on_file: false,
  },
};

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(inviteProviderToSignIn).mockResolvedValue(undefined);
  vi.mocked(resendProviderInvite).mockResolvedValue(undefined);
  vi.mocked(removeProviderSignIn).mockResolvedValue(undefined);
});

describe("a provider's sign-in in Settings", () => {
  it("offers an invite only to an active provider with an email and no sign-in", () => {
    expect(signInStep(VARGA)).toBe("invite");
    expect(signInStep({ ...VARGA, active: false })).toBeNull();
    expect(signInStep({ ...VARGA, email: null })).toBeNull();
    expect(signInStep({ ...VARGA, sign_in: "invited" })).toBe("resend");
    expect(signInStep({ ...VARGA, sign_in: "active" })).toBeNull();
  });

  it("invites the provider and tells the table to reload", async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    render(<ProviderSignInCell provider={VARGA} onChanged={onChanged} />);
    await user.click(screen.getByRole("button", { name: "Invite to sign in for Elena Varga" }));
    await waitFor(() => expect(onChanged).toHaveBeenCalledTimes(1));
    expect(inviteProviderToSignIn).toHaveBeenCalledWith("prov-1");
    expect(resendProviderInvite).not.toHaveBeenCalled();
  });

  it("resends a pending invite and shows the state", async () => {
    const user = userEvent.setup();
    render(<ProviderSignInCell provider={{ ...VARGA, sign_in: "invited" }} onChanged={vi.fn()} />);
    expect(screen.getByText("Invited")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Resend invite to Elena Varga" }));
    await waitFor(() => expect(resendProviderInvite).toHaveBeenCalledWith("prov-1"));
  });

  it("removes a sign-in only after confirming", async () => {
    const user = userEvent.setup();
    const onChanged = vi.fn();
    render(<ProviderSignInCell provider={{ ...VARGA, sign_in: "active" }} onChanged={onChanged} />);
    expect(screen.getByText("Signs in")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Invite|Resend/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Remove sign-in for Elena Varga" }));
    expect(removeProviderSignIn).not.toHaveBeenCalled();
    const dialog = screen.getByRole("dialog", { name: "Remove Sign-In for Elena Varga?" });
    await user.click(within(dialog).getByRole("button", { name: "Remove sign-in" }));
    await waitFor(() => expect(onChanged).toHaveBeenCalledTimes(1));
    expect(removeProviderSignIn).toHaveBeenCalledWith("prov-1");
  });

  it("names the sign-in email only when it is not the provider's own", () => {
    const { unmount } = render(<ProviderSignInCell provider={{ ...VARGA, sign_in: "active" }} onChanged={vi.fn()} />);
    expect(screen.queryByText(/Different sign-in email/)).not.toBeInTheDocument();
    unmount();
    render(<ProviderSignInCell provider={{ ...VARGA, sign_in: "active", sign_in_email: "elena@varga.example.com" }} onChanged={vi.fn()} />);
    expect(screen.getByText("Different sign-in email: elena@varga.example.com")).toBeInTheDocument();
  });
});
