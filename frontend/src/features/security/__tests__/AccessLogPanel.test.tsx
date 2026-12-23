import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { exportAccessLog, getAccessLog } from "@/lib/api/practice";
import type { AccessLogPage, User } from "@/lib/api/types";
import { saveFile } from "@/lib/download";
import { clearSession, setSession } from "@/lib/session/store";
import { AccessLogPanel } from "../AccessLogPanel";
import { COMPLETE_TIER } from "@/lib/api/__tests__/serviceTier";

const router = vi.hoisted(() => ({ replace: vi.fn(), push: vi.fn() }));
const search = vi.hoisted(() => ({ value: "" }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(search.value),
  usePathname: () => "/insights/access-log",
  useRouter: () => router,
}));
vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; children: ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));
vi.mock("@/lib/api/practice", () => ({ getAccessLog: vi.fn(), exportAccessLog: vi.fn() }));
vi.mock("@/lib/download", () => ({ saveFile: vi.fn() }));

const COMPLIANCE: User = {
  id: "user-9",
  name: "Jordan Diaz",
  email: "jordan@lakeside.example.com",
  role: "compliance",
  billing_only: false,
  practice: {
    id: "practice-1",
    name: "Lakeside Primary Care",
    checks: { em: true, icd: true, cdi: true, audit: true, mips: false, hcc: false },
    ...COMPLETE_TIER,
    can_send_texts: true,
    idle_minutes: 15,
    time_zone: "America/Chicago",
    ask_lower_acceptance: true,
    ask_raise_approval: false,
  },
  practices: [],
};

const PAGE: AccessLogPage = {
  items: [
    {
      at: "2026-11-20T15:00:00Z",
      actor: "Priya Nair",
      actor_kind: "user",
      action: "opened note",
      note_id: "note-1",
      detail: null,
      ip: "203.0.113.7",
      user_agent: null,
    },
  ],
  total: 1,
  offset: 0,
  page_size: 200,
  people: [{ id: "user-3", name: "Priya Nair" }],
  actions: ["opened note", "signed in"],
};

const FILTERS = {
  start: "2026-11-01",
  end: "2026-11-27",
  user_id: null,
  action: "opened note",
  note_id: null,
  patient: "Reyes",
  birth_date: null,
};

describe("AccessLogPanel", () => {
  beforeEach(() => {
    setSession({ access_token: "token", user: COMPLIANCE });
    search.value = "start=2026-11-01&end=2026-11-27&action=opened+note";
    vi.mocked(getAccessLog).mockResolvedValue(PAGE);
  });

  afterEach(() => {
    clearSession();
    vi.resetAllMocks();
  });

  it("asks for the filtered entries and exports them with the same filters", async () => {
    const blob = new Blob(["at,actor"], { type: "text/csv" });
    vi.mocked(exportAccessLog).mockResolvedValue({ blob, fileName: "bodha-access-log-20261128-1500.csv" });
    render(<AccessLogPanel />);
    await screen.findByText("Priya Nair");
    expect(screen.getByText("20 Nov 2026, 09:00")).toBeInTheDocument();
    const patient = screen.getByRole("searchbox", { name: "Patient name" });
    fireEvent.change(patient, { target: { value: "Reyes" } });
    fireEvent.keyDown(patient, { key: "Enter" });

    await waitFor(() => expect(getAccessLog).toHaveBeenLastCalledWith(FILTERS, 0));
    expect(screen.getByRole("combobox", { name: "Person" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Export" }));

    await waitFor(() => expect(exportAccessLog).toHaveBeenCalledWith(FILTERS));
    await waitFor(() => expect(saveFile).toHaveBeenCalledWith(blob, "bodha-access-log-20261128-1500.csv"));
  });

  it("applies a typed note ID when Enter is pressed and goes back to the first page", async () => {
    render(<AccessLogPanel />);
    await screen.findByText("Priya Nair");
    const note = screen.getByRole("searchbox", { name: "Note ID" });

    fireEvent.change(note, { target: { value: "note-1" } });
    expect(router.replace).not.toHaveBeenCalled();
    fireEvent.keyDown(note, { key: "Enter" });

    expect(router.replace).toHaveBeenCalledWith("/insights/access-log?start=2026-11-01&end=2026-11-27&action=opened+note&note=note-1", { scroll: false });
  });

  it("keeps a typed patient name and birth date out of the address, and takes them out of an older link", async () => {
    search.value = "start=2026-11-01&end=2026-11-27&action=opened+note&patient=Reyes&born=1959-03-02";
    router.replace.mockImplementation((address: string) => {
      search.value = address.split("?")[1] ?? "";
    });
    render(<AccessLogPanel />);
    await screen.findByText("Priya Nair");

    expect(router.replace).toHaveBeenCalledWith("/insights/access-log?start=2026-11-01&end=2026-11-27&action=opened+note", { scroll: false });
    expect(getAccessLog).toHaveBeenCalledWith({ ...FILTERS, patient: null }, 0);
    const patient = screen.getByRole("searchbox", { name: "Patient name" });
    fireEvent.change(patient, { target: { value: "Reyes" } });
    fireEvent.keyDown(patient, { key: "Enter" });

    await waitFor(() => expect(getAccessLog).toHaveBeenLastCalledWith(FILTERS, 0));
    expect(router.replace.mock.calls.flat().join(" ")).not.toMatch(/Reyes|1959/);
  });
});
