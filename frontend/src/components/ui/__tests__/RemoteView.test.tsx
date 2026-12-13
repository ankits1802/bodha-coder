import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RemoteView } from "../RemoteView";

const TEXT = { loading: "Loading projects", empty: "No projects yet", retry: "Try again" };
const EMPTY = { status: "success", data: [] as string[] } as const;

describe("RemoteView", () => {
  it("draws a page's empty list inside a panel when asked", () => {
    render(
      <RemoteView panel state={EMPTY} text={TEXT} isEmpty={(data) => data.length === 0} onRetry={() => undefined}>
        {() => null}
      </RemoteView>,
    );
    expect(screen.getByText("No projects yet").closest(".rounded-panel")).not.toBeNull();
  });

  it("leaves the empty state bare inside a panel that already frames it", () => {
    render(
      <RemoteView state={EMPTY} text={TEXT} isEmpty={(data) => data.length === 0} onRetry={() => undefined}>
        {() => null}
      </RemoteView>,
    );
    expect(screen.getByText("No projects yet").closest(".rounded-panel")).toBeNull();
  });
});
