import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { PRACTICE_DOMAINS } from "@/lib/api/domains";
import { saveSso, startSsoTest } from "@/lib/api/sso";
import type { SsoConnection, SsoSettings } from "@/lib/api/types";
import { SsoForm } from "../SsoForm";

vi.mock("@/lib/api/sso", async (original) => ({
  ...(await original<typeof import("@/lib/api/sso")>()),
  saveSso: vi.fn(),
  removeSso: vi.fn(),
  startSsoTest: vi.fn(),
  readSsoTestResult: vi.fn(),
  readSsoMetadata: vi.fn(),
}));

const CONNECTION: SsoConnection = {
  id: "sso-1",
  current: {
    version: 2,
    identity_provider: {
      entity_id: "https://idp.example.com",
      sso_url: "https://idp.example.com/sso",
      metadata_url: null,
      certificates: [{ value: "MIIC-synthetic", sha256: "ab12", subject: "CN=idp.example.com", expires_at: "2027-12-01T00:00:00Z" }],
    },
    claim_ids: [],
    email_attribute: null,
    name_attribute: null,
    create_people: false,
    new_person_role: "viewer",
    required: false,
    break_glass: [],
    mfa_context: null,
  },
  history: [],
  service_provider: { entity_id: "https://app.example.com/sso", acs_url: "https://app.example.com/sso/acs", metadata_url: "https://app.example.com/sso/metadata" },
};
const SETTINGS: SsoSettings = { admins: [], connection: CONNECTION, domains: [] };

describe("SsoForm", () => {
  it("holds Test sign-in while the form has changes that are not saved, so the test never runs on the old setup", async () => {
    vi.mocked(saveSso).mockResolvedValue(SETTINGS);
    render(<SsoForm scope={PRACTICE_DOMAINS} settings={SETTINGS} connection={CONNECTION} onChanged={vi.fn()} />);
    const user = userEvent.setup();
    const test = screen.getByRole("button", { name: "Test sign-in" });
    expect(test).toBeEnabled();

    await user.type(screen.getByRole("textbox", { name: /^Email attribute/ }), "mail");
    expect(test).toBeDisabled();
    await user.click(test);
    expect(startSsoTest).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(test).toBeEnabled());
    expect(saveSso).toHaveBeenCalledWith(PRACTICE_DOMAINS, expect.objectContaining({ email_attribute: "mail" }));
  });
});
