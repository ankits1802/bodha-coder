import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { FixSection } from "../components/FixSection";

class FakeObserver {
  static made: FakeObserver[] = [];
  readonly callback: IntersectionObserverCallback;
  readonly observe = vi.fn();
  readonly disconnect = vi.fn();

  constructor(callback: IntersectionObserverCallback) {
    this.callback = callback;
    FakeObserver.made.push(this);
  }

  see(): void {
    this.callback([{ isIntersecting: true } as IntersectionObserverEntry], this as unknown as IntersectionObserver);
  }
}

function renderSection() {
  render(
    <FixSection section="missing" aside={2}>
      <p>Please document the provider signature.</p>
    </FixSection>,
  );
  return screen.getByRole("button", { name: /^Missing from the note/ });
}

afterEach(() => {
  vi.unstubAllGlobals();
  FakeObserver.made = [];
  document.documentElement.removeAttribute("data-motion");
});

describe("a To fix section", () => {
  it("is named by its heading in the accent colour and stays a toggle", () => {
    vi.stubGlobal("IntersectionObserver", undefined);
    const toggle = renderSection();
    expect(screen.getByRole("region", { name: "Missing from the note" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Missing from the note 2" })).toBeInTheDocument();
    expect(screen.getByText("Missing from the note")).toHaveClass("text-heading-accent", "font-bold");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
  });

  it("opens as it scrolls into view and stays open once seen, even after it is folded by hand", async () => {
    vi.stubGlobal("IntersectionObserver", FakeObserver);
    const user = userEvent.setup();
    const toggle = renderSection();
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(FakeObserver.made).toHaveLength(1);
    act(() => FakeObserver.made[0]?.see());
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByText("Please document the provider signature.")).toBeVisible();
    expect(FakeObserver.made[0]?.disconnect).toHaveBeenCalled();
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(FakeObserver.made).toHaveLength(1);
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
  });

  it("is simply open with Reduce motion on, and watches nothing", () => {
    vi.stubGlobal("IntersectionObserver", FakeObserver);
    document.documentElement.setAttribute("data-motion", "reduce");
    expect(renderSection()).toHaveAttribute("aria-expanded", "true");
    expect(FakeObserver.made).toHaveLength(0);
  });

  it("is simply open where the browser cannot tell what is in view", () => {
    vi.stubGlobal("IntersectionObserver", undefined);
    expect(renderSection()).toHaveAttribute("aria-expanded", "true");
  });
});
