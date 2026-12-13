import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ProjectForm } from "../components/ProjectForm";
import { EVERY_VISIT, type ProjectDraft } from "../projectDraft";

const DRAFT: ProjectDraft = { name: "Ortiz 2025", providerId: "prov-1", codes: EVERY_VISIT, otherCodes: "", start: "2025-01-01", end: "2025-12-31" };

describe("the new project form", () => {
  it("names the provider contact row like every other field of the form", () => {
    render(<ProjectForm draft={DRAFT} providers={[]} problems={[]} today="2026-12-13" locked={false} onChange={vi.fn()} />);
    const term = screen.getByText("Provider contact");
    expect(term.tagName).toBe("DT");
    expect(term.nextElementSibling).toHaveTextContent("Provider not contacted");
  });
});
