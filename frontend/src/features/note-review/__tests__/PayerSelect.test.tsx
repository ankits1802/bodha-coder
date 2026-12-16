import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getPayers, setNotePayer } from "@/lib/api/notes";
import { ApiError } from "@/lib/api/errors";
import { PayerSelect } from "../components/PayerSelect";

vi.mock("@/lib/api/notes", () => ({ getPayers: vi.fn(), setNotePayer: vi.fn() }));

describe("the payor menu in note review", () => {
  beforeEach(() => vi.resetAllMocks());

  it("says why a payor could not be set, and takes no other choice while one saves", async () => {
    vi.mocked(getPayers).mockResolvedValue([{ id: "payer-1", name: "Aetna" }] as never);
    let refuse: (error: Error) => void = () => undefined;
    vi.mocked(setNotePayer).mockImplementation(() => new Promise((_resolve, reject) => (refuse = reject)));
    const changed = vi.fn();
    render(<PayerSelect noteId="note-1" payer={null} onChanged={changed} />);
    const menu = await screen.findByRole("combobox", { name: "Payor" });

    fireEvent.click(menu);
    fireEvent.click(screen.getByRole("option", { name: "Aetna" }));
    expect(menu).toBeDisabled();

    refuse(new ApiError(404, "not_found", "Payor not found"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Payor not found");
    expect(menu).toBeEnabled();
    expect(changed).not.toHaveBeenCalled();
  });
});
