import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MipsEditor } from "../MipsEditor";
import { SectionForm } from "../SectionForm";

vi.mock("@/lib/api/practice", () => ({
  saveSetupSection: vi.fn(),
  addPracticeMeasure: vi.fn(),
  changePracticeMeasure: vi.fn(),
  retirePracticeMeasure: vi.fn(),
  saveMips: vi.fn(),
}));

describe("Save in Setup", () => {
  it("is secondary in a section form, as in every setup section", () => {
    const section = { complete: false, fields: ["legal_name"], optional: [], values: { legal_name: "Lakeside Family Medicine" } };
    render(<SectionForm sectionKey="practice_details" section={section} onSaved={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Save" })).not.toHaveClass("bg-primary");
  });

  it("is secondary in the MIPS measures editor", () => {
    const overview = { standard: [{ id: "117", title: "Diabetes: Eye Exam" }], addable: [], practice: [], measure_ids: [], uses_standard: true };
    render(<MipsEditor overview={overview} onReload={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Save measures" })).not.toHaveClass("bg-primary");
  });
});
