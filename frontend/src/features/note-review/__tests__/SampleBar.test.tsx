import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { checkSample } from "@/lib/api/rounds";
import type { NoteDetail } from "@/lib/api/types";
import { SampleBar } from "../components/SampleBar";
import { noteDetail } from "./fixtures";

vi.mock("@/lib/api/rounds", () => ({ checkSample: vi.fn() }));

function sampled(result: "agreed" | "changed" | null): NoteDetail {
  const detail = noteDetail([], { sample: { round_id: "round-1", level_group: "billed_lower", result } });
  return { ...detail, note: { ...detail.note, patient_name: "Ana Diaz" } } as NoteDetail;
}

describe("sample bar", () => {
  afterEach(() => vi.mocked(checkSample).mockReset());

  it("shows nothing for a note outside a sample", () => {
    const { container } = render(<SampleBar detail={noteDetail([])} canCheck onChecked={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("checks a sampled note and tells the screen to reload", async () => {
    const onChecked = vi.fn();
    vi.mocked(checkSample).mockResolvedValue({ level_group: "billed_lower", project_id: null, percent: 10, waiting: 0, ended: false, round: null });
    render(<SampleBar detail={sampled(null)} canCheck onChecked={onChecked} />);
    expect(screen.getByRole("region", { name: "Sample check" })).toHaveTextContent("In the billed-lower sample");
    await userEvent.click(screen.getByRole("button", { name: "Bodha is right for Ana Diaz" }));
    expect(checkSample).toHaveBeenCalledWith("round-1", "note-1", "agreed");
    expect(onChecked).toHaveBeenCalledTimes(1);
  });

  it("shows the result once checked, and no buttons to someone who cannot check", () => {
    const { rerender } = render(<SampleBar detail={sampled("agreed")} canCheck onChecked={vi.fn()} />);
    expect(screen.getByText("Checked: right")).toBeInTheDocument();
    rerender(<SampleBar detail={sampled(null)} canCheck={false} onChecked={vi.fn()} />);
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("keeps the buttons and shows the reason when the check fails", async () => {
    vi.mocked(checkSample).mockRejectedValue(new Error("The round has ended"));
    render(<SampleBar detail={sampled(null)} canCheck onChecked={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Not right for Ana Diaz" }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Not right for Ana Diaz" })).toBeInTheDocument();
  });
});
