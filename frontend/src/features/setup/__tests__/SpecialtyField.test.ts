import { describe, expect, it } from "vitest";
import { specialtyChoices } from "../SpecialtyField";

const LISTED = [
  { name: "Podiatry", covers: "Nail Procedures, Wound Care" },
  { name: "Urology", covers: "Prostate Biopsy" },
];

describe("specialtyChoices", () => {
  it("lists every specialty with what it covers after None", () => {
    const { value, options } = specialtyChoices(LISTED, "");
    expect(value).toBe("");
    expect(options.map((option) => option.label)).toEqual(["None", "Podiatry", "Urology"]);
    expect(options[1]?.detail).toBe("Nail Procedures, Wound Care");
  });

  it("chooses the listed specialty whatever the case it was saved in", () => {
    const { value, options } = specialtyChoices(LISTED, "podiatry");
    expect(value).toBe("Podiatry");
    expect(options).toHaveLength(3);
  });

  it("keeps a specialty the practice typed that is not on the list", () => {
    const { value, options } = specialtyChoices(LISTED, "Aerospace medicine");
    expect(value).toBe("Aerospace medicine");
    expect(options.map((option) => option.label)).toContain("Aerospace medicine");
  });
});
