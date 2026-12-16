import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { QueueHeaderActions } from "../components/QueueHeaderActions";

function header(selecting: boolean) {
  return <QueueHeaderActions project={null} failed={0} retrying={false} onRetry={vi.fn()} nextHref={null} approvable={3} approving={false} onApprove={vi.fn()} selecting={selecting} />;
}

describe("the queue's one primary", () => {
  it("is Approve all while no row is ticked", () => {
    render(header(false));
    expect(screen.getByRole("button", { name: "Approve all 3" })).toHaveClass("bg-primary");
  });

  it("steps Approve all down to secondary while rows are ticked, leaving the selection bar's Approve N the one primary", () => {
    render(header(true));
    expect(screen.getByRole("button", { name: "Approve all 3" })).not.toHaveClass("bg-primary");
  });
});
