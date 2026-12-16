import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { forgetRemote } from "@/hooks/remoteCache";
import { refreshSession } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import { acceptInvitation, declineInvitation, getInvitations, INVITATIONS_KEY } from "@/lib/api/invitations";
import type { Invitation, SignedIn } from "@/lib/api/types";
import { enterPractice } from "@/lib/session/practiceEntry";
import { signOut } from "@/lib/session/signOut";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { InvitationsPanel } from "../InvitationsPanel";

vi.mock("@/lib/api/invitations", () => ({
  INVITATIONS_KEY: "invitations",
  getInvitations: vi.fn(),
  acceptInvitation: vi.fn(),
  declineInvitation: vi.fn(),
}));
vi.mock("@/lib/api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api/client")>()),
  refreshSession: vi.fn(),
}));
vi.mock("@/lib/session/practiceEntry", () => ({ enterPractice: vi.fn() }));
vi.mock("@/lib/session/signOut", () => ({ signOut: vi.fn() }));

const LAKESIDE: Invitation = { practice_id: "practice-1", practice_name: "Lakeside Primary Care", role: "coder" };
const RIVERBEND: Invitation = { practice_id: "practice-2", practice_name: "Riverbend Clinic", role: "biller" };
const JOINED: SignedIn = { access_token: "token", user: CODER };

describe("InvitationsPanel", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    forgetRemote(INVITATIONS_KEY);
    vi.mocked(getInvitations).mockResolvedValue([LAKESIDE, RIVERBEND]);
    vi.mocked(acceptInvitation).mockResolvedValue(JOINED);
    vi.mocked(declineInvitation).mockResolvedValue(undefined);
    vi.mocked(refreshSession).mockResolvedValue(true);
  });

  it("lists each practice that invited the person with the role offered", async () => {
    render(<InvitationsPanel />);
    const list = await screen.findByRole("list", { name: "Practices that invited you" });
    expect(within(list).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      "Lakeside Primary CareCoderAcceptDecline",
      "Riverbend ClinicBillerAcceptDecline",
    ]);
  });

  it("shows nothing when no practice is waiting for an answer", async () => {
    vi.mocked(getInvitations).mockResolvedValue([]);
    const { container } = render(<InvitationsPanel />);
    await waitFor(() => expect(getInvitations).toHaveBeenCalled());
    expect(container).toBeEmptyDOMElement();
  });

  it("joins only the practice whose invitation is accepted, then opens it", async () => {
    render(<InvitationsPanel />);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Accept the invitation from Riverbend Clinic" }));
    expect(acceptInvitation).toHaveBeenCalledWith("practice-2");
    expect(acceptInvitation).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(enterPractice).toHaveBeenCalledWith(JOINED));
  });

  it("declines an invitation, keeps the session and lists the rest", async () => {
    vi.mocked(getInvitations).mockResolvedValueOnce([LAKESIDE, RIVERBEND]).mockResolvedValueOnce([LAKESIDE]);
    render(<InvitationsPanel />);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Decline the invitation from Riverbend Clinic" }));
    expect(declineInvitation).toHaveBeenCalledWith("practice-2");
    await waitFor(() => expect(screen.queryByText("Riverbend Clinic")).not.toBeInTheDocument());
    expect(screen.getByText("Lakeside Primary Care")).toBeInTheDocument();
    expect(signOut).not.toHaveBeenCalled();
  });

  it("signs out once the last invitation of a person with no practice is declined", async () => {
    vi.mocked(getInvitations).mockResolvedValue([RIVERBEND]);
    vi.mocked(refreshSession).mockResolvedValue(false);
    render(<InvitationsPanel />);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Decline the invitation from Riverbend Clinic" }));
    await waitFor(() => expect(signOut).toHaveBeenCalled());
  });

  it("shows the server's reason when an invitation can no longer be accepted", async () => {
    vi.mocked(acceptInvitation).mockRejectedValue(new ApiError(404, "not_found", "invitation not found"));
    render(<InvitationsPanel />);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Accept the invitation from Lakeside Primary Care" }));
    expect(await screen.findByText(/invitation not found/i)).toBeInTheDocument();
    expect(enterPractice).not.toHaveBeenCalled();
  });
});
