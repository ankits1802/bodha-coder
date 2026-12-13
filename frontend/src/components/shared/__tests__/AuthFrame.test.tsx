import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AuthFrame, AuthTitle, ExpiredLink } from "../AuthFrame";

describe("AuthFrame", () => {
  it("heads a sign-in form with the brand and its title under it", () => {
    render(
      <AuthFrame>
        <AuthTitle>Sign in</AuthTitle>
      </AuthFrame>,
    );
    expect(screen.getByRole("heading", { level: 1, name: "Bodha Assure" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 2, name: "Sign in" })).toBeInTheDocument();
  });

  it("leaves the page's own title as the only first-level heading on a record page", () => {
    render(
      <AuthFrame width="record">
        <h1>Verify a signed record</h1>
      </AuthFrame>,
    );
    expect(screen.getByText("Bodha Assure")).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 1 }).map((heading) => heading.textContent)).toEqual(["Verify a signed record"]);
  });
});

describe("ExpiredLink", () => {
  it("says the link has expired and offers the way forward as a button-shaped link", () => {
    render(<ExpiredLink action={{ href: "/sign-up", label: "Start again" }} />);
    expect(screen.getByRole("alert")).toHaveTextContent("This link has expired.");
    expect(screen.getByRole("link", { name: "Start again" })).toHaveAttribute("href", "/sign-up");
  });

  it("stands alone when there is nowhere to go", () => {
    render(<ExpiredLink />);
    expect(screen.getByRole("alert")).toHaveTextContent("This link has expired.");
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});
