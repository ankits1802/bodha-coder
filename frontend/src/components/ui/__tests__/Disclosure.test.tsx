import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { Disclosure } from "../Disclosure";

function Controlled({ onOpenChange }: { onOpenChange: (open: boolean) => void }) {
  const [open, setOpen] = useState(true);
  return (
    <Disclosure
      title="Visit level"
      open={open}
      onOpenChange={(next) => {
        onOpenChange(next);
        setOpen(next);
      }}
    >
      <p>Rows</p>
    </Disclosure>
  );
}

describe("Disclosure", () => {
  it("is a heading button that says whether it is open and which region it controls", async () => {
    const user = userEvent.setup();
    render(
      <Disclosure title="Claim checks" aside="No claim edits">
        <p>Checks</p>
      </Disclosure>,
    );
    const toggle = screen.getByRole("button", { name: /^Claim checks/ });
    expect(toggle).toHaveTextContent("No claim edits");
    expect(screen.getByRole("heading", { level: 3 })).toContainElement(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    const region = document.getElementById(toggle.getAttribute("aria-controls") ?? "");
    expect(region).toHaveAttribute("inert");
    expect(screen.queryByText("Checks")).not.toBeInTheDocument();
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(region).not.toHaveAttribute("inert");
    expect(screen.getByText("Checks")).toBeInTheDocument();
  });

  it("opens and closes from the keyboard and keeps what it showed while it folds away", async () => {
    const user = userEvent.setup();
    render(
      <Disclosure title="Guidance" defaultOpen>
        <p>Name the stage</p>
      </Disclosure>,
    );
    const toggle = screen.getByRole("button", { name: "Guidance" });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    toggle.focus();
    await user.keyboard("{Enter}");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByText("Name the stage")).toBeInTheDocument();
    await user.keyboard(" ");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
  });

  it("follows the open state it is given", async () => {
    const onOpenChange = vi.fn();
    render(<Controlled onOpenChange={onOpenChange} />);
    await userEvent.setup().click(screen.getByRole("button", { name: "Visit level" }));
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(screen.getByRole("button", { name: "Visit level" })).toHaveAttribute("aria-expanded", "false");
  });
});
