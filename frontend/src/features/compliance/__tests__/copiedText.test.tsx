import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { approveCopiedTemplate, getCopiedPattern, getCopiedText } from "@/lib/api/defensibility";
import { CopiedTextPanel } from "../components/CopiedTextPanel";
import { PASSAGE, copiedNote, copiedProvider, patternDetail } from "./copiedTextFixtures";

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

async function openPattern(user: ReturnType<typeof userEvent.setup>, listName: string): Promise<void> {
  const list = await screen.findByRole("list", { name: listName });
  await user.click(within(list).getByRole("button", { name: /Elena Varga/ }));
  const patterns = await screen.findByRole("list", { name: "Copied text by Elena Varga" });
  await user.click(within(patterns).getByRole("button", { name: /Assessment and plan/ }));
}

describe("CopiedTextPanel", () => {
  afterEach(() => {
    search.value = "";
    vi.mocked(getCopiedText).mockReset();
    vi.mocked(getCopiedPattern).mockReset();
    vi.mocked(approveCopiedTemplate).mockReset();
  });

  it("lists each provider's copied passages and opens one with its notes", async () => {
    search.value = "month=2026-10";
    vi.mocked(getCopiedText).mockResolvedValue({ month: "2026-10", window_days: 90, providers: [copiedProvider(41)] });
    vi.mocked(getCopiedPattern).mockResolvedValue(patternDetail(41));
    const user = userEvent.setup();

    render(<CopiedTextPanel />);

    const list = await screen.findByRole("list", { name: "Copied text in October 2026" });
    expect(screen.getByText("90-day window")).toBeInTheDocument();
    const row = within(list).getByRole("button", { name: /Elena Varga/ });
    expect(row).toHaveTextContent("8 notes");
    expect(row).toHaveTextContent("1 pattern");
    expect(row).not.toHaveTextContent("outside AI");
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

  it("lists a provider's notes from an outside AI tool next to their copied passages", async () => {
    const drafted = [copiedNote("note-7", "Ana Diaz", "2026-11-04"), copiedNote("note-8", "Ben Cole", "2026-11-09")];
    vi.mocked(getCopiedText).mockResolvedValue({ month: "2026-11", window_days: 120, providers: [copiedProvider(43, drafted)] });
    const user = userEvent.setup();

    render(<CopiedTextPanel />);

    const list = await screen.findByRole("list", { name: "Copied text in November 2026" });
    expect(screen.getByText("120-day window")).toBeInTheDocument();
    const row = within(list).getByRole("button", { name: /Elena Varga/ });
    expect(row).toHaveTextContent("1 pattern");
    expect(row).toHaveTextContent("2 outside AI notes");
    await user.click(row);

    const notes = await screen.findByRole("list", { name: "Outside AI notes by Elena Varga" });
    const links = within(notes).getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual(["/notes/note-7", "/notes/note-8"]);
    expect(links[0]).toHaveTextContent("Ana Diaz");
    expect(links[0]).toHaveTextContent("Seen 4 Nov");
    expect(screen.getByRole("list", { name: "Copied text by Elena Varga" })).toBeInTheDocument();
  });

  it("marks a passage as an approved template", async () => {
    search.value = "month=2026-09";
    vi.mocked(getCopiedText).mockResolvedValue({ month: "2026-09", window_days: 60, providers: [copiedProvider(42)] });
    vi.mocked(getCopiedPattern).mockResolvedValue(patternDetail(42));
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
    vi.mocked(getCopiedText).mockResolvedValue({ month: "2026-11", window_days: 60, providers: [] });

    render(<CopiedTextPanel />);

    expect(await screen.findByText("No copied text in this month")).toBeInTheDocument();
    expect(screen.getByText("60-day window")).toBeInTheDocument();
    expect(getCopiedText).toHaveBeenCalledWith("2026-11");
  });
});
