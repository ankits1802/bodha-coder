import { describe, expect, it } from "vitest";
import type { CoderOption } from "@/lib/api/types";
import { activeChosen, chosenAfter, isChosen, isLastChosen } from "../coderChoice";

const CODERS: CoderOption[] = [
  { id: "a", name: "Avery Lane" },
  { id: "b", name: "Blake Moss" },
  { id: "c", name: "Casey Ito" },
];

describe("choosing the coders who get new notes", () => {
  it("treats no choice as every coder", () => {
    expect(CODERS.map((coder) => isChosen([], coder.id))).toEqual([true, true, true]);
    expect(isChosen(["b"], "a")).toBe(false);
  });

  it("keeps the others when one is switched off, and goes back to every coder when all are on", () => {
    expect(chosenAfter([], CODERS, "b", false)).toEqual(["a", "c"]);
    expect(chosenAfter(["a", "c"], CODERS, "b", true)).toEqual([]);
    expect(chosenAfter(["a"], CODERS, "c", true)).toEqual(["a", "c"]);
  });

  it("never lets the last chosen coder be switched off", () => {
    expect(isLastChosen(["a"], CODERS, "a")).toBe(true);
    expect(isLastChosen(["a"], CODERS, "b")).toBe(false);
    expect(isLastChosen([], CODERS, "a")).toBe(false);
    expect(isLastChosen([], [CODERS[0] as CoderOption], "a")).toBe(true);
  });

  it("drops a chosen coder who is no longer an active coder", () => {
    expect(activeChosen(["c", "gone", "a"], CODERS)).toEqual(["a", "c"]);
  });
});
