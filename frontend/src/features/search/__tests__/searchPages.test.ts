import { describe, expect, it } from "vitest";
import { matchingPages } from "../searchPages";

function keys(text: string): string[] {
  return matchingPages(text).map((page) => page.key);
}

describe("the pages the search palette offers beside notes", () => {
  it("finds Appearance by its name and by what it changes", () => {
    expect(keys("appearance")).toEqual(["appearance"]);
    expect(keys("App")).toEqual(["appearance"]);
    expect(keys("  THEME ")).toEqual(["appearance"]);
    expect(keys("dark mode")).toEqual(["appearance"]);
    expect(keys("light")).toEqual(["appearance"]);
    expect(keys("text")).toEqual(["appearance"]);
    expect(keys("font size")).toEqual(["appearance"]);
    expect(keys("reduce motion")).toEqual(["appearance"]);
  });

  it("offers nothing for two letters or for a patient, provider or code", () => {
    expect(keys("da")).toEqual([]);
    expect(keys("Reyes Marisol")).toEqual([]);
    expect(keys("Elena Varga")).toEqual([]);
    expect(keys("99214")).toEqual([]);
  });
});
