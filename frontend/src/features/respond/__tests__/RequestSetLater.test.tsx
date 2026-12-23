import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { signProviderRequests } from "@/lib/api/respond";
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
const TEXT = "Late entry: Stage 3a.";
const DRAFT = { answers: [{ key: "dx:N18.30", choice: "Stage 3a", comment: null }], wording: null };
const FIRST = providerRequest({ id: "r-1", draft: DRAFT });
const LATER = providerRequest({ id: "r-2", service_date: "2026-11-26", draft: DRAFT });

beforeEach(() => {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  vi.mocked(signProviderRequests)
    .mockReset()
    .mockImplementation(async (_, body) => ({ signed: body.items.map((item) => ({ request_id: item.request_id, addendum_text: TEXT })) }));
});

describe("a question that arrives after the provider signed", () => {
  it("is shown with its stored answers and can be signed, while the signed addendum is listed once", async () => {
    const user = userEvent.setup();
    const { rerender } = render(<RequestSet data={providerRequests([FIRST])} session={SESSION} />);
    await user.click(screen.getByRole("checkbox", { name: "This is clinically accurate" }));
    await user.click(screen.getByRole("button", { name: "Sign and add to note" }));
    expect(await screen.findByRole("heading", { name: "Addendum Signed" })).toBeInTheDocument();

    const answered = providerRequest({ id: "r-1", status: "answered", addendum_text: TEXT, answered_at: "2026-12-04T10:00:00+00:00" });
    rerender(<RequestSet data={providerRequests([answered, LATER])} session={SESSION} />);

    expect(screen.getAllByText(TEXT)).toHaveLength(1);
    expect(screen.queryByRole("heading", { name: "Signed" })).not.toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Visit 26 Nov 2026" })).toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: "This is clinically accurate" }));
    await user.click(screen.getByRole("button", { name: "Sign and add to note" }));

    expect(await screen.findByRole("heading", { name: "2 Addenda Signed" })).toBeInTheDocument();
    expect(screen.queryByText("Nothing is waiting for your answers.")).not.toBeInTheDocument();
  });
});
