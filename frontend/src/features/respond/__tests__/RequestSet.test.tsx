import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { saveProviderDraft, signProviderRequests } from "@/lib/api/respond";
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
const PREVIEW = "Late entry by Elena Varga, MD on 4 Dec 2026 for the visit of 25 Nov 2026:\nCKD, stable: Stage 3a.";
const FIRST = providerRequest({ id: "r-1" });
const SECOND = providerRequest({ id: "r-2", service_date: "2026-11-26", patient: { name: "Pike Jonah", age: 54, sex: "male" } });

function section(name: string): HTMLElement {
  return screen.getByRole("region", { name });
}

async function openQuestions(user: ReturnType<typeof userEvent.setup>, region: HTMLElement): Promise<void> {
  await user.click(within(region).getByRole("button", { name: /^Questions/ }));
}

beforeEach(() => {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  vi.mocked(saveProviderDraft).mockReset();
  vi.mocked(signProviderRequests).mockReset();
  vi.mocked(saveProviderDraft).mockResolvedValue({ preview: PREVIEW });
});

describe("answering every open request in one sitting", () => {
  it("heads each note by its visit, saves answers as they are given and signs the set once", async () => {
    const user = userEvent.setup();
    vi.mocked(signProviderRequests).mockResolvedValue({
      signed: [
        { request_id: "r-1", addendum_text: PREVIEW },
        { request_id: "r-2", addendum_text: PREVIEW },
      ],
    });
    render(<RequestSet data={providerRequests([FIRST, SECOND])} session={SESSION} />);

    const first = section("Visit 25 Nov 2026");
    const second = section("Visit 26 Nov 2026");
    expect(screen.queryByText(/Seen /)).not.toBeInTheDocument();
    await openQuestions(user, first);
    await user.click(within(first).getByRole("radio", { name: "Stage 3a" }));
    await waitFor(() => expect(saveProviderDraft).toHaveBeenCalledWith("provider-token", "r-1", {
      answers: [{ key: "dx:N18.30", choice: "Stage 3a", comment: null }],
      wording: null,
    }), { timeout: 3000 });
    expect(await within(first).findByText(/CKD, stable: Stage 3a\./)).toBeInTheDocument();

    const sign = screen.getByRole("button", { name: "Sign 2 addenda" });
    await user.click(screen.getByRole("checkbox", { name: "This is clinically accurate" }));
    expect(sign).toBeDisabled();
    await openQuestions(user, second);
    await user.click(within(second).getByRole("radio", { name: "Stage 3a" }));
    expect(sign).toBeEnabled();
    await user.click(sign);

    expect(await screen.findByRole("heading", { name: "2 Addenda Signed" })).toBeInTheDocument();
    expect(signProviderRequests).toHaveBeenCalledTimes(1);
    const body = vi.mocked(signProviderRequests).mock.calls[0]?.[1];
    expect(body?.items.map((item) => item.request_id)).toEqual(["r-1", "r-2"]);
  });

  it("lets the provider reword the addendum in their own words and go back to the answers", async () => {
    const user = userEvent.setup();
    render(<RequestSet data={providerRequests([providerRequest({ preview: PREVIEW, draft: { answers: [], wording: null } })])} session={SESSION} />);

    const preview = screen.getByRole("region", { name: "Addendum Preview" });
    await user.click(within(preview).getByRole("button", { name: "Edit wording" }));
    const wording = within(preview).getByRole("textbox", { name: "Addendum wording" });
    expect(wording).toHaveValue("CKD, stable: Stage 3a.");
    await user.clear(wording);
    await user.type(wording, "Chronic kidney disease stage 3a.");
    await waitFor(() => expect(saveProviderDraft).toHaveBeenLastCalledWith("provider-token", "request-1", expect.objectContaining({ wording: "Chronic kidney disease stage 3a." })), { timeout: 3000 });

    await user.click(within(preview).getByRole("button", { name: "Use my answers" }));
    expect(within(preview).queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("opens each note on what to fix and keeps its questions folded until asked for", async () => {
    const user = userEvent.setup();
    render(<RequestSet data={providerRequests([FIRST])} session={SESSION} />);
    const first = section("Visit 25 Nov 2026");
    const fixes = within(first).getByRole("region", { name: "What to Fix" });
    const toggle = within(first).getByRole("button", { name: "Questions · 1 to answer" });

    expect(within(fixes).getByText("What stage is the kidney disease?")).toBeInTheDocument();
    expect(within(fixes).getByText("Diagnosis Detail")).toBeInTheDocument();
    expect(fixes).not.toHaveTextContent("N18.30");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(within(first).queryByRole("radio")).not.toBeInTheDocument();

    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    await user.click(within(first).getByRole("radio", { name: "Stage 3a" }));
    expect(within(first).getByRole("button", { name: "Questions · All answered" })).toBeInTheDocument();
  });

  it("keeps the note folded in each request with Open PDF on the secure link", () => {
    render(<RequestSet data={providerRequests([FIRST])} session={SESSION} />);
    const first = section("Visit 25 Nov 2026");
    expect(within(first).getByRole("button", { name: "Open PDF" })).toBeInTheDocument();
    expect(within(first).getByRole("button", { name: "Your Note" })).toHaveAttribute("aria-expanded", "false");
  });

  it("shows what was signed earlier and says when nothing is waiting", () => {
    const signed = providerRequest({ status: "answered", addendum_text: PREVIEW, answered_at: "2026-12-04T10:00:00+00:00" });
    const { unmount } = render(<RequestSet data={providerRequests([signed])} session={SESSION} />);
    expect(screen.getByRole("heading", { name: "Signed" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Sign/ })).not.toBeInTheDocument();
    unmount();

    render(<RequestSet data={providerRequests([])} session={SESSION} />);
    expect(screen.getByText("Nothing is waiting for your answers.")).toBeInTheDocument();
  });
});
