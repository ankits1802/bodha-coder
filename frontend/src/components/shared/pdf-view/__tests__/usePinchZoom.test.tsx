import { fireEvent, render, screen } from "@testing-library/react";
import { useRef } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { usePinchZoom, type TouchZoom } from "../usePinchZoom";
import { clampPercent } from "../zoom";

function Pages({ zoom }: { zoom: TouchZoom }) {
  const scroller = useRef<HTMLDivElement>(null);
  usePinchZoom(scroller, zoom);
  return (
    <div ref={scroller} data-testid="pages">
      <div data-testid="content" />
    </div>
  );
}

function touch(x: number, y: number): Touch {
  return { clientX: x, clientY: y } as Touch;
}

function renderPages(change: Partial<TouchZoom> = {}) {
  const zoom = { percent: 80, fitted: true, zoomTo: vi.fn(), fitWidth: vi.fn(), ...change };
  render(<Pages zoom={zoom} />);
  return { zoom, pages: screen.getByTestId("pages"), content: screen.getByTestId("content") };
}

function tapTwice(pages: HTMLElement): void {
  for (const x of [100, 104]) fireEvent.touchEnd(pages, { touches: [], changedTouches: [touch(x, 200)] });
}

describe("zooming the PDF by touch", () => {
  beforeEach(() => {
    vi.stubGlobal("requestAnimationFrame", () => 0);
  });

  it("follows two fingers while they move and settles on their zoom when they lift", () => {
    const { zoom, pages, content } = renderPages();
    fireEvent.touchStart(pages, { touches: [touch(100, 100), touch(200, 100)] });
    fireEvent.touchMove(pages, { touches: [touch(50, 100), touch(250, 100)] });
    expect(content.style.transform).toBe("scale(2)");
    expect(zoom.zoomTo).not.toHaveBeenCalled();
    fireEvent.touchEnd(pages, { touches: [touch(50, 100)], changedTouches: [touch(250, 100)] });
    expect(content.style.transform).toBe("");
    expect(zoom.zoomTo).toHaveBeenCalledWith(160);
  });

  it("goes to 200% at two quick taps", () => {
    const fitted = renderPages();
    tapTwice(fitted.pages);
    expect(fitted.zoom.zoomTo).toHaveBeenCalledWith(200);
  });

  it("returns to the page's width when it is zoomed in", () => {
    const { zoom, pages } = renderPages({ fitted: false, percent: 200 });
    tapTwice(pages);
    expect(zoom.fitWidth).toHaveBeenCalledOnce();
    expect(zoom.zoomTo).not.toHaveBeenCalled();
  });

  it("stays between the smallest and the largest zoom", () => {
    expect([clampPercent(3), clampPercent(130), clampPercent(900)]).toEqual([25, 130, 400]);
  });
});
