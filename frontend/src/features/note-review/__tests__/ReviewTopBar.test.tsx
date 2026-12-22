import { fireEvent, render, screen } from "@testing-library/react";
import type { AnchorHTMLAttributes, ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { ReviewTopBar } from "../components/ReviewTopBar";
import type { Step } from "../useNoteData";

vi.mock("next/link", () => ({
  default: ({ href, children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string; children: ReactNode }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

function renderBar(onGo: (step: Step) => void) {
  return render(
    <ReviewTopBar
      backHref="/queue"
      title="Elena Varga"
      neighbours={{ previous: { id: "note-1", offset: 0 }, next: null, index: 2, total: 2 }}
      onGo={onGo}
      onOpenPdf={null}
      pdfPending={false}
    />,
  );
}

describe("ReviewTopBar", () => {
  it("names the previous and next buttons with the keys the shortcut list shows", () => {
    const onGo = vi.fn();
    renderBar(onGo);

    const previous = screen.getByRole("button", { name: "Previous note (Shift+K)" });
    const next = screen.getByRole("button", { name: "Next note (Shift+J)" });
    expect(previous).toHaveAttribute("title", "Previous note (Shift+K)");
    expect(next).toBeDisabled();
    fireEvent.click(previous);
    expect(onGo).toHaveBeenCalledWith({ id: "note-1", offset: 0 });
  });

  it("shows the note's place in the lane", () => {
    renderBar(vi.fn());

    expect(screen.getByText("Note 2 of 2")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Review queue" })).toHaveAttribute("href", "/queue");
  });

  it("puts the file actions behind a menu for a phone, and the patient's name in the bar", () => {
    const onOpenPdf = vi.fn();
    render(
      <ReviewTopBar
        backHref="/queue"
        title="Dr Example · Office"
        patient="Elena Varga"
        neighbours={{ previous: null, next: null, index: null, total: 0 }}
        onGo={vi.fn()}
        onOpenPdf={onOpenPdf}
        pdfPending={false}
      />,
    );
    expect(screen.getByText("Elena Varga")).toHaveClass("lg:hidden");
    expect(screen.getByText("Dr Example · Office")).toHaveClass("max-lg:hidden");
    fireEvent.click(screen.getByRole("button", { name: "More note actions" }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Original PDF" }));
    expect(onOpenPdf).toHaveBeenCalledOnce();
  });
});
