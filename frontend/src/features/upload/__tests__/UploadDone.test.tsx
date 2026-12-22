import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import type { UploadResult } from "@/lib/api/types";
import { clearSession, setSession } from "@/lib/session/store";
import { UploadDone } from "../components/UploadDone";
import { UploadProgress } from "../components/UploadProgress";

const ONE_BATCH: UploadResult = { accepted: ["a.pdf", "b.pdf"], batch_id: "batch-1", batch_ids: ["batch-1"], run_id: "run-1", duplicates: [], same_visits: [], outside_codes: [] };
const TWO_GROUPS: UploadResult = { ...ONE_BATCH, batch_ids: ["batch-1", "batch-2"] };
const ALL_UPLOADED: UploadResult = { accepted: [], batch_id: null, batch_ids: [], run_id: "run-1", duplicates: ["a.pdf"], same_visits: [], outside_codes: [] };

describe("UploadDone", () => {
  beforeEach(() => setSession({ access_token: "token", user: CODER }));
  afterEach(() => clearSession());

  it("offers Today to a viewer, who cannot open the review queue", () => {
    setSession({ access_token: "token", user: { ...CODER, role: "viewer" } });
    render(<UploadDone result={ONE_BATCH} onMore={vi.fn()} />);

    expect(screen.getByRole("link", { name: "Go to Today" })).toHaveAttribute("href", "/today");
    expect(screen.queryByRole("link", { name: "Open in the review queue" })).not.toBeInTheDocument();
  });

  it("takes the focus to its heading when it replaces the Sending notes panel", () => {
    const { rerender } = render(<UploadProgress progress={{ sent: 1, total: 2 }} />);
    expect(screen.getByRole("heading", { name: "Sending Notes" })).toHaveFocus();

    rerender(<UploadDone result={ONE_BATCH} onMore={vi.fn()} />);

    expect(screen.getByRole("heading", { level: 2, name: "Upload Complete" })).toHaveFocus();
    expect(screen.getByText("2 notes are being read.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open in the review queue" })).toHaveAttribute("href", "/queue?batch=run-1");
  });

  it("opens the whole upload as one batch in the queue even when its notes span several providers or days", () => {
    render(<UploadDone result={TWO_GROUPS} onMore={vi.fn()} />);

    expect(screen.getByRole("link", { name: "Open in the review queue" })).toHaveAttribute("href", "/queue?batch=run-1");
    expect(screen.queryByRole("link", { name: "Go to Today" })).not.toBeInTheDocument();
  });

  it("lists each file left out with the reason it was refused", () => {
    const refused = [
      { name: "big.pdf", reason: "Too large: 52 MB, limit 40 MB" },
      { name: "locked.pdf", reason: "locked.pdf is password protected; save it without a password" },
    ];
    render(<UploadDone result={ONE_BATCH} refused={refused} onMore={vi.fn()} />);

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("big.pdf · Too large: 52 MB, limit 40 MB");
    expect(alert).toHaveTextContent("locked.pdf is password protected; save it without a password");
  });

  it("keeps the focus on its heading when every file was already uploaded", () => {
    render(<UploadDone result={ALL_UPLOADED} onMore={vi.fn()} />);

    expect(screen.getByRole("heading", { name: "Upload Complete" })).toHaveFocus();
    expect(screen.getByText("Already uploaded: a.pdf")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Upload more" })).toBeInTheDocument();
  });
});
