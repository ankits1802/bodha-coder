import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getHqActivity, getHqPractices } from "@/lib/api/hq";
import type { HqActivityEntry, HqActivityPage } from "@/lib/api/types";
import { saveFile } from "@/lib/download";
import { HqActivityScreen } from "../HqActivityScreen";

const router = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn() }));
const address = vi.hoisted(() => ({ search: "" }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(address.search),
  usePathname: () => "/hq/activity",
  useRouter: () => router,
}));
vi.mock("@/lib/api/hq", () => ({ getHqActivity: vi.fn(), getHqPractices: vi.fn(), verifyAuditLog: vi.fn() }));
vi.mock("@/lib/download", async (original) => ({ ...(await original<typeof import("@/lib/download")>()), saveFile: vi.fn() }));

function entry(detail: string): HqActivityEntry {
  return { at: "2026-12-01T10:00:00+00:00", actor: "Casey Morgan", action: "practice purged", practice_id: null, detail, changes: null };
}

function pageOf(items: HqActivityEntry[], total: number, offset = 0): HqActivityPage {
  return { items, total, offset, page_size: 100, actions: ["practice purged"] };
}

beforeEach(() => {
  vi.mocked(getHqPractices).mockResolvedValue([]);
});

afterEach(() => {
  address.search = "";
  router.replace.mockReset();
  vi.mocked(getHqActivity).mockReset();
  vi.mocked(saveFile).mockReset();
});

describe("HQ activity", () => {
  it("searches the whole log on the server once typing pauses, from the first page", async () => {
    address.search = "offset=200";
    vi.mocked(getHqActivity).mockResolvedValue(pageOf([entry("Lakeside")], 2_340, 200));
    const { rerender } = render(<HqActivityScreen />);
    expect(await screen.findByText("Lakeside")).toBeInTheDocument();

    await userEvent.setup().type(screen.getByRole("searchbox", { name: "Search" }), "purged");

    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/hq/activity?q=purged", { scroll: false }));
    expect(router.replace).toHaveBeenCalledTimes(1);
    address.search = "q=purged";
    rerender(<HqActivityScreen />);
    await waitFor(() => expect(getHqActivity).toHaveBeenLastCalledWith({ practice_id: null, action: null, search: "purged", offset: 0 }));
  });

  it("says nothing matches on a later page too, and keeps Previous", async () => {
    address.search = "q=purged&offset=100";
    vi.mocked(getHqActivity).mockResolvedValue(pageOf([], 100, 100));
    render(<HqActivityScreen />);

    expect(await screen.findByText("No activity matches")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous" })).toBeEnabled();
  });

  it("exports every entry that matches, page after page, not just the page on screen", async () => {
    address.search = "q=purged";
    const first = [entry("Lakeside"), entry("Harbor")];
    const rest = [entry("Hillside")];
    vi.mocked(getHqActivity).mockImplementation(async (query) => (query.offset === 0 ? pageOf(first, 3) : pageOf(rest, 3, query.offset)));
    render(<HqActivityScreen />);
    await screen.findByText("Lakeside");

    await userEvent.setup().click(screen.getByRole("button", { name: "Export" }));

    await waitFor(() => expect(saveFile).toHaveBeenCalledTimes(1));
    expect(getHqActivity).toHaveBeenCalledWith({ practice_id: null, action: null, search: "purged", offset: 0, limit: 5000 });
    expect(getHqActivity).toHaveBeenCalledWith({ practice_id: null, action: null, search: "purged", offset: 2, limit: 5000 });
    const saved = vi.mocked(saveFile).mock.calls[0];
    expect(saved?.[1]).toBe("bodha-activity.csv");
    const lines = (await (saved?.[0] ?? new Blob()).text()).split("\n");
    expect(lines.slice(1).map((line) => line.split(",")[3])).toEqual(["Lakeside", "Harbor", "Hillside"]);
  });
});
