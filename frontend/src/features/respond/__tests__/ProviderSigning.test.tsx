import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { draftFrom } from "@/components/shared/signature/signatureImage";
import { signProviderRequests } from "@/lib/api/respond";
import { draftProviderSignature } from "@/lib/api/signatures";
import type { SignatureView } from "@/lib/api/types";
import type { RequestDrafts } from "../answers";
import { linkChannel } from "../providerSession";
import { SignAllPanel } from "../SignAllPanel";
import { providerRequest } from "./requestFixture";
import { SAVED_SIGNATURE } from "./signatureFixture";

vi.mock("@/lib/api/signatures", () => ({ draftProviderSignature: vi.fn() }));
vi.mock("@/lib/api/respond", () => ({ signProviderRequests: vi.fn(), saveProviderDraft: vi.fn(), renewProviderSession: vi.fn() }));
vi.mock("@/components/shared/signature/signatureImage", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/components/shared/signature/signatureImage")>()),
  draftFrom: vi.fn(),
}));

const BODY = { source: "typed" as const, typed_name: "Elena Varga", image: SAVED_SIGNATURE.image };
const ANSWERED: RequestDrafts = { "request-1": { answers: { "dx:N18.30": { choice: "Stage 3a", comment: "" } }, wording: null } };
const ITEMS = [{ request_id: "request-1", answers: [{ key: "dx:N18.30", choice: "Stage 3a", comment: null }], wording: null }];
const SESSION = { channel: linkChannel("provider-token", vi.fn()), onActivity: vi.fn(), reload: vi.fn() };

function renderPanel(remembered: SignatureView | null = SAVED_SIGNATURE, drafts: RequestDrafts = ANSWERED) {
  const onSigned = vi.fn();
  render(
    <SignAllPanel
      requests={[providerRequest()]}
      drafts={drafts}
      providerName="Elena Varga, MD"
      remembered={remembered}
      session={SESSION}
      onSigned={onSigned}
    />,
  );
  return { onSigned, sign: () => screen.getByRole("button", { name: "Sign and add to note" }) };
}

async function confirm(user: ReturnType<typeof userEvent.setup>): Promise<void> {
  await user.click(screen.getByRole("checkbox", { name: "This is clinically accurate" }));
}

beforeEach(() => {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  vi.mocked(signProviderRequests).mockReset();
  vi.mocked(draftProviderSignature).mockReset();
  vi.mocked(signProviderRequests).mockResolvedValue({ signed: [{ request_id: "request-1", addendum_text: "Late entry" }] });
});

describe("provider signing on the secure link", () => {
  it("needs a signature before signing and can remember it", async () => {
    const user = userEvent.setup();
    vi.mocked(draftFrom).mockResolvedValue(BODY);
    vi.mocked(draftProviderSignature).mockResolvedValue({ ...SAVED_SIGNATURE, id: "signature-2", source: "typed" });
    const panel = renderPanel(null);
    await confirm(user);
    expect(panel.sign()).toBeDisabled();

    screen.getByRole("radio", { name: "Draw" }).focus();
    await user.keyboard("{ArrowRight}");
    await user.click(screen.getByRole("checkbox", { name: "Remember my signature for this practice" }));
    await user.click(panel.sign());

    await waitFor(() => expect(panel.onSigned).toHaveBeenCalled());
    expect(draftProviderSignature).toHaveBeenCalledWith("provider-token", BODY);
    expect(signProviderRequests).toHaveBeenCalledWith("provider-token", {
      items: ITEMS,
      confirmed: true,
      attestation: "This is clinically accurate",
      signature_id: "signature-2",
      remember_signature: true,
    });
    expect(panel.onSigned).toHaveBeenCalledWith([{ request_id: "request-1", addendum_text: "Late entry" }]);
  });

  it("signs with the remembered signature without sending a new one", async () => {
    const user = userEvent.setup();
    const panel = renderPanel();
    expect(screen.getByRole("img", { name: "Signature of Elena Varga" })).toBeInTheDocument();
    await confirm(user);
    await user.click(panel.sign());

    await waitFor(() => expect(signProviderRequests).toHaveBeenCalled());
    expect(draftProviderSignature).not.toHaveBeenCalled();
    expect(signProviderRequests).toHaveBeenCalledWith(
      "provider-token",
      expect.objectContaining({ signature_id: null, remember_signature: false }),
    );
  });

  it("waits until every note is answered and says how many are left", async () => {
    const user = userEvent.setup();
    const panel = renderPanel(SAVED_SIGNATURE, {});
    await confirm(user);
    expect(screen.getByText("1 note still needs answers")).toBeInTheDocument();
    expect(panel.sign()).toBeDisabled();
  });
});
