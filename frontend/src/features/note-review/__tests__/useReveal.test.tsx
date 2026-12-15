import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ReviewTab } from "../reviewView";
import { useReveal } from "../useReveal";

function RevealHarness({ onOpen }: { onOpen: (section: string) => void }) {
  const [tab, setTab] = useState<ReviewTab>("overview");
  const reveal = useReveal(tab, onOpen);
  return (
    <>
      <button type="button" onClick={() => reveal({ key: "cdiq-1", tab: "fix", section: "to-fix:questions" })}>
        Reveal
      </button>
      <button type="button" onClick={() => setTab("fix")}>
        To fix
      </button>
      {tab === "fix" ? <div data-finding-key="cdiq-1">Stage of the kidney disease</div> : null}
    </>
  );
}

describe("revealing an item on another tab", () => {
  beforeEach(() => {
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
      callback(0);
      return 0;
    });
    Element.prototype.scrollIntoView = vi.fn();
  });

  it("waits until the tab is shown before it focuses the item", async () => {
    const user = userEvent.setup();
    render(<RevealHarness onOpen={vi.fn()} />);
    await user.click(screen.getByRole("button", { name: "Reveal" }));
    expect(screen.getByRole("button", { name: "Reveal" })).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "To fix" }));
    expect(screen.getByText("Stage of the kidney disease")).toHaveFocus();
  });

  it("opens every section of To fix before it scrolls, so no section opening above moves the item away", async () => {
    const user = userEvent.setup();
    const onOpen = vi.fn();
    render(<RevealHarness onOpen={onOpen} />);
    await user.click(screen.getByRole("button", { name: "Reveal" }));
    expect(onOpen.mock.calls.map(([section]) => section)).toEqual([
      "to-fix:missing",
      "to-fix:necessity",
      "to-fix:specificity",
      "to-fix:finding",
      "to-fix:notes",
      "to-fix:questions",
    ]);
  });
});
