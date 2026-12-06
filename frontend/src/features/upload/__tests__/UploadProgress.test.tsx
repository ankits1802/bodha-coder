import { fireEvent, render, screen } from "@testing-library/react";
import type { MouseEvent } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { UploadProgress } from "../components/UploadProgress";

function renderWithLinks(follow: (event: MouseEvent) => void = vi.fn()) {
  return render(
    <>
      <a href="/queue" onClick={follow}>
        Review queue
      </a>
      <a href="/upload" onClick={follow}>
        Upload notes
      </a>
      <UploadProgress progress={{ sent: 1250, total: 5000 }} />
    </>,
  );
}

function routed() {
  return vi.fn((event: MouseEvent) => event.preventDefault());
}

beforeEach(() => {
  window.history.replaceState(null, "", "/upload");
});

describe("UploadProgress", () => {
  it("takes the focus to its heading when it replaces the table", () => {
    renderWithLinks();
    expect(screen.getByRole("heading", { name: "Sending notes" })).toHaveFocus();
    expect(screen.getByText("1,250 of 5,000 sent")).toBeInTheDocument();
  });

  it("asks before a link in the app leaves the page while notes are sent, and stays when told to", () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValue(false);
    const follow = routed();
    renderWithLinks(follow);
    expect(fireEvent.click(screen.getByRole("link", { name: "Review queue" }))).toBe(false);
    expect(ask).toHaveBeenCalledWith("Stop sending notes and leave this page?");
    expect(follow).not.toHaveBeenCalled();
  });

  it("lets the person leave when they choose to, and never asks for a link to this page", () => {
    const ask = vi.spyOn(window, "confirm").mockReturnValue(true);
    const follow = routed();
    renderWithLinks(follow);
    fireEvent.click(screen.getByRole("link", { name: "Review queue" }));
    fireEvent.click(screen.getByRole("link", { name: "Upload notes" }));
    expect(ask).toHaveBeenCalledTimes(1);
    expect(follow).toHaveBeenCalledTimes(2);
  });

  it("asks the browser to hold the page while it shows, and stops asking once it has gone", () => {
    const { unmount } = renderWithLinks();
    expect(fireEvent(window, new Event("beforeunload", { cancelable: true }))).toBe(false);
    unmount();
    expect(fireEvent(window, new Event("beforeunload", { cancelable: true }))).toBe(true);
  });
});
