import { cleanup, render, screen } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueueBackLink } from "../QueueBackLink";

const search = vi.hoisted(() => ({ value: "" }));

vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(search.value),
  usePathname: () => "/notes/note-1",
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; children: ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

const BATCH = { id: "run-1", name: "Casey's batch · 14 Dec" };

describe("the way back to a note's place in the queue", () => {
  afterEach(() => {
    search.value = "";
  });

  it("names the visit month and opens it in the queue as months by default", () => {
    render(<QueueBackLink batch={BATCH} serviceDate="2026-11-25" projectId={null} />);
    expect(screen.getByRole("link", { name: "November 2026" })).toHaveAttribute("href", "/queue?folders=month&folder=2026-11");
  });

  it("names the visit week and keeps the lane when the queue was grouped by week", () => {
    search.value = "lane=coder&reason=code_changes&folders=week";
    render(<QueueBackLink batch={BATCH} serviceDate="2027-01-02" projectId={null} />);
    expect(screen.getByRole("link", { name: "Dec 28, 2026 – Jan 3, 2027" })).toHaveAttribute("href", "/queue?lane=coder&reason=code_changes&folders=week&folder=2026-12-28");
  });

  it("names the batch and opens it when the queue was grouped by upload", () => {
    search.value = "lane=approve&folders=upload";
    render(<QueueBackLink batch={BATCH} serviceDate="2026-11-25" projectId="project-1" />);
    expect(screen.getByRole("link", { name: "Casey's batch · 14 Dec" })).toHaveAttribute("href", "/queue?lane=approve&project=project-1&folders=upload&batch=run-1");
  });

  it("leads a note from before batches back to its month, and to nothing when grouped by upload", () => {
    render(<QueueBackLink batch={null} serviceDate="2026-11-25" projectId={null} />);
    expect(screen.getByRole("link", { name: "November 2026" })).toHaveAttribute("href", "/queue?folders=month&folder=2026-11");
    cleanup();
    search.value = "folders=upload";
    render(<QueueBackLink batch={null} serviceDate="2026-11-25" projectId={null} />);
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });

  it("keeps the filters and sort the note was opened under, so the queue remembers them", () => {
    search.value = "lane=coder&folders=month&folder=2026-11&assigned=me&provider_id=provider-2&sort=impact&offset=50";
    render(<QueueBackLink batch={BATCH} serviceDate="2026-11-25" projectId={null} />);
    expect(screen.getByRole("link", { name: "November 2026" })).toHaveAttribute(
      "href",
      "/queue?lane=coder&folders=month&provider_id=provider-2&assigned=me&sort=impact&folder=2026-11",
    );
  });

  it("takes the project from the note, never from the address", () => {
    search.value = "project=project-9";
    render(<QueueBackLink batch={BATCH} serviceDate="2026-11-25" projectId={null} />);
    expect(screen.getByRole("link", { name: "November 2026" })).toHaveAttribute("href", "/queue?folders=month&folder=2026-11");
  });

  it("keeps the Batch filter the note was opened under, in months and weeks alike", () => {
    search.value = "lane=coder&folders=month&folder=2026-11&batch=run-7";
    render(<QueueBackLink batch={BATCH} serviceDate="2026-11-25" projectId={null} />);
    expect(screen.getByRole("link", { name: "November 2026" })).toHaveAttribute("href", "/queue?lane=coder&folders=month&batch=run-7&folder=2026-11");
    cleanup();
    search.value = "folders=week&folder=2026-11-23&batch=earlier";
    render(<QueueBackLink batch={null} serviceDate="2026-11-25" projectId={null} />);
    expect(screen.getByRole("link", { name: "Nov 23 – 29, 2026" })).toHaveAttribute("href", "/queue?folders=week&batch=earlier&folder=2026-11-23");
  });
});
