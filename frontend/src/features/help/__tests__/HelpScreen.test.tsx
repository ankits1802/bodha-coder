import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import type { Role } from "@/lib/api/types";
import { clearSession, setSession } from "@/lib/session/store";
import { HelpScreen } from "../HelpScreen";

function signIn(role: Role): void {
  setSession({ access_token: "token", user: { id: "user-1", name: "Priya Nair", email: "priya@example.com", role, billing_only: false, practice: null, practices: [] } });
}

function headings(): string[] {
  return screen.getAllByRole("heading", { level: 2 }).map((heading) => (heading.textContent ?? "").trim());
}

async function openAll(): Promise<void> {
  const user = userEvent.setup();
  for (const row of screen.getAllByRole("button", { expanded: false })) await user.click(row);
}

describe("HelpScreen", () => {
  afterEach(() => clearSession());

  it("shows a coder the sections for their work and the shortcuts they can use, each folded", async () => {
    signIn("coder");
    render(<HelpScreen />);
    expect(headings()).toEqual([
      "Upload notes",
      "Review notes",
      "A note's tabs",
      "Ask the provider",
      "Bulk audit",
      "Two-step verification and recovery codes",
      "Appearance",
      "Keyboard shortcuts",
    ]);
    expect(screen.queryByText(/the menu under your name in the sidebar/)).not.toBeInTheDocument();
    await openAll();
    expect(screen.getByText(/the menu under your name in the sidebar/)).toBeInTheDocument();
    expect(screen.getByText("Search notes")).toBeInTheDocument();
    expect(screen.getByText("Approve")).toBeInTheDocument();
    expect(screen.getByText(/Choose New project/)).toBeInTheDocument();
    expect(screen.queryByText(/choose a row of its Review panel/)).not.toBeInTheDocument();
    expect(screen.getByText(/the menu under your name in the sidebar/).className).not.toContain("max-w");
  });

  it("shows a viewer only what applies to them", async () => {
    signIn("viewer");
    render(<HelpScreen />);
    expect(headings()).toEqual(["Upload notes", "Two-step verification and recovery codes", "Appearance", "Keyboard shortcuts"]);
    await openAll();
    expect(screen.getByText("Show keyboard shortcuts")).toBeInTheDocument();
    expect(screen.queryByText("Search notes")).not.toBeInTheDocument();
  });
  it("shows an admin Bulk audit and Visit levels, and how the provider answers Doesn't apply", async () => {
    signIn("admin");
    render(<HelpScreen />);
    expect(headings()).toEqual(expect.arrayContaining(["A note's tabs", "Bulk audit", "Visit levels"]));
    expect(headings().indexOf("Bulk audit")).toBeLessThan(headings().indexOf("Billing"));
    await openAll();
    expect(screen.getByText(/marks it Doesn't apply/)).toBeInTheDocument();
    expect(screen.getByText(/Nothing is sent to the provider or billed/)).toBeInTheDocument();
  });

  it("keeps Visit levels from a coder, who runs bulk audits", () => {
    signIn("coder");
    render(<HelpScreen />);
    expect(headings()).toContain("Bulk audit");
    expect(headings()).not.toContain("Visit levels");
  });
});
