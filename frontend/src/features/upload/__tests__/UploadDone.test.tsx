import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { UploadResult } from "@/lib/api/types";
import { UploadDone } from "../components/UploadDone";
import { UploadProgress } from "../components/UploadProgress";

const ONE_BATCH: UploadResult = { accepted: ["a.pdf", "b.pdf"], batch_id: "batch-1", batch_ids: ["batch-1"], duplicates: [], same_visits: [], outside_codes: [] };
const ALL_UPLOADED: UploadResult = { accepted: [], batch_id: null, batch_ids: [], duplicates: ["a.pdf"], same_visits: [], outside_codes: [] };

describe("UploadDone", () => {
  it("takes the focus to its heading when it replaces the Sending notes panel", () => {
    const { rerender } = render(<UploadProgress progress={{ sent: 1, total: 2 }} />);
    expect(screen.getByRole("heading", { name: "Sending notes" })).toHaveFocus();

    rerender(<UploadDone result={ONE_BATCH} onMore={vi.fn()} />);

    expect(screen.getByRole("heading", { level: 2, name: "Upload complete" })).toHaveFocus();
    expect(screen.getByText("2 notes are being read.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open in the review queue" })).toHaveAttribute("href", "/queue?batch=batch-1");
  });

  it("keeps the focus on its heading when every file was already uploaded", () => {
    render(<UploadDone result={ALL_UPLOADED} onMore={vi.fn()} />);

    expect(screen.getByRole("heading", { name: "Upload complete" })).toHaveFocus();
    expect(screen.getByText("Already uploaded: a.pdf")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Upload more" })).toBeInTheDocument();
  });
});
