import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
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

  it("keeps the data it has when a reload fails, with the error and Try again above it", async () => {
    const retry = vi.fn();
    const failed = { status: "success", data: ["Lakeside audit"], reloadError: "Can't reach Bodha Assure." } as const;
    render(
      <RemoteView state={failed} text={TEXT} onRetry={retry}>
        {(data) => <p>{data[0]}</p>}
      </RemoteView>,
    );
    expect(screen.getByText("Lakeside audit")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Can't reach Bodha Assure.");
    await userEvent.setup().click(screen.getByRole("button", { name: "Try again" }));
    expect(retry).toHaveBeenCalledTimes(1);
  });
});
