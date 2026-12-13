import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RemoteView } from "../RemoteView";

const TEXT = { loading: "Loading projects", empty: "No projects yet", retry: "Try again" };
const EMPTY = { status: "success", data: [] as string[] } as const;

describe("RemoteView", () => {
  it("draws a page's empty list inside a panel when asked", () => {
    const { container } = render(
      <RemoteView panel state={EMPTY} text={TEXT} isEmpty={(data) => data.length === 0} onRetry={() => undefined}>
        {() => null}
      </RemoteView>,
    );
    const empty = screen.getByText("No projects yet").parentElement;
    expect(container.firstElementChild).not.toBe(empty);
    expect(container.firstElementChild?.firstElementChild).toBe(empty);
  });

  it("leaves the empty state bare inside a panel that already frames it", () => {
    const { container } = render(
      <RemoteView state={EMPTY} text={TEXT} isEmpty={(data) => data.length === 0} onRetry={() => undefined}>
        {() => null}
      </RemoteView>,
    );
    expect(container.firstElementChild).toBe(screen.getByText("No projects yet").parentElement);
  });
});
