import { describe, expect, it } from "vitest";
import { outsideAiCount, patternFacts, providerFacts } from "../copiedText";
import { copiedNote, copiedProvider } from "./copiedTextFixtures";

describe("copied text facts", () => {
  it("names the notes, the patients and the days the passage was used", () => {
    expect(patternFacts(copiedProvider(1).patterns[0]!)).toEqual(["8 notes", "6 patients", "3 Nov – 28 Nov"]);
  });

  it("counts a provider's notes from an outside AI tool apart from the copied passages", () => {
    const drafted = { ...copiedProvider(1, [copiedNote("n-2", "Ana Diaz", "2026-11-04")]), patterns: [], notes: 0 };
    const two = copiedProvider(1, [copiedNote("a", "A", "2026-11-04"), copiedNote("b", "B", "2026-11-05")]);

    expect(providerFacts(drafted)).toEqual([]);
    expect(providerFacts(two)).toEqual(["8 notes"]);
    expect(outsideAiCount(drafted)).toBe("1 outside AI note");
    expect(outsideAiCount(two)).toBe("2 outside AI notes");
  });
});
