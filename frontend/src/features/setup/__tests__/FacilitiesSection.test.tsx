import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { addFacility, getFacilities, removeFacility, saveClia } from "@/lib/api/facilities";
import { getPlaces } from "@/lib/api/uploads";
import { FacilitiesSection } from "../FacilitiesSection";

vi.mock("@/lib/api/facilities", () => ({ getFacilities: vi.fn(), addFacility: vi.fn(), changeFacility: vi.fn(), removeFacility: vi.fn(), saveClia: vi.fn() }));
vi.mock("@/lib/api/uploads", () => ({ getPlaces: vi.fn() }));

const CEDAR = {
  id: "facility-1",
  name: "Cedar Grove Nursing Center",
  place_code: "32",
  npi: null,
  street: "410 Orchard Rd",
  street_2: null,
  city: "Naperville",
  state: "IL",
  zip_code: "605401234",
};

function type(label: string | RegExp, value: string): void {
  fireEvent.change(screen.getByRole("textbox", { name: label }), { target: { value } });
}

describe("facilities", () => {
  beforeEach(() => {
    vi.mocked(getFacilities).mockResolvedValue({ facilities: [CEDAR], place_codes: ["21", "32"], clia_number: null });
    vi.mocked(getPlaces).mockResolvedValue([
      { code: "11", name: "Office" },
      { code: "21", name: "Inpatient hospital" },
      { code: "32", name: "Nursing facility" },
    ]);
    vi.mocked(addFacility).mockResolvedValue({ id: "facility-2" });
    vi.mocked(removeFacility).mockResolvedValue(undefined);
    vi.mocked(saveClia).mockResolvedValue(undefined);
  });

  it("shows where visits happen and what is still to add", async () => {
    render(<FacilitiesSection />);
    expect(await screen.findByText("Cedar Grove Nursing Center")).toBeInTheDocument();
    expect(screen.getByText("410 Orchard Rd, Naperville, IL 60540-1234")).toBeInTheDocument();
    expect(screen.getByText("Nursing facility (32)")).toBeInTheDocument();
    expect(screen.getByText("Add NPI")).toBeInTheDocument();
  });

  it("adds a facility at a place that is one, never the office", async () => {
    render(<FacilitiesSection />);
    fireEvent.click(await screen.findByRole("button", { name: "Add facility" }));
    type("Name", "Lakeside General Hospital");
    fireEvent.click(screen.getByRole("combobox", { name: "Place of service" }));
    expect(screen.queryByRole("option", { name: "Office (11)" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("option", { name: "Inpatient hospital (21)" }));
    type("Street address", "2200 Harbor Ave");
    type("City", "Chicago");
    type("State", "il");
    const save = within(screen.getByRole("dialog", { name: "Add Facility" })).getByRole("button", { name: "Save" });
    fireEvent.click(save);
    expect(await screen.findByText("Fill this in")).toBeInTheDocument();
    expect(addFacility).not.toHaveBeenCalled();
    type("ZIP+4", "60611");
    fireEvent.click(save);
    expect(await screen.findByText("Enter all 9 digits, like 60611-1234")).toBeInTheDocument();
    expect(addFacility).not.toHaveBeenCalled();
    type("ZIP+4", "60611-1234");
    fireEvent.click(save);
    await waitFor(() => expect(addFacility).toHaveBeenCalledTimes(1));
    expect(addFacility).toHaveBeenCalledWith({
      name: "Lakeside General Hospital",
      place_code: "21",
      npi: null,
      street: "2200 Harbor Ave",
      street_2: null,
      city: "Chicago",
      state: "IL",
      zip_code: "60611-1234",
    });
  });

  it("saves the CLIA number", async () => {
    render(<FacilitiesSection />);
    await screen.findByText("Laboratory");
    type(/^CLIA number/, "05D1234567");
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(saveClia).toHaveBeenCalledWith("05D1234567"));
  });
});
