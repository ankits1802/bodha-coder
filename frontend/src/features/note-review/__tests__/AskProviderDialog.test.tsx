import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { askProvider } from "@/lib/api/notes";
import type { FixItem } from "@/lib/api/types";
import { AskProviderDialog } from "../components/AskProviderDialog";
import { noteDetail } from "./fixtures";

vi.mock("@/lib/api/notes", () => ({ askProvider: vi.fn() }));

const FINDING: FixItem = {
  key: "finding:0",
  group: "finding",
  text: "Please review and document, if it applies to this visit: Reason for the follow-up interval not stated.",
  finding_key: "finding:0",
  asked: false,
  left_out: false,
};
const SIGNATURE: FixItem = {
  key: "required:Provider signature",
  group: "missing",
  text: "Please document the provider signature if it applies to this visit.",
  finding_key: null,
  asked: false,
  left_out: false,
};

function items(count: number): FixItem[] {
  return Array.from({ length: count }, (_, index) => ({ ...SIGNATURE, key: `required:Element ${index}`, text: `Please document element ${index}.` }));
}

function renderDialog(fixes: FixItem[]) {
  const onSent = vi.fn();
  const base = noteDetail([]);
  const detail = { ...base, note: { ...base.note, patient_name: "Nadia Brennan", service_date: "2026-11-25" } };
  const { unmount } = render(<AskProviderDialog detail={detail} questions={[]} fixes={fixes} onClose={vi.fn()} onSent={onSent} />);
  return { user: userEvent.setup(), onSent, close: unmount, dialog: screen.getByRole("dialog", { name: "Ask Elena Varga" }) };
}

describe("the ask dialog with items to fix", () => {
  beforeEach(() => {
    vi.mocked(askProvider).mockReset();
    vi.mocked(askProvider).mockResolvedValue({ request_id: "request-1" });
  });

  it("opens with each item to fix as a written question in the server's words, and sends them with their keys", async () => {
    const { user, onSent, dialog } = renderDialog([FINDING, SIGNATURE]);
    expect(within(dialog).getByRole("textbox", { name: "Question 1 wording" })).toHaveValue(FINDING.text);
    expect(within(dialog).getByRole("textbox", { name: "Question 2 wording" })).toHaveValue(SIGNATURE.text);
    await user.click(within(dialog).getByRole("button", { name: "Send 2 questions" }));
    expect(askProvider).toHaveBeenCalledWith("note-1", {
      questions: [],
      written: [
        { text: FINDING.text, fix_key: FINDING.key },
        { text: SIGNATURE.text, fix_key: SIGNATURE.key },
      ],
      channel: "email",
      hold: true,
    });
    expect(onSent).toHaveBeenCalled();
  });

  it("keeps an edited item's key and leaves out an item removed from the dialog", async () => {
    const { user, dialog } = renderDialog([FINDING, SIGNATURE]);
    const first = within(dialog).getByRole("textbox", { name: "Question 1 wording" });
    await user.clear(first);
    await user.type(first, "Please document what the follow-up visit will check.");
    await user.click(within(dialog).getAllByRole("button", { name: "Remove" })[1] as HTMLElement);
    await user.click(within(dialog).getByRole("button", { name: "Send 1 question" }));
    expect(askProvider).toHaveBeenCalledWith("note-1", {
      questions: [],
      written: [{ text: "Please document what the follow-up visit will check.", fix_key: FINDING.key }],
      left_out: [SIGNATURE.key],
      channel: "email",
      hold: true,
    });
  });

  it("shows what is weak under the medical necessity item, sent with it and not edited in the question", () => {
    const weak = "Vital signs are missing despite the diagnoses.";
    const necessity: FixItem = { ...SIGNATURE, key: "necessity", group: "necessity", text: "Please document the reason for this visit.", detail: weak, provider_detail: weak };
    const { dialog } = renderDialog([necessity]);
    const wording = within(dialog).getByRole("textbox", { name: "Question 1 wording" });
    expect(wording).toHaveValue("Please document the reason for this visit.");
    expect(wording).toHaveAccessibleDescription(weak);
  });

  it("prefills at most ten items, says how many wait, and can send at once", async () => {
    const { user, dialog } = renderDialog(items(12));
    expect(within(dialog).getAllByRole("textbox", { name: /^Question \d+ wording$/ })).toHaveLength(10);
    expect(within(dialog).getByText("2 more items to fix wait for the next request")).toBeInTheDocument();
    expect(within(dialog).queryByRole("alert")).not.toBeInTheDocument();
    const send = within(dialog).getByRole("button", { name: "Send 10 questions" });
    expect(send).toBeEnabled();
    await user.click(send);
    expect(vi.mocked(askProvider).mock.calls[0]?.[1].written).toHaveLength(10);
    expect(vi.mocked(askProvider).mock.calls[0]?.[1].left_out).toBeUndefined();
  });

  it("keeps the wording when the dialog is closed before sending, and starts afresh once sent", async () => {
    const asked = { ...SIGNATURE, key: "required:Kept" };
    const wording = () => screen.getByRole("textbox", { name: "Question 1 wording" });
    const first = renderDialog([asked]);
    await first.user.clear(wording());
    await first.user.type(wording(), "Who signed this visit?");
    first.close();

    const second = renderDialog([asked]);
    expect(wording()).toHaveValue("Who signed this visit?");
    await second.user.click(screen.getByRole("button", { name: "Send 1 question" }));
    second.close();

    renderDialog([asked]);
    expect(wording()).toHaveValue(SIGNATURE.text);
  });
});
