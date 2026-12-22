import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getClaimDetails, saveClaimDetails } from "@/lib/api/claims";
import { getPayers } from "@/lib/api/notes";
import type { ClaimDetailsRecord, ClaimVisitNeeds } from "@/lib/api/types";
import { ClaimDetailsDialog } from "../components/ClaimDetailsDialog";
import { claimRow, OFFICE_NEEDS } from "./claimFixtures";

vi.mock("@/lib/api/claims", () => ({ getClaimDetails: vi.fn(), saveClaimDetails: vi.fn() }));
vi.mock("@/lib/api/notes", () => ({ getPayers: vi.fn(), setNotePayer: vi.fn() }));

const SAVED: ClaimDetailsRecord = {
  patient_last: "Reyes",
  patient_first: "Marisol",
  patient_birth_date: "1959-03-12",
  patient_sex: "F",
  street: "9 Elm St",
  street_2: null,
  city: "Springfield",
  state: "IL",
  zip_code: "62704",
  relationship: "18",
  member_id: "XYZ123456789",
  group_number: null,
  subscriber_last: null,
  subscriber_first: null,
  facility_id: null,
  admission_date: null,
  referring_last: null,
  referring_first: null,
  referring_npi: null,
  clia_number: null,
  drugs: [],
  revision: 1,
  confirmed_at: "2026-11-26T15:00:00Z",
  confirmed_by: "Bea Biller",
};
const FACILITIES = [
  { id: "facility-1", name: "Cedar Grove Nursing Center", place_code: "32" },
  { id: "facility-2", name: "Lakeside General Hospital", place_code: "21" },
];

async function open(missing: string[], visit: Partial<ClaimVisitNeeds>): Promise<void> {
  vi.mocked(getClaimDetails).mockResolvedValue({ details: SAVED, suggested: null, visit: { ...OFFICE_NEEDS, ...visit } });
  render(<ClaimDetailsDialog row={claimRow("note-1", { status: "missing", at: null, reasons: [], missing })} onClose={vi.fn()} onSaved={vi.fn()} />);
  await screen.findByRole("heading", { name: "Visit" });
}

function type(label: string | RegExp, value: string): void {
  fireEvent.change(screen.getByRole("textbox", { name: label }), { target: { value } });
}

describe("the visit in claim details", () => {
  beforeEach(() => {
    vi.mocked(getPayers).mockResolvedValue([]);
    vi.mocked(saveClaimDetails).mockReset();
    vi.mocked(saveClaimDetails).mockResolvedValue({ details: SAVED, suggested: null, visit: OFFICE_NEEDS });
  });

  it("folds confirmed patient details and saves the chosen facility and admission date", async () => {
    await open(["facility", "admission_date"], { needs_facility: true, needs_admission: true, facilities: FACILITIES });
    expect(screen.getByRole("button", { name: /Patient and Subscriber/ })).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByText("Missing: Service facility, Admission date")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("combobox", { name: "Service facility" }));
    fireEvent.click(screen.getByRole("option", { name: "Lakeside General Hospital" }));
    expect(screen.getByText("Missing: Admission date")).toBeInTheDocument();
    type("Admission date", "11/23/2026");
    expect(screen.queryByText(/^Missing/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(saveClaimDetails).toHaveBeenCalledTimes(1));
    expect(vi.mocked(saveClaimDetails).mock.calls[0]?.[1]).toMatchObject({ facility_id: "facility-2", admission_date: "2026-11-23" });
  });

  it("offers the facility and the CLIA number the practice already keeps", async () => {
    await open([], { needs_facility: true, has_lab: true, facilities: FACILITIES, suggested_facility: "facility-1", clia_number: "05D1234567" });
    expect(screen.getByRole("combobox", { name: "Service facility" })).toHaveTextContent("Cedar Grove Nursing Center");
    expect(screen.getByRole("textbox", { name: "CLIA number" })).toHaveValue("05D1234567");
  });

  it("asks for the NDC of each drug and checks it before saving", async () => {
    await open(["ndc:J1100"], { drugs: [{ code: "J1100", units: 4 }] });
    expect(screen.getByText("Missing: NDC for J1100")).toBeInTheDocument();
    expect(screen.getByText("4 units")).toBeInTheDocument();
    type("NDC", "0641");
    type("Quantity", "1");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Use 11 digits, or the 3 parts with hyphens")).toBeInTheDocument();
    expect(saveClaimDetails).not.toHaveBeenCalled();
    type("NDC", "0641-0367-25");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(saveClaimDetails).toHaveBeenCalledTimes(1));
    expect(vi.mocked(saveClaimDetails).mock.calls[0]?.[1].drugs).toEqual([{ code: "J1100", ndc: "0641-0367-25", quantity: "1", unit: "ML" }]);
  });

  it("asks for the rest of a referring provider once one part is given", async () => {
    await open([], {});
    type(/^Referring provider last name/, "Hart");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Enter the 10-digit NPI")).toBeInTheDocument();
    expect(screen.getByText("Fill this in")).toBeInTheDocument();
    expect(saveClaimDetails).not.toHaveBeenCalled();
  });
});
