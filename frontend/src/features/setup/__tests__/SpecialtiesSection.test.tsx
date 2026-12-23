import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { draftSpecialtyRules, getSpecialtyList, getSpecialtySummaries, restoreSpecialtyList, saveSpecialtyList } from "@/lib/api/specialtyLists";
import type { SpecialtyList } from "@/lib/api/types";
import { SpecialtiesSection } from "../specialties/SpecialtiesSection";

vi.mock("@/lib/api/specialtyLists", () => ({
  getSpecialtySummaries: vi.fn(),
  getSpecialtyList: vi.fn(),
  saveSpecialtyList: vi.fn(),
  restoreSpecialtyList: vi.fn(),
  draftSpecialtyRules: vi.fn(),
}));
vi.mock("@/hooks/useQueryParams", () => ({ useQueryParams: () => ({ get: () => null, update: vi.fn() }) }));

const QUESTION = "Does the note fail to show why the test was needed?";
const LIST: SpecialtyList = {
  key: "podiatry",
  name: "Podiatry",
  state: "preset",
  revision: 0,
  provider_id: null,
  providers: [{ id: "provider-1", name: "Elena Varga" }],
  codes: [
    { code: "11720", label: "Nail debridement, 1 to 5" },
    { code: "11721", label: null },
  ],
  rules: [{ id: "podiatry-need", kind: "custom", params: { question: QUESTION, codes: ["11720"] }, needs: "The reason.", source: "CMS manual", url: "https://www.cms.gov/" }],
};
const EDITED: SpecialtyList = { ...LIST, state: "edited", revision: 1 };

function open(name: string): void {
  fireEvent.click(screen.getByRole("button", { name }));
}

describe("specialty presets", () => {
  beforeEach(() => {
    vi.mocked(getSpecialtySummaries).mockResolvedValue([
      { key: "cardiology", name: "Cardiology", covers: "Heart Tests", edited: false, providers: 0 },
      { key: "podiatry", name: "Podiatry", covers: "Nail Care", edited: true, providers: 1 },
    ]);
    vi.mocked(getSpecialtyList).mockResolvedValue(LIST);
    vi.mocked(saveSpecialtyList).mockReset().mockResolvedValue(EDITED);
    vi.mocked(restoreSpecialtyList).mockReset().mockResolvedValue(LIST);
  });

  it("opens the specialty a provider has and finds one by what it covers", async () => {
    render(<SpecialtiesSection />);
    expect(await screen.findByRole("heading", { name: "Podiatry" })).toBeInTheDocument();
    expect(screen.getByText(QUESTION)).toBeInTheDocument();
    expect(within(screen.getByRole("navigation", { name: "Specialties" })).getAllByRole("button")[0]).toHaveAccessibleName(/Podiatry/);
    expect(screen.getByRole("link", { name: "CMS manual" })).toHaveAttribute("href", "https://www.cms.gov/");
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "heart" } });
    expect(screen.getByRole("button", { name: /Cardiology/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Podiatry/ })).not.toBeInTheDocument();
  });

  it("saves the codes and rules a person kept, added and typed", async () => {
    vi.mocked(draftSpecialtyRules).mockResolvedValue({
      rules: [{ kind: "required_element_absent", params: { element: "signature" }, source: "Flag unsigned notes" }],
      unmapped: [],
    });
    render(<SpecialtiesSection />);
    await screen.findByRole("heading", { name: "Podiatry" });
    open("Edit preset");
    open("Remove 11721");
    fireEvent.change(screen.getByRole("textbox", { name: "New codes" }), { target: { value: "11730, 11720" } });
    open("Add");
    fireEvent.change(screen.getByRole("textbox", { name: "New rule" }), { target: { value: "Flag unsigned notes" } });
    open("Add rule");
    expect(await screen.findByText("Signature is missing")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("button", { name: "Save" })).toBeEnabled());
    open("Save");
    await waitFor(() =>
      expect(saveSpecialtyList).toHaveBeenCalledWith("podiatry", {
        provider_id: null,
        revision: 0,
        codes: ["11720", "11730"],
        rules: [
          { id: "podiatry-need", kind: "custom", params: { question: QUESTION, codes: ["11720"] }, source: null },
          { id: null, kind: "required_element_absent", params: { element: "signature" }, source: "Flag unsigned notes" },
        ],
      }),
    );
  });

  it("starts from scratch with nothing in the list", async () => {
    render(<SpecialtiesSection />);
    await screen.findByRole("heading", { name: "Podiatry" });
    open("Start from scratch");
    expect(screen.getByText("No codes")).toBeInTheDocument();
    expect(screen.getByText("No rules")).toBeInTheDocument();
    open("Cancel");
    expect(screen.getByText(QUESTION)).toBeInTheDocument();
  });

  it("restores an edited list after asking", async () => {
    vi.mocked(getSpecialtyList).mockResolvedValue(EDITED);
    render(<SpecialtiesSection />);
    await screen.findByRole("heading", { name: "Podiatry" });
    open("Restore preset");
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: "Restore preset" }));
    await waitFor(() => expect(restoreSpecialtyList).toHaveBeenCalledWith("podiatry", null, 1));
  });
});
