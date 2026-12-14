import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CODER } from "@/features/queue/__tests__/fixtures";
import { forgetRemote } from "@/hooks/remoteCache";
import { getAuditProjects } from "@/lib/api/audits";
import { ApiError } from "@/lib/api/errors";
import { clearSession, setSession } from "@/lib/session/store";
import { ProjectsScreen } from "../ProjectsScreen";
import { COMPLIANCE_USER, PROJECT } from "./auditFixtures";

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(""),
  usePathname: () => "/audit",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));
vi.mock("@/lib/api/audits", () => ({ getAuditProjects: vi.fn() }));

const TOTALS = { projects: 1, read: 5912, billed_higher: 1140, revert: 46310 };

describe("bulk audit projects", () => {
  beforeEach(() => setSession({ access_token: "token", user: COMPLIANCE_USER }));

  afterEach(() => {
    clearSession();
    forgetRemote("audit:projects");
    vi.mocked(getAuditProjects).mockReset();
  });

  it("lists each project with its reading, outcomes and status, and starts a new one from the one primary", async () => {
    vi.mocked(getAuditProjects).mockResolvedValue({ projects: [PROJECT], totals: TOTALS });
    render(<ProjectsScreen />);

    const table = await screen.findByRole("table", { name: "Projects" });
    const row = within(table).getByRole("row", { name: /Two-year chart review/ });
    expect(within(row).getByRole("link", { name: "Two-year chart review" })).toHaveAttribute("href", "/audit/project-1");
    expect(row).toHaveTextContent("5,912 of 9,840");
    expect(row).toHaveTextContent("$46,310.00");
    expect(row).toHaveTextContent("Reading");
    expect(screen.getByRole("region", { name: "All projects" })).toHaveTextContent("Claims to revert");
    expect(screen.getByRole("link", { name: "New project" })).toHaveAttribute("href", "/audit/new");
  });

  it("says when there are no projects yet", async () => {
    vi.mocked(getAuditProjects).mockResolvedValue({ projects: [], totals: { ...TOTALS, projects: 0 } });
    render(<ProjectsScreen />);
    expect(await screen.findByText("No projects yet")).toBeInTheDocument();
  });

  it("offers to try again when the projects cannot be loaded", async () => {
    vi.mocked(getAuditProjects).mockRejectedValue(new ApiError(500, "server_error", "Something went wrong."));
    render(<ProjectsScreen />);
    expect(await screen.findByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("lets a coder open the projects and start one, as Dr A K asked on 14 December", async () => {
    setSession({ access_token: "token", user: CODER });
    vi.mocked(getAuditProjects).mockResolvedValue({ projects: [PROJECT], totals: TOTALS });
    render(<ProjectsScreen />);
    expect(await screen.findByRole("link", { name: "Two-year chart review" })).toHaveAttribute("href", "/audit/project-1");
    expect(screen.getByRole("link", { name: "New project" })).toHaveAttribute("href", "/audit/new");
  });

  it("keeps a biller out of the area", () => {
    setSession({ access_token: "token", user: { ...CODER, role: "biller" } });
    render(<ProjectsScreen />);
    expect(screen.getByText("Your role can't open this page.")).toBeInTheDocument();
    expect(getAuditProjects).not.toHaveBeenCalled();
  });
});
