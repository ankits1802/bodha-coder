import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { AddendumRequestView } from "@/lib/api/types";
import { RequestList, type RequestControls } from "../components/RequestList";

function sent(id: string): AddendumRequestView {
  return {
    id,
    status: "sent",
    channel: "email",
    questions: [],
    answers: null,
    addendum_text: null,
    hold_claim: false,
    purpose: "questions",
    sent_by: "coder-1",
    asked_by: "coder-1",
    sent_at: "2026-12-03T15:00:00+00:00",
    answered_at: null,
    expires_at: "2026-12-06T15:00:00+00:00",
    extended: false,
    scheduled_at: null,
    emailed_at: null,
    reminders: 0,
    last_reminded_at: null,
    remind_after: null,
    opened_at: null,
    verified_at: null,
    cancelled_at: null,
  };
}

describe("the requests on a note", () => {
  it("reminds and cancels the request whose row was used when two are open", async () => {
    const controls: RequestControls = {
      canManage: () => true,
      canAskAgain: false,
      remind: vi.fn(),
      remindPending: false,
      remindMessage: null,
      cancel: vi.fn(),
      cancelPending: false,
      askAgain: vi.fn(),
      askAgainPending: false,
    };
    render(<RequestList noteId="note-1" requests={[sent("r-1"), sent("r-2")]} controls={controls} />);
    const user = userEvent.setup();

    await user.click(screen.getAllByRole("button", { name: "Remind and extend 2 days" }).at(-1)!);
    await user.click(screen.getAllByRole("button", { name: "Cancel request" }).at(-1)!);

    expect(controls.remind).toHaveBeenCalledWith("r-2", true);
    expect(controls.cancel).toHaveBeenCalledWith("r-2");
  });
});
