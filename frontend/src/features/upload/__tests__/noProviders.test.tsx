import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { Role } from "@/lib/api/types";
import { clearSession, setSession } from "@/lib/session/store";
import { useNoProviders } from "../useNoProviders";

function signIn(role: Role): void {
  setSession({ access_token: "token", user: { id: "user-1", name: "Priya Nair", email: "priya@example.com", role, billing_only: false, practice: null, practices: [] } });
}

function Empty() {
  const noProviders = useNoProviders();
  return (
    <>
      <p>{noProviders.empty}</p>
      {noProviders.action}
    </>
  );
}

describe("a screen with no providers yet", () => {
  afterEach(() => clearSession());

  it("offers an admin the way to Practice setup", () => {
    signIn("admin");
    render(<Empty />);
    expect(screen.getByText("Add a provider in Practice setup first.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open Practice setup" })).toHaveAttribute("href", expect.stringContaining("providers"));
  });

  it("tells compliance to ask an admin, with no link it cannot use", () => {
    signIn("compliance");
    render(<Empty />);
    expect(screen.getByText("No providers yet. Ask an admin to add one.")).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});
