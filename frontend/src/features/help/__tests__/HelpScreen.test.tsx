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
      "Ask the provider",
      "Two-step verification and recovery codes",
      "Appearance",
      "Keyboard shortcuts",
    ]);
    expect(screen.queryByText(/the menu under your name in the sidebar/)).not.toBeInTheDocument();
    await openAll();
    expect(screen.getByText(/the menu under your name in the sidebar/)).toBeInTheDocument();
    expect(screen.getByText("Search notes")).toBeInTheDocument();
    expect(screen.getByText("Approve")).toBeInTheDocument();
  });

  it("shows a viewer only what applies to them", async () => {
    signIn("viewer");
    render(<HelpScreen />);
    expect(headings()).toEqual(["Upload notes", "Two-step verification and recovery codes", "Appearance", "Keyboard shortcuts"]);
    await openAll();
    expect(screen.getByText("Show keyboard shortcuts")).toBeInTheDocument();
    expect(screen.queryByText("Search notes")).not.toBeInTheDocument();
  });
});
