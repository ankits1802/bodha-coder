import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { GuidanceRow } from "../components/GuidanceRows";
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
  it("names where a repeat-visit risk comes from, with its title, severity and reasoning", () => {
    render(
      <ul>
        <GuidanceRow finding={REPEAT} />
      </ul>,
    );
    expect(screen.getByText("Repeat visits")).toBeInTheDocument();
    expect(screen.getByText("Seen 3 times in 7 days for R42 with the same plan")).toBeInTheDocument();
    expect(screen.getByText("Medium risk")).toBeInTheDocument();
    expect(screen.getByText("Check that the note shows why this visit was needed.")).toBeInTheDocument();
  });

  it("names copied text, and nothing for an audit risk the model found", () => {
    const copied = finding({ ...REPEAT, key: "copied_text:same_passage:4", detail: { source: "copied_text" } });
    const model = finding({ ...REPEAT, key: "risk-1", detail: {} });
    const { rerender } = render(
      <ul>
        <GuidanceRow finding={copied} />
      </ul>,
    );
    expect(screen.getByText("Copied text")).toBeInTheDocument();
    rerender(
      <ul>
        <GuidanceRow finding={model} />
      </ul>,
    );
    expect(screen.queryByText("Copied text")).not.toBeInTheDocument();
    expect(screen.queryByText("Repeat visits")).not.toBeInTheDocument();
  });
});
