import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import type { ProjectFlags as Flags } from "@/lib/api/types";
import { ProjectFlags } from "../components/ProjectFlags";

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; children: ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

const PATIENT = { provider_id: "p1", provider_name: "Rena Ortiz", visits: 6, notes: [{ id: "n1", service_date: "2025-10-02" }] };

const FLAGS: Flags = {
  threshold: 6,
  patients: 2,
  seen_often: [
    { ...PATIENT, month: "2025-10", patient_name: "Marion Hale" },
    { ...PATIENT, month: "2025-11", patient_name: "Marion Hale" },
  ],
  share: {
    code: "99310",
    project: { visits: 160, coded: 98, share: 0.61 },
    practice: { visits: 1000, coded: 180, share: 0.18 },
    standing: "far_above",
    months: [{ month: "2025-10", visits: 160, coded: 98, share: 0.61 }],
  },
};

describe("a project's flags", () => {
  it("shows the patients the server counts, two of one name told apart, and says the share's standing in words", () => {
    render(<ProjectFlags flags={FLAGS} />);
    expect(screen.getByRole("button", { name: /Patients Seen Often/ })).toHaveTextContent("2 patients");
    expect(screen.getByRole("button", { name: /99310 Share/ })).toHaveTextContent("Above practice · Of this provider's visits · practice 18%");
  });

  it("gives each approved rule a card with the notes it flags and the notes it could not check, and leaves proposed rules out", () => {
    const source = "Look for phone visits.";
    const checked = { unchecked: 0, part_of: [], practice_rule_id: null, preset_rule: null };
    const rules = [
      { id: "r1", kind: "custom" as const, params: { question: "Does the physical exam cover fewer than three body systems?", codes: ["99214"] }, source, status: "approved" as const, hits: 12, ...checked },
      { id: "r2", kind: "custom" as const, params: { question: "Is the review of systems missing or not documented system by system?", codes: [] }, source, status: "proposed" as const, hits: 0, ...checked },
      { id: "r3", kind: "required_element_absent" as const, params: { element: "signature" as const }, source, status: "approved" as const, hits: 0, unchecked: 4, part_of: [], practice_rule_id: null, preset_rule: null },
    ];
    render(<ProjectFlags flags={FLAGS} rules={rules} />);
    expect(screen.getByText("Does the physical exam cover fewer than three body systems?")).toBeInTheDocument();
    expect(screen.getByText("12 notes")).toBeInTheDocument();
    expect(screen.getByText("Billed codes: 99214")).toBeInTheDocument();
    expect(screen.getByText("Required element · Signature absent · Not checked on 4 notes")).toBeInTheDocument();
    expect(screen.getByText("Signature is missing").querySelector("[aria-hidden='true']")).toHaveClass("bg-neutral");
    expect(screen.getByText("Does the physical exam cover fewer than three body systems?").querySelector("[aria-hidden='true']")).toHaveClass("bg-warn");
    expect(screen.queryByText("Is the review of systems missing or not documented system by system?")).not.toBeInTheDocument();
  });

  it("opens a flag as an accordion with a down chevron", async () => {
    render(<ProjectFlags flags={FLAGS} />);
    const seen = screen.getByRole("button", { name: /Patients Seen Often/ });
    expect(seen).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(seen);
    expect(seen).toHaveAttribute("aria-expanded", "true");
    expect(screen.getAllByRole("heading", { level: 4 }).length).toBeGreaterThan(0);
  });
});
