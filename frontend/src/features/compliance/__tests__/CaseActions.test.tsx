import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CaseActions } from "../components/CaseActions";

vi.mock("@/lib/api/notes", () => ({ decideCompliance: vi.fn() }));

describe("a compliance case's actions", () => {
  it("opens the note in the compliance lane", () => {
    render(<CaseActions noteId="note 1" facts={null} canDecide={false} onDecided={vi.fn()} />);

    expect(screen.getByRole("link", { name: "Open note" })).toHaveAttribute("href", "/notes/note%201?lane=compliance");
  });
});
