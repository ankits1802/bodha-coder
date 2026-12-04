import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { approveCopiedTemplate, getCopiedPattern, getCopiedText } from "@/lib/api/defensibility";
import type { CopiedPatternDetail, CopiedTextProvider } from "@/lib/api/types";
import { CopiedTextPanel } from "../components/CopiedTextPanel";
import { patternFacts } from "../copiedText";

const search = vi.hoisted(() => ({ value: "" }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(search.value),
  usePathname: () => "/compliance",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));
vi.mock("@/hooks/usePracticeToday", () => ({ usePracticeToday: () => "2026-11-30" }));
vi.mock("@/lib/api/defensibility", () => ({
  getCopiedText: vi.fn(),
  getCopiedPattern: vi.fn(),
  approveCopiedTemplate: vi.fn(),
}));

const PASSAGE = "Advanced dementia with dependence in all activities of daily living. Continue current care plan.";

function provider(clusterId: number): CopiedTextProvider {
  return {
    provider_id: "p1",
    provider_name: "Elena Varga",
    notes: 8,
    patterns: [
      { cluster_id: clusterId, section: "assessment_plan", notes: 8, patients: 6, first_date: "2026-11-03", last_date: "2026-11-28" },
    ],
  };
}

function detail(clusterId: number): CopiedPatternDetail {
  return {
    cluster_id: clusterId,
    section: "assessment_plan",
    passage: PASSAGE,
    source_note_id: "note-1",
    approved: false,
    notes: [
      {
        id: "note-1",
        patient_name: "Lena Castellano",
        file_name: "visit.pdf",
        service_date: "2026-11-03",
        status: "ready",
        lane: "coder",
        lane_reason: "code_changes",
        headline: "Billed too high",
      },
    ],
  };
}

async function openPattern(user: ReturnType<typeof userEvent.setup>, listName: string): Promise<void> {
  const list = await screen.findByRole("list", { name: listName });
  await user.click(within(list).getByRole("button", { name: /Elena Varga/ }));
  const patterns = await screen.findByRole("list", { name: "Copied text by Elena Varga" });
  await user.click(within(patterns).getByRole("button", { name: /Assessment and plan/ }));
}

describe("patternFacts", () => {
  it("names the notes, the patients and the days the passage was used", () => {
    expect(patternFacts(provider(1).patterns[0]!)).toEqual(["8 notes", "6 patients", "3 Nov – 28 Nov"]);
  });
});

describe("CopiedTextPanel", () => {
  afterEach(() => {
    search.value = "";
    vi.mocked(getCopiedText).mockReset();
    vi.mocked(getCopiedPattern).mockReset();
    vi.mocked(approveCopiedTemplate).mockReset();
  });

  it("lists each provider's copied passages and opens one with its notes", async () => {
    search.value = "month=2026-10";
    vi.mocked(getCopiedText).mockResolvedValue({ month: "2026-10", providers: [provider(41)] });
    vi.mocked(getCopiedPattern).mockResolvedValue(detail(41));
    const user = userEvent.setup();

    render(<CopiedTextPanel />);

    const list = await screen.findByRole("list", { name: "Copied text in October 2026" });
    const row = within(list).getByRole("button", { name: /Elena Varga/ });
    expect(row).toHaveTextContent("8 notes");
    expect(row).toHaveTextContent("1 pattern");
    expect(row).toHaveAttribute("aria-expanded", "false");
    await openPattern(user, "Copied text in October 2026");

    expect(await screen.findByText(PASSAGE)).toBeInTheDocument();
    const notes = screen.getByRole("list", { name: "Notes with this passage" });
    const link = within(notes).getByRole("link", { name: /Lena Castellano/ });
    expect(link).toHaveAttribute("href", "/notes/note-1");
    expect(link).toHaveTextContent("Seen 3 Nov");
    expect(getCopiedText).toHaveBeenCalledWith("2026-10");
    expect(getCopiedPattern).toHaveBeenCalledWith(41, "p1");
  });

  it("marks a passage as an approved template", async () => {
    search.value = "month=2026-09";
    vi.mocked(getCopiedText).mockResolvedValue({ month: "2026-09", providers: [provider(42)] });
    vi.mocked(getCopiedPattern).mockResolvedValue(detail(42));
    vi.mocked(approveCopiedTemplate).mockResolvedValue({
      cluster_id: 42,
      approved_at: "2026-11-30T10:00:00+00:00",
      approved_by_name: "Jordan Diaz",
    });
    const user = userEvent.setup();

    render(<CopiedTextPanel />);
    await openPattern(user, "Copied text in September 2026");
    await user.click(await screen.findByRole("button", { name: "Mark as approved template" }));

    expect(await screen.findByText("Approved template")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Mark as approved template" })).not.toBeInTheDocument();
    expect(approveCopiedTemplate).toHaveBeenCalledWith(42);
  });

  it("says when no passage was copied in the month", async () => {
    vi.mocked(getCopiedText).mockResolvedValue({ month: "2026-11", providers: [] });

    render(<CopiedTextPanel />);

    expect(await screen.findByText("No copied text in this month")).toBeInTheDocument();
    expect(getCopiedText).toHaveBeenCalledWith("2026-11");
  });
});
