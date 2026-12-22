import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { login, recoverMfa, startMfaSetup, startNewPhone } from "@/lib/api/auth";
import { SignInScreen } from "../SignInScreen";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn() }),
  useSearchParams: () => new URLSearchParams(""),
}));
vi.mock("@/lib/api/auth", async (original) => ({
  ...(await original<typeof import("@/lib/api/auth")>()),
  login: vi.fn(),
  recoverMfa: vi.fn(),
  startMfaSetup: vi.fn(),
  startNewPhone: vi.fn(),
  getSignInProviders: () => new Promise(() => undefined),
}));
vi.mock("@/lib/api/sso", () => ({ discoverSso: () => Promise.resolve({ mode: "none", start_url: null }) }));

const CODE = "abcd-efgh-jkmn-pqrs";
const ENROLMENT = { qr_image: "data:image/png;base64,iVBORw0KGgo=", secret: "JBSWY3DPEHPK3PXP", uri: "otpauth://totp/synthetic" };

async function openRecovery(): Promise<void> {
  render(<SignInScreen />);
  fireEvent.change(screen.getByLabelText("Email"), { target: { value: "sam@lakeside.example.com" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct-horse-staple" } });
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  fireEvent.click(await screen.findByRole("button", { name: "Use a recovery code" }));
}

describe("setting up a new phone", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.mocked(login).mockResolvedValue({ mfa: "verify", mfa_token: "mfa-token-1" });
  });

  it("goes from a recovery code to two-step setup", async () => {
    vi.mocked(startNewPhone).mockResolvedValue({ mfa: "setup", mfa_token: "mfa-token-2" });
    vi.mocked(startMfaSetup).mockResolvedValue(ENROLMENT);
    await openRecovery();
    fireEvent.change(screen.getByLabelText("Recovery code"), { target: { value: CODE } });
    fireEvent.click(screen.getByRole("button", { name: "Set up a new phone" }));

    expect(await screen.findByText("Set up two-step verification")).toBeInTheDocument();
    expect(startNewPhone).toHaveBeenCalledWith("mfa-token-1", CODE);
    expect(startMfaSetup).toHaveBeenCalledWith("mfa-token-2");
    expect(recoverMfa).not.toHaveBeenCalled();
  });

  it("asks for the recovery code first", async () => {
    await openRecovery();
    fireEvent.click(screen.getByRole("button", { name: "Set up a new phone" }));

    expect(screen.getByText("Enter all 16 characters.")).toBeInTheDocument();
    expect(startNewPhone).not.toHaveBeenCalled();
  });
});
