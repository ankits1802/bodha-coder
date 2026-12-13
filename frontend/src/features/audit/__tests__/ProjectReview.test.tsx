import { render, screen, within } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import type { AuditProjectReview } from "@/lib/api/types";
import { ProjectReview } from "../components/ProjectReview";

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; children: ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

const COUNT = (total: number) => ({ total, due_soon: 0 });

const REVIEW: AuditProjectReview = {
  id: "project-1",
  name: "Two-year chart review",
  provider_name: "Rena Ortiz",
  starts_on: "2025-01-01",
  ends_on: "2026-11-30",
  billed_codes: null,
  status: "open",
  lanes: { approve: COUNT(40), coder: COUNT(12), provider: COUNT(0), compliance: COUNT(3) },
  groups: { level_correct: COUNT(40), billed_lower: COUNT(4), billed_higher: COUNT(8) },
  failed: 2,
  audited: 17,
  rounds: [
    { level_group: "level_correct", percent: 5, waiting: 0, status: "checking", notes: 40, samples: 5, checked: 2 },
    { level_group: "billed_lower", percent: 10, waiting: 4, status: null, notes: 0, samples: 0, checked: 0 },
  ],
};

describe("a project's review entry points", () => {
  it("opens each lane and each sampled group in the review queue scoped to the project", () => {
    render(<ProjectReview review={REVIEW} />);
    const list = screen.getByRole("list", { name: "Review" });

    expect(within(list).getByRole("link", { name: /Ready to confirm/ })).toHaveAttribute("href", "/queue?project=project-1&lane=approve");
    expect(within(list).getByRole("link", { name: /Needs a coder/ })).toHaveTextContent("12");
    expect(within(list).getByRole("link", { name: /Compliance/ })).toHaveAttribute("href", "/queue?project=project-1&lane=compliance");
    const sample = within(list).getByRole("link", { name: /Level correct sample/ });
    expect(sample).toHaveAttribute("href", "/queue?project=project-1&group=level_correct");
    expect(sample).toHaveTextContent("2 of 5 sampled notes checked, of 40 notes in the round");
    expect(within(list).getByRole("link", { name: /Billed lower sample/ })).toHaveTextContent("4 notes waiting · 10% are sampled");
    expect(within(list).getByRole("link", { name: /Could not read/ })).toHaveTextContent("2");
    expect(within(list).getByText("Audited").parentElement).toHaveTextContent("17");
  });
});
