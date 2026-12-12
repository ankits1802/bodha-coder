import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { AuditNoteRow } from "../components/AuditNoteRow";
import { NOTE } from "./auditFixtures";

function renderRow(note = NOTE) {
  return render(
    <table>
      <tbody>
        <AuditNoteRow note={note} />
      </tbody>
    </table>,
  );
}

describe("an audit note row", () => {
  it("shows the billed, Bodha and coder levels and the amount to revert, folded until asked", () => {
    renderRow();
    const row = screen.getByRole("row", { name: /Marion Hale/ });
    expect(row).toHaveTextContent("14 Oct 2025");
    expect(row).toHaveTextContent("99310");
    expect(row).toHaveTextContent("99309");
    expect(row).toHaveTextContent("$41.80");
    expect(within(row).getByRole("link", { name: "Marion Hale" })).toHaveAttribute("href", "/notes/note-1");
    expect(screen.getByRole("button", { name: "Details for Marion Hale, 14 Oct 2025" })).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("Moderate decision making")).not.toBeInTheDocument();
  });

  it("opens to the decision making by the MDM table's elements and a link to note review", async () => {
    renderRow();
    await userEvent.click(screen.getByRole("button", { name: "Details for Marion Hale, 14 Oct 2025" }));

    expect(screen.getByRole("button", { name: "Details for Marion Hale, 14 Oct 2025" })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Moderate decision making")).toBeInTheDocument();
    expect(screen.getByText("Number and Complexity of Problems Addressed")).toBeInTheDocument();
    expect(screen.getByText("Moderate · needs High")).toBeInTheDocument();
    expect(screen.getByText("Risk of Complications and/or Morbidity or Mortality of Patient Management")).toBeInTheDocument();
    expect(screen.getByText("Short")).toBeInTheDocument();
    expect(screen.getByText("Met")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open in note review" })).toHaveAttribute("href", "/notes/note-1");
  });

  it("says a note not read yet has no breakdown", async () => {
    renderRow({ ...NOTE, status: "queued", level_group: null, billed: null, bodha: null, difference: null, why: null });
    await userEvent.click(screen.getByRole("button", { name: /Details for Marion Hale/ }));
    expect(screen.getByText("Not read yet")).toBeInTheDocument();
  });
});
