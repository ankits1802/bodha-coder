import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "@/lib/api/errors";
import { draftSpecialtyRules, getSpecialtyList, getSpecialtySummaries, saveSpecialtyList } from "@/lib/api/specialtyLists";
import type { SpecialtyDraft, SpecialtyList } from "@/lib/api/types";
import { SpecialtiesSection } from "../specialties/SpecialtiesSection";

const update = vi.hoisted(() => vi.fn());

vi.mock("@/lib/api/specialtyLists", () => ({
  getSpecialtySummaries: vi.fn(),
  getSpecialtyList: vi.fn(),
  saveSpecialtyList: vi.fn(),
  restoreSpecialtyList: vi.fn(),
  draftSpecialtyRules: vi.fn(),
}));
vi.mock("@/hooks/useQueryParams", () => ({ useQueryParams: () => ({ get: () => null, update }) }));

const LIST: SpecialtyList = {
  key: "podiatry",
  name: "Podiatry",
  state: "edited",
  revision: 1,
  provider_id: null,
  providers: [],
  codes: ["11719", "11720", "11721"].map((code) => ({ code, label: null })),
  rules: ["First?", "Second?"].map((question, index) => ({ id: `rule-${index}`, kind: "custom", params: { question, codes: [] }, needs: "", source: "", url: null })),
};

function press(name: string | RegExp): void {
  fireEvent.click(screen.getByRole("button", { name }));
}

async function startEditing(): Promise<HTMLElement> {
  render(<SpecialtiesSection />);
  await screen.findByText("First?");
  press("Edit");
  return screen.getByRole("textbox", { name: "New codes" });
}

beforeEach(() => {
  update.mockReset();
  vi.mocked(getSpecialtySummaries).mockResolvedValue([
    { key: "podiatry", name: "Podiatry", covers: "Nail Care", edited: true, providers: 1 },
    { key: "cardiology", name: "Cardiology", covers: "Heart Tests", edited: false, providers: 0 },
  ]);
  vi.mocked(getSpecialtyList).mockReset().mockResolvedValue(LIST);
  vi.mocked(saveSpecialtyList).mockReset().mockResolvedValue(LIST);
  vi.mocked(draftSpecialtyRules).mockReset();
});

describe("Save while something is still open", () => {
  it("waits until typed codes are added", async () => {
    const codes = await startEditing();
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();

    fireEvent.change(codes, { target: { value: "99213" } });
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
    expect(screen.getByText("Finish the open edits to save")).toBeInTheDocument();
    press("Add");

    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
  });

  it("waits until a rule being written has arrived", async () => {
    let arrive: (draft: SpecialtyDraft) => void = () => undefined;
    vi.mocked(draftSpecialtyRules).mockReturnValue(new Promise((resolve) => (arrive = resolve)));
    await startEditing();
    fireEvent.change(screen.getByRole("textbox", { name: "New rule" }), { target: { value: "Flag unsigned notes" } });
    press("Add rule");
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();

    await act(async () => arrive({ rules: [{ kind: "required_element_absent", params: { element: "signature" }, source: "Flag unsigned notes" }], unmapped: [] }));

    expect(screen.getByText("Signature is missing")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save" })).toBeEnabled();
  });
});

describe("a list with unsaved changes", () => {
  it("asks before another specialty replaces it", async () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
    await startEditing();
    press("Remove 11720");

    press(/Cardiology/);
    expect(ask).toHaveBeenCalledExactlyOnceWith("Leave without saving the changes to this list?");
    expect(update).not.toHaveBeenCalled();

    ask.mockReturnValue(true);
    press(/Cardiology/);
    expect(update).toHaveBeenCalledWith({ specialty: "cardiology", for: null });
  });

  it("offers Reload when someone else saved the list, and shows the list as it is now", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    vi.mocked(saveSpecialtyList).mockRejectedValue(new ApiError(409, "conflict", "someone changed this list meanwhile; load it again"));
    await startEditing();
    press("Remove 11720");
    press("Save");
    expect(await screen.findByRole("alert")).toHaveTextContent("Someone changed this list meanwhile; load it again");
    vi.mocked(getSpecialtyList).mockResolvedValue({ ...LIST, revision: 2, codes: [{ code: "11730", label: null }] });

    press("Reload");

    expect(await screen.findByText("11730")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit" })).toBeInTheDocument();
  });
});

describe("the codes and rules of a list being edited", () => {
  it("keeps codes pasted from a column apart", async () => {
    const codes = await startEditing();
    fireEvent.paste(codes, { clipboardData: { getData: () => "99213\r\n99214\n99215" } });
    expect(codes).toHaveValue("99213 99214 99215");

    press("Add");

    expect(screen.getByRole("button", { name: "Remove 99214" })).toBeInTheDocument();
  });

  it("moves the focus to the next Remove when a code or a rule is removed", async () => {
    await startEditing();
    press("Remove 11720");
    await waitFor(() => expect(screen.getByRole("button", { name: "Remove 11721" })).toHaveFocus());
    press("Remove 11721");
    await waitFor(() => expect(screen.getByRole("button", { name: "Remove 11719" })).toHaveFocus());

    const [first, second] = screen.getAllByRole("button", { name: "Remove" });
    (document.activeElement as HTMLElement).blur();
    fireEvent.click(first!);

    expect(second).toHaveFocus();
  });
});
