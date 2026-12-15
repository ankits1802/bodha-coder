import { render, screen } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BatchBackLink } from "../components/ReviewHeader";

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

describe("the way back to a note's batch", () => {
  afterEach(() => {
    search.value = "";
  });

  it("names the batch and opens it in the queue", () => {
    render(<BatchBackLink batch={BATCH} projectId={null} />);
    expect(screen.getByRole("link", { name: "Casey's batch · 14 Dec" })).toHaveAttribute("href", "/queue?batch=run-1");
  });

  it("keeps the lane the note was opened from", () => {
    search.value = "lane=coder&reason=code_changes";
    render(<BatchBackLink batch={BATCH} projectId={null} />);
    expect(screen.getByRole("link", { name: "Casey's batch · 14 Dec" })).toHaveAttribute("href", "/queue?lane=coder&reason=code_changes&batch=run-1");
  });

  it("opens the project's queue for a note of a bulk audit project even when the address names no project", () => {
    search.value = "lane=approve";
    render(<BatchBackLink batch={BATCH} projectId="project-1" />);
    expect(screen.getByRole("link", { name: "Casey's batch · 14 Dec" })).toHaveAttribute("href", "/queue?lane=approve&project=project-1&batch=run-1");
  });

  it("takes the project from the note, never from the address", () => {
    search.value = "project=project-9";
    render(<BatchBackLink batch={BATCH} projectId={null} />);
    expect(screen.getByRole("link", { name: "Casey's batch · 14 Dec" })).toHaveAttribute("href", "/queue?batch=run-1");
  });
});
