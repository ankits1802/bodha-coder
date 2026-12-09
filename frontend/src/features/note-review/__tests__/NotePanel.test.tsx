import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { NoteText } from "@/lib/api/types";
import { NotePanel } from "../components/NotePanel";
import type { ShownEntry } from "../reviewTabs";
import { finding } from "./fixtures";

const TEXT: NoteText = {
  revision: 1,
  source: "document",
  text: "Hypertension, blood pressure 150/90 today. Knee pain on both sides.",
  created_at: "2026-11-25T09:00:00Z",
} as NoteText;

const PRESSURE = finding({ key: "dx:I10", action: "keep", title: "Hypertension", reasoning: "Monitored with vitals", evidence: ["blood pressure 150/90"] });
const KNEE = finding({ key: "cdiq-1", kind: "cdi_query", action: "ask", title: "Which knee", evidence: ["Knee pain on both sides"] });

function renderPanel(shown: Map<string, ShownEntry>, onShow = vi.fn()) {
  render(<NotePanel texts={[TEXT]} findings={[PRESSURE, KNEE]} shown={shown} onShow={onShow} />);
  return { onShow, user: userEvent.setup() };
}

describe("NotePanel highlights", () => {
  it("opens the finding beside the highlighted words and leads to its entry", async () => {
    const entry: ShownEntry = { row: "dx:I10", section: "supported" };
    const { onShow, user } = renderPanel(new Map([["dx:I10", entry], ["cdiq-1", { row: "cdiq-1", section: null }]]));
    await user.click(screen.getByRole("button", { name: "blood pressure 150/90" }));
    const card = screen.getByRole("dialog", { name: "Finding" });
    expect(within(card).getByText("Hypertension")).toBeInTheDocument();
    expect(within(card).getByText("Monitored with vitals")).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Show in findings" }));
    expect(onShow).toHaveBeenCalledWith(entry);
    expect(screen.queryByRole("dialog", { name: "Finding" })).not.toBeInTheDocument();
  });

  it("underlines nothing the findings panel does not show", () => {
    renderPanel(new Map([["cdiq-1", { row: "cdiq-1", section: null }]]));
    expect(screen.getByRole("button", { name: "Knee pain on both sides" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "blood pressure 150/90" })).not.toBeInTheDocument();
    expect(document.querySelectorAll("mark")).toHaveLength(1);
  });

  it("opens from the keyboard and closes with Escape", async () => {
    const { user } = renderPanel(new Map([["cdiq-1", { row: "cdiq-1", section: null }]]));
    screen.getByRole("button", { name: "Knee pain on both sides" }).focus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("dialog", { name: "Finding" })).toHaveTextContent("Which knee");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog", { name: "Finding" })).not.toBeInTheDocument();
  });
});
