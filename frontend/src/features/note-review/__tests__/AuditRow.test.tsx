import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { AuditRow } from "../components/GuidanceRows";
import { finding } from "./fixtures";

const REPEAT = finding({
  key: "repeat_visit:R42",
  kind: "audit_risk",
  action: "info",
  code_before: null,
  severity: "Medium",
  title: "Seen 3 times in 7 days for R42 with the same plan",
  reasoning: "Check that the note shows why this visit was needed.",
  detail: { source: "repeat_visit", code: "R42" },
});

describe("audit risk rows", () => {
  it("names where a repeat-visit risk comes from with its title and severity, and opens to its reasoning", async () => {
    const user = userEvent.setup();
    render(<AuditRow finding={REPEAT} needsDecision={false} />);
    const toggle = screen.getByRole("button", { name: /Seen 3 times in 7 days for R42 with the same plan/ });
    expect(toggle).toHaveTextContent("Repeat visits");
    expect(toggle).toHaveTextContent("Medium risk");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText("Check that the note shows why this visit was needed.")).not.toBeInTheDocument();
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Check that the note shows why this visit was needed.")).toBeInTheDocument();
  });

  it("names copied text, and nothing for an audit risk the model found", () => {
    const copied = finding({ ...REPEAT, key: "copied_text:same_passage:4", detail: { source: "copied_text" } });
    const model = finding({ ...REPEAT, key: "risk-1", detail: {} });
    const { rerender } = render(<AuditRow finding={copied} needsDecision={false} />);
    expect(screen.getByText("Copied text")).toBeInTheDocument();
    rerender(<AuditRow finding={model} needsDecision={false} />);
    expect(screen.queryByText("Copied text")).not.toBeInTheDocument();
    expect(screen.queryByText("Repeat visits")).not.toBeInTheDocument();
  });

  it("opens by itself and says so when the risk holds approval", () => {
    render(<AuditRow finding={{ ...REPEAT, severity: "Critical" }} needsDecision />);
    const toggle = screen.getByRole("button", { name: /Seen 3 times/ });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(toggle).toHaveTextContent("Needs decision");
    expect(screen.getByText("Check that the note shows why this visit was needed.")).toBeInTheDocument();
  });
});
