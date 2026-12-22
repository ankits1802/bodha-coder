import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MfaSetup } from "../MfaSetup";
import { MfaVerify } from "../MfaVerify";

const QR = "data:image/png;base64,iVBORw0KGgo=";
const SUBMISSION = { pending: false, error: null, onSubmit: vi.fn() };

describe("two-step prompts", () => {
  it("names the authenticator apps in a folded row and keeps the steps inside it", async () => {
    render(<MfaSetup enrolment={{ qr_image: QR, secret: "JBSWY3DPEHPK3PXP", uri: "otpauth://totp/synthetic" }} pending={false} error={null} onSubmit={vi.fn()} onCancel={vi.fn()} />);
    const apps = screen.getByRole("button", { name: "Google Authenticator or Microsoft Authenticator" });

    expect(apps).toHaveAttribute("aria-expanded", "false");
    await userEvent.setup().click(apps);
    expect(apps).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Open the app, tap + and choose Scan a QR code, then enter the 6-digit code it shows.")).toBeInTheDocument();
  });

  it("shows the account being verified without a sentence telling what to type", () => {
    render(<MfaVerify email="ada.okafor@clinic.example.com" code={SUBMISSION} recovery={{ ...SUBMISSION, onNewPhone: vi.fn() }} onCancel={vi.fn()} />);

    expect(screen.getByText("ada.okafor@clinic.example.com")).toBeInTheDocument();
    expect(screen.queryByText(/Enter the 6-digit code/)).not.toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Six-digit code" })).toBeInTheDocument();
  });
});
