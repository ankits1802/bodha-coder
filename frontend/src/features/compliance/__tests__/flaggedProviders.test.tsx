import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { getProviderMonth } from "@/lib/api/billing";
import type { ProviderMonthRow } from "@/lib/api/types";
import { getFlaggedNotes } from "@/lib/api/work";
import { FlaggedProvidersPanel } from "../components/FlaggedProvidersPanel";
import { flaggedProviders } from "../flaggedProviders";

const search = vi.hoisted(() => ({ value: "" }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(search.value),
  usePathname: () => "/compliance",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));
vi.mock("@/hooks/usePracticeToday", () => ({ usePracticeToday: () => "2026-11-30" }));
vi.mock("@/lib/api/billing", () => ({ getProviderMonth: vi.fn() }));
vi.mock("@/lib/api/work", () => ({ getFlaggedNotes: vi.fn() }));

function row(provider_id: string, provider_name: string, counts: Partial<ProviderMonthRow>): ProviderMonthRow {
  return {
    provider_id,
    provider_name,
    notes: 0,
    matched: 0,
    billed_too_high: 0,
    billed_too_low: 0,
    asked: 0,
    flagged: 0,
    high_risk: 0,
    straight_to_billing: 0,
    copied_text: 0,
    accepted_lower: 0,
    added_addendum: 0,
    approved_higher: 0,
    kept_billed: 0,
    ...counts,
  };
}

const VARGA = row("p1", "Elena Varga", { notes: 25, flagged: 3, billed_too_high: 4, billed_too_low: 1, high_risk: 2 });
const HADDAD = row("p2", "Omar Haddad", { notes: 1, flagged: 1 });
const ABBOTT = row("p3", "Ana Abbott", { notes: 9, flagged: 1 });
const CLEAN = row("p4", "Ines Marlowe", { notes: 40 });

const NOTE = {
  id: "note-7",
  patient_name: "Lena Castellano",
  file_name: "visit.pdf",
  service_date: "2026-11-12",
  status: "ready" as const,
  lane: "coder" as const,
  lane_reason: "returned" as const,
  headline: "Returned",
  flagged_by_name: "Casey Coder",
  flag_reason: "Exam copied from the last visit",
};

describe("flaggedProviders", () => {
  it("keeps providers with a flagged note, most flagged first, then most visits, then by name", () => {
    expect(flaggedProviders([CLEAN, HADDAD, VARGA, ABBOTT]).map((item) => item.provider_name)).toEqual([
      "Elena Varga",
      "Ana Abbott",
      "Omar Haddad",
    ]);
  });
});

describe("FlaggedProvidersPanel", () => {
  afterEach(() => {
    search.value = "";
    vi.mocked(getProviderMonth).mockReset();
    vi.mocked(getFlaggedNotes).mockReset();
  });

  it("lists the flagged providers of the chosen month and opens a provider's flagged notes", async () => {
    search.value = "month=2026-10";
    vi.mocked(getProviderMonth).mockResolvedValue({ month: "2026-10", providers: [CLEAN, VARGA] });
    vi.mocked(getFlaggedNotes).mockResolvedValue({ month: "2026-10", provider_id: "p1", provider_name: "Elena Varga", items: [NOTE] });
    const user = userEvent.setup();

    render(<FlaggedProvidersPanel />);

    const list = await screen.findByRole("list", { name: "Flagged providers in October 2026" });
    expect(within(list).queryByText("Ines Marlowe")).not.toBeInTheDocument();
    const provider = within(list).getByRole("button", { name: /Elena Varga/ });
    expect(provider).toHaveTextContent("25 visits · 4 billed too high · 1 billed too low · 2 high risk");
    expect(provider).toHaveTextContent("3 flagged");
    expect(provider).toHaveAttribute("aria-expanded", "false");
    expect(getProviderMonth).toHaveBeenCalledWith("2026-10");

    await user.click(provider);

    expect(provider).toHaveAttribute("aria-expanded", "true");
    const notes = await screen.findByRole("list", { name: "Flagged notes for Elena Varga" });
    const link = within(notes).getByRole("link", { name: /Lena Castellano/ });
    expect(link).toHaveAttribute("href", "/notes/note-7");
    expect(link).toHaveTextContent("flagged by Casey Coder");
    expect(link).toHaveTextContent("Exam copied from the last visit");
    expect(link).toHaveTextContent("Returned");
    expect(getFlaggedNotes).toHaveBeenCalledWith("p1", "2026-10");
  });

  it("says when nobody was flagged in the month", async () => {
    vi.mocked(getProviderMonth).mockResolvedValue({ month: "2026-11", providers: [CLEAN] });

    render(<FlaggedProvidersPanel />);

    expect(await screen.findByText("No flagged notes in this month")).toBeInTheDocument();
    expect(getProviderMonth).toHaveBeenCalledWith("2026-11");
  });

  it("offers to try again when the month cannot be loaded", async () => {
    search.value = "month=2026-09";
    vi.mocked(getProviderMonth).mockRejectedValue(new Error("offline"));

    render(<FlaggedProvidersPanel />);

    expect(await screen.findByRole("button", { name: "Try again" })).toBeInTheDocument();
  });
});
