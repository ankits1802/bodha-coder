import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ProvidersSection } from "../ProvidersSection";

const query = vi.hoisted(() => ({ npi: "missing" as string | null, update: vi.fn() }));

vi.mock("@/hooks/useQueryParams", () => ({ useQueryParams: () => ({ get: () => query.npi, update: query.update }) }));
vi.mock("@/lib/api/notes", () => ({ getPayers: () => Promise.resolve([]) }));
vi.mock("@/lib/api/practice", () => ({ addProvider: vi.fn(), editProvider: vi.fn(), importProviders: vi.fn(), removeProvider: vi.fn() }));
vi.mock("@/lib/api/uploads", () => ({ getPlaces: () => Promise.resolve([]), getProviders: () => Promise.resolve([]), getSpecialties: () => Promise.resolve([]) }));

function show(missingNpi: number): void {
  render(<ProvidersSection missingNpi={missingNpi} open={null} onOpened={vi.fn()} onChanged={vi.fn()} />);
}

beforeEach(() => {
  query.npi = "missing";
  query.update.mockReset();
});

describe("providers without an NPI", () => {
  it("still offers Show all once the last missing NPI was filled in", () => {
    show(0);
    expect(screen.getByText("Every active provider has an NPI")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Show all" }));

    expect(query.update).toHaveBeenCalledWith({ npi: null });
  });

  it("says nothing about NPIs when none is missing and every provider is listed", () => {
    query.npi = null;
    show(0);
    expect(screen.queryByRole("button", { name: /^Show/ })).not.toBeInTheDocument();
  });
});
