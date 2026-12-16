import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getAuditNoteFolders, getAuditNotes } from "@/lib/api/audits";
import type { ProjectFolder, ProjectFolders } from "@/lib/api/types";
import { clearSession, setSession } from "@/lib/session/store";
import { ProjectNotes } from "../components/ProjectNotes";
import { COMPLIANCE_USER, NOTE } from "./auditFixtures";

const router = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn() }));
const search = vi.hoisted(() => ({ value: "" }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(search.value),
  usePathname: () => "/audit/project-1",
  useRouter: () => router,
}));

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; children: ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

vi.mock("@/lib/api/audits", () => ({ getAuditNotes: vi.fn(), getAuditNoteFolders: vi.fn() }));

const OCTOBER: ProjectFolder = { id: "2025-10", start: "2025-10-01", end: "2025-10-31", total: 812, billed_higher: 140, billed_lower: 22, level_correct: 650 };
const SEPTEMBER: ProjectFolder = { id: "2025-09", start: "2025-09-01", end: "2025-09-30", total: 1, billed_higher: 1, billed_lower: 0, level_correct: 0 };
const WEEK: ProjectFolder = { id: "2025-10-13", start: "2025-10-13", end: "2025-10-19", total: 3, billed_higher: 3, billed_lower: 0, level_correct: 0 };

function toggle(name: string): HTMLElement {
  return screen.getByRole("button", { name: (accessibleName) => accessibleName.startsWith(name) });
}

describe("a project's notes in visit folders", () => {
  beforeEach(() => {
    setSession({ access_token: "token", user: COMPLIANCE_USER });
    vi.mocked(getAuditNoteFolders).mockResolvedValue({ folders: [OCTOBER, SEPTEMBER] });
    vi.mocked(getAuditNotes).mockResolvedValue({ items: [NOTE], offset: 0, page_size: 50, total: 1 });
  });

  afterEach(() => {
    clearSession();
    vi.mocked(getAuditNotes).mockReset();
    router.replace.mockReset();
    search.value = "";
  });

  it("heads each month with its counts, opens the first and asks for its notes only", async () => {
    render(<ProjectNotes projectId="project-1" codes={["99310"]} version={0} />);
    await screen.findByText("Marion Hale");

    expect(getAuditNoteFolders).toHaveBeenCalledWith("project-1", expect.objectContaining({ outcome: "billed_higher" }), "month");
    expect(screen.getByRole("heading", { level: 3, name: (name) => name.startsWith("October 2025") })).toBeInTheDocument();
    expect(toggle("October 2025")).toHaveTextContent("812 notes · 140 billed higher · 22 billed lower");
    expect(toggle("October 2025")).toHaveAttribute("aria-expanded", "true");
    expect(toggle("September 2025")).toHaveAttribute("aria-expanded", "false");
    expect(toggle("September 2025")).toHaveTextContent("1 note · 1 billed higher");
    expect(getAuditNotes).toHaveBeenCalledWith("project-1", expect.objectContaining({ folder: "2025-10", outcome: "billed_higher" }));
    expect(getAuditNotes).not.toHaveBeenCalledWith("project-1", expect.objectContaining({ folder: "2025-09" }));
  });

  it("opens the folder the address names and pages within it", async () => {
    search.value = "folder=2025-09&offset=50";
    render(<ProjectNotes projectId="project-1" codes={[]} version={0} />);
    await waitFor(() => expect(getAuditNotes).toHaveBeenCalledWith("project-1", expect.objectContaining({ folder: "2025-09", offset: 50 })));
    expect(toggle("September 2025")).toHaveAttribute("aria-expanded", "true");
  });

  it("folds the open folder in place and opens another through the address, from its first page", async () => {
    search.value = "offset=50";
    render(<ProjectNotes projectId="project-1" codes={[]} version={0} />);
    await screen.findByText("Marion Hale");

    fireEvent.click(toggle("October 2025"));
    expect(toggle("October 2025")).toHaveAttribute("aria-expanded", "false");
    expect(router.replace).not.toHaveBeenCalled();

    fireEvent.click(toggle("September 2025"));
    expect(router.replace).toHaveBeenLastCalledWith("/audit/project-1?folder=2025-09", { scroll: false });
  });

  it("groups by visit week and asks for the folders with the same filters as the notes", async () => {
    search.value = "folders=week&outcome=all&code=99310";
    vi.mocked(getAuditNoteFolders).mockResolvedValue({ folders: [WEEK] });
    render(<ProjectNotes projectId="project-1" codes={["99310"]} version={0} />);
    await screen.findByText("Marion Hale");

    expect(getAuditNoteFolders).toHaveBeenCalledWith("project-1", expect.objectContaining({ outcome: "all", code: "99310" }), "week");
    expect(getAuditNotes).toHaveBeenCalledWith("project-1", expect.objectContaining({ outcome: "all", code: "99310", folder: "2025-10-13" }));
    expect(toggle("Oct 13 – 19, 2025")).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("combobox", { name: "Group by" })).toHaveTextContent("Visit week");
  });

  it("switching the grouping clears the open folder and the page but keeps the filters", async () => {
    search.value = "outcome=all&folder=2025-09&offset=50";
    render(<ProjectNotes projectId="project-1" codes={[]} version={0} />);
    await screen.findByText("Marion Hale");

    fireEvent.click(screen.getByRole("combobox", { name: "Group by" }));
    fireEvent.click(await screen.findByRole("option", { name: "Visit week" }));
    expect(router.replace).toHaveBeenLastCalledWith("/audit/project-1?outcome=all&folders=week", { scroll: false });
  });

  it("keeps the folders and notes on screen while a project being read refreshes", async () => {
    const { rerender } = render(<ProjectNotes projectId="project-1" codes={[]} version={0} />);
    await screen.findByText("Marion Hale");
    const folderCalls = vi.mocked(getAuditNoteFolders).mock.calls.length;
    const noteCalls = vi.mocked(getAuditNotes).mock.calls.length;
    let finish: (folders: ProjectFolders) => void = () => undefined;
    vi.mocked(getAuditNoteFolders).mockReturnValueOnce(
      new Promise<ProjectFolders>((resolve) => {
        finish = resolve;
      }),
    );

    rerender(<ProjectNotes projectId="project-1" codes={[]} version={1} />);

    await waitFor(() => expect(getAuditNoteFolders).toHaveBeenCalledTimes(folderCalls + 1));
    await waitFor(() => expect(getAuditNotes).toHaveBeenCalledTimes(noteCalls + 1));
    expect(screen.getByText("Marion Hale")).toBeInTheDocument();
    expect(toggle("October 2025")).toHaveAttribute("aria-expanded", "true");
    finish({ folders: [OCTOBER, SEPTEMBER] });
    await waitFor(() => expect(toggle("October 2025")).toHaveTextContent("812 notes"));
    expect(screen.getByText("Marion Hale")).toBeInTheDocument();
    expect(getAuditNotes).toHaveBeenCalledTimes(noteCalls + 1);
  });

  it("says when no note matches the filters", async () => {
    vi.mocked(getAuditNoteFolders).mockResolvedValue({ folders: [] });
    render(<ProjectNotes projectId="project-1" codes={[]} version={0} />);
    expect(await screen.findByText("No notes here")).toBeInTheDocument();
    expect(getAuditNotes).not.toHaveBeenCalled();
  });
});
