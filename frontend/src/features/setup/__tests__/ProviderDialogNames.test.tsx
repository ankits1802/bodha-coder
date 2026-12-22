import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { Provider } from "@/lib/api/types";
import { ProviderDialog } from "../ProviderDialog";

vi.mock("@/lib/api/practice", () => ({ addProvider: vi.fn(), editProvider: vi.fn() }));
vi.mock("@/lib/api/uploads", () => ({ getSpecialties: () => Promise.resolve([]) }));

const VARGA: Provider = {
  id: "prov-1",
  name: "Elena Varga",
  last_name: "Varga",
  first_name: "Elena",
  name_suffix: null,
  credential: "MD",
  specialty: null,
  npi: "1234567893",
  place_code: null,
  payer: null,
  email: "varga@clinic.example.com",
  phone: null,
  channel: "email",
  sign_in: null,
  sign_in_email: null,
  active: true,
  details: {
    taxonomy_code: null,
    license_number: null,
    license_state: null,
    dea_number: null,
    bills_under: null,
    group_npi: null,
    supervising_physician: null,
    signature_on_file: false,
  },
};

function moreOpenFor(provider: Provider | null): string | null {
  const { unmount } = render(<ProviderDialog provider={provider} places={[]} payers={[]} onClose={vi.fn()} onSaved={vi.fn()} />);
  const expanded = screen.getByRole("button", { name: "More" }).getAttribute("aria-expanded");
  unmount();
  return expanded;
}

describe("ProviderDialog and the provider's name parts", () => {
  it("opens More by itself for a provider without a last or first name", () => {
    render(<ProviderDialog provider={{ ...VARGA, last_name: null, first_name: null }} places={[]} payers={[]} onClose={vi.fn()} onSaved={vi.fn()} />);

    expect(screen.getByRole("button", { name: "More" })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("textbox", { name: "Last name, optional" })).toBeVisible();
    expect(screen.getByRole("textbox", { name: "First name, optional" })).toBeVisible();
  });

  it("opens More when either name is missing and keeps it closed for a named or a new provider", () => {
    expect(moreOpenFor({ ...VARGA, last_name: null })).toBe("true");
    expect(moreOpenFor({ ...VARGA, first_name: null })).toBe("true");
    expect(moreOpenFor(VARGA)).toBe("false");
    expect(moreOpenFor(null)).toBe("false");
  });
});
