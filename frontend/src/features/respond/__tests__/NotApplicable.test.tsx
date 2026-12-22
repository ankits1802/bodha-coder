import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { saveProviderDraft, signProviderRequests } from "@/lib/api/respond";
import { addsNothing, isComplete, isOpenQuestion, markedNotApplicable, openAnswer } from "../answers";
import { linkChannel } from "../providerSession";
import { RequestSet } from "../RequestSet";
import { providerRequest, providerRequests } from "./requestFixture";

vi.mock("@/lib/api/respond", () => ({
  saveProviderDraft: vi.fn(),
  signProviderRequests: vi.fn(),
  getProviderDocument: vi.fn(),
  answerLevelChange: vi.fn(),
  renewProviderSession: vi.fn(),
}));

const SESSION = { channel: linkChannel("provider-token", vi.fn()), onActivity: vi.fn(), reload: vi.fn() };
const SIGNATURE = {
  key: "written:aaa",
  text: "Please document the provider signature if it applies to this visit.",
  topic: "Provider signature",
  context: [],
  options: ["Other", "Doesn't apply"],
};
const FOLLOW_UP = {
  key: "written:bbb",
  text: "Please review and document, if it applies to this visit: Reason for the follow-up interval not stated.",
  topic: "Reason for the follow-up interval not stated",
  context: [],
  options: ["Other", "Doesn't apply"],
};
const REQUEST = providerRequest({ id: "r-1", questions: [SIGNATURE, FOLLOW_UP] });

beforeEach(() => {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  vi.mocked(saveProviderDraft).mockReset();
  vi.mocked(saveProviderDraft).mockResolvedValue({ preview: null });
  vi.mocked(signProviderRequests).mockReset();
});

describe("Doesn't apply", () => {
  it("answers a written question without words, keeps an optional reason and still counts as answered", () => {
    expect(isOpenQuestion(SIGNATURE)).toBe(true);
    expect(isOpenQuestion({ ...SIGNATURE, options: ["Other"] })).toBe(true);
    const marked = markedNotApplicable(openAnswer("draft words"), true);
    expect(marked).toEqual({ choice: "Doesn't apply", comment: "draft words" });
    expect(openAnswer("Not seen today", marked)).toEqual({ choice: "Doesn't apply", comment: "Not seen today" });
    expect(markedNotApplicable(marked, false)).toEqual({ choice: "Other", comment: "draft words" });
    expect(isComplete([SIGNATURE], { [SIGNATURE.key]: { choice: "Doesn't apply", comment: "" } })).toBe(true);
    expect(addsNothing([SIGNATURE], { [SIGNATURE.key]: marked })).toBe(true);
    expect(addsNothing([SIGNATURE, FOLLOW_UP], { [SIGNATURE.key]: marked, [FOLLOW_UP.key]: openAnswer("Lab review") })).toBe(false);
  });

  it("lets the provider answer one item, mark the other as not applying, and sign", async () => {
    const user = userEvent.setup();
    render(<RequestSet data={providerRequests([REQUEST])} session={SESSION} />);
    const visit = screen.getByRole("region", { name: "Visit 25 Nov 2026" });
    await user.click(within(visit).getByRole("button", { name: "Questions · 2 to answer" }));

    const [first, second] = within(visit).getAllByRole("group");
    await user.click(within(first as HTMLElement).getByRole("checkbox", { name: "Doesn't apply" }));
    expect(within(first as HTMLElement).getByRole("textbox", { name: "Reason, optional" })).not.toBeRequired();
    expect(within(visit).getByRole("button", { name: "Questions · 1 to answer" })).toBeInTheDocument();
    await user.type(within(second as HTMLElement).getByRole("textbox", { name: "Your answer" }), "Recheck the A1c in three months");
    expect(within(visit).getByRole("button", { name: "Questions · All answered" })).toBeInTheDocument();

    await user.click(screen.getByRole("checkbox", { name: "This is clinically accurate" }));
    expect(screen.getByRole("button", { name: "Sign and add to note" })).toBeEnabled();
  });

  it("says nothing is added to the note when every item does not apply", async () => {
    const user = userEvent.setup();
    render(<RequestSet data={providerRequests([providerRequest({ id: "r-1", questions: [SIGNATURE] })])} session={SESSION} />);
    const visit = screen.getByRole("region", { name: "Visit 25 Nov 2026" });
    await user.click(within(visit).getByRole("button", { name: "Questions · 1 to answer" }));
    await user.click(within(visit).getByRole("checkbox", { name: "Doesn't apply" }));
    expect(within(screen.getByRole("region", { name: "Addendum Preview" })).getByText("Nothing is added to the note.")).toBeInTheDocument();
  });
});
