import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { WhyBreakdown } from "../components/WhyBreakdown";
import { NOTE } from "./auditFixtures";

describe("why a level was suggested", () => {
  it("lets the reasoning and the comments fill their panel", () => {
    render(<WhyBreakdown href="/notes/note-1" why={NOTE.why} />);

    for (const text of [NOTE.why?.reasoning ?? "", NOTE.why?.recommendation ?? ""]) {
      expect(screen.getByText(text).className).not.toContain("max-w");
    }
  });
});
