import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PdfPage } from "../PdfPage";
import type { LoadedPage } from "../usePdfDocument";
import { LETTER, fakePdf, page, run } from "./fakePdf";

async function loadedPage(): Promise<{ loaded: LoadedPage; released: number[]; rendered: number[] }> {
  const pdf = fakePdf([page(run("Page one", 50, 700))]);
  const source = await pdf.file.page(1);
  return { loaded: { source, frame: source.frame }, released: pdf.released, rendered: pdf.rendered };
}

describe("PdfPage", () => {
  it("draws a page near the view and lets go of its memory once it is far away", async () => {
    const { loaded, released, rendered } = await loadedPage();
    const view = render(<PdfPage page={loaded} number={1} count={1} scale={1} near boxes={[]} />);
    await waitFor(() => expect(rendered).toEqual([1]));
    expect(released).toEqual([]);

    view.rerender(<PdfPage page={loaded} number={1} count={1} scale={1} near={false} boxes={[]} />);

    expect(released).toEqual([1]);
    expect(screen.getByRole("img", { name: "Page 1 of 1" })).toHaveAttribute("width", "0");
  });

  it("has nothing to let go of for a page that was never drawn", async () => {
    const { loaded, released } = await loadedPage();
    render(<PdfPage page={loaded} number={2} count={2} scale={1} near={false} boxes={[]} />);
    expect(released).toEqual([]);
  });

  it("says a page that could not be read could not be shown, at the size of the others", () => {
    const { container } = render(<PdfPage page={{ source: null, frame: LETTER }} number={2} count={3} scale={1} near boxes={[]} />);
    expect(screen.getByText("This page could not be shown")).toBeInTheDocument();
    expect(screen.queryByRole("img")).not.toBeInTheDocument();
    expect(container.querySelector("[data-page='2']")).toHaveStyle({ width: "600px", height: "800px" });
  });
});
