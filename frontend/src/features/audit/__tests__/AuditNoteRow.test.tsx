import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { AuditNoteRow } from "../components/AuditNoteRow";
import { NOTE } from "./auditFixtures";

const DETAILS = "Details for Marion Hale, 14 Oct 2025";

function renderRow(note = NOTE) {
  return render(
    <table>
      <tbody>
        <AuditNoteRow note={note} projectId="project-1" />
      </tbody>
    </table>,
  );
}

describe("an audit note row", () => {
  it("shows the CPT coded, status, Bodha's level not yet audited and the amount to revert, folded until asked", () => {
    renderRow();
    const row = screen.getByRole("row", { name: /Marion Hale/ });
    expect(row).toHaveTextContent("14 Oct 2025");
    expect(row).toHaveTextContent("99310");
    expect(row).toHaveTextContent("Billed higher");
    expect(row).toHaveTextContent("99309 not yet audited");
    expect(row).toHaveTextContent("$41.80");
    expect(within(row).getByRole("link", { name: "Marion Hale" })).toHaveAttribute("href", "/notes/note-1?project=project-1");
    expect(screen.getByRole("button", { name: DETAILS })).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("Moderate decision making")).not.toBeInTheDocument();
  });

  it("shows the audited level once a coder confirmed one and the missing modifier status", () => {
    renderRow({ ...NOTE, audited: true, audited_level: "99310", outcome: "missing_modifier" });
    const row = screen.getByRole("row", { name: /Marion Hale/ });
    expect(row).toHaveTextContent("Missing modifier");
    expect(row).not.toHaveTextContent("not yet audited");
  });

  it("opens to each table's required component, the comments and the specific comments", async () => {
    renderRow();
    await userEvent.click(screen.getByRole("button", { name: DETAILS }));

    expect(screen.getByRole("button", { name: DETAILS })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Moderate decision making")).toBeInTheDocument();
    expect(screen.getByText("Table A · Number and Complexity of Problems Addressed")).toBeInTheDocument();
    expect(screen.getByText("Moderate · needs High")).toBeInTheDocument();
    expect(screen.getByText("Required component absent")).toBeInTheDocument();
    expect(screen.getByText("Required component present")).toBeInTheDocument();
    expect(screen.getByText("Document the management options considered.")).toBeInTheDocument();
    const specific = screen.getByRole("list", { name: "Specific comments" });
    expect(within(specific).getByText("Prescription drug management").parentElement).toHaveTextContent("Yes");
    expect(within(specific).getByText(/Severe Exacerbation/).parentElement).toHaveTextContent("Not mentioned");
    expect(screen.getByRole("link", { name: "Open in note review" })).toHaveAttribute("href", "/notes/note-1?project=project-1");
  });

  it("says a note not read yet has no breakdown", async () => {
    renderRow({ ...NOTE, status: "queued", level_group: null, outcome: null, billed: null, bodha: null, difference: null, why: null });
    expect(screen.getByRole("row", { name: /Marion Hale/ })).toHaveTextContent("Not read");
    await userEvent.click(screen.getByRole("button", { name: /Details for Marion Hale/ }));
    expect(screen.getByText("Not read yet")).toBeInTheDocument();
  });
});
