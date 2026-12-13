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
  it("counts a patient seen often in two months once and says the share's standing in words", () => {
    render(<ProjectFlags flags={FLAGS} />);
    expect(screen.getByRole("button", { name: /Patients seen often/ })).toHaveTextContent("1 patient");
    expect(screen.getByRole("button", { name: /99310 share/ })).toHaveTextContent("Above practice · Of this provider's visits · practice 18%");
  });

  it("opens a flag as an accordion with a down chevron", async () => {
    render(<ProjectFlags flags={FLAGS} />);
    const seen = screen.getByRole("button", { name: /Patients seen often/ });
    expect(seen).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(seen);
    expect(seen).toHaveAttribute("aria-expanded", "true");
    expect(screen.getAllByRole("heading", { level: 4 }).length).toBeGreaterThan(0);
  });
});
