import { describe, expect, it } from "vitest";
import { fitPercent, largerStep, outputScale, pageAtLine, pageSize, scaleAt, smallerStep } from "../zoom";

describe("zoom", () => {
  it("calls a page drawn at 96 CSS pixels per inch 100%", () => {
    expect(scaleAt(100)).toBeCloseTo(4 / 3, 9);
    expect(scaleAt(75)).toBeCloseTo(1, 9);
  });

  it("fits the widest page to the room it has, and shows actual size before the room is known", () => {
    expect(fitPercent(816, 612)).toBeCloseTo(100, 9);
    expect(fitPercent(408, 612)).toBeCloseTo(50, 9);
    expect(fitPercent(0, 612)).toBe(100);
    expect(fitPercent(-32, 612)).toBe(100);
  });

  it("steps through the zoom levels from wherever fitting left it", () => {
    expect(largerStep(100)).toBe(125);
    expect(largerStep(87.2)).toBe(100);
    expect(largerStep(100.3)).toBe(125);
    expect(largerStep(400)).toBeNull();
    expect(smallerStep(100)).toBe(75);
    expect(smallerStep(87.2)).toBe(75);
    expect(smallerStep(25)).toBeNull();
  });

  it("sizes a page in whole CSS pixels", () => {
    expect(pageSize({ width: 612, height: 792 }, scaleAt(125))).toEqual({ width: 1020, height: 1320 });
    expect(pageSize({ width: 600, height: 800 }, scaleAt(125))).toEqual({ width: 1000, height: 1333 });
  });

  it("draws at the device pixel ratio unless the canvas would pass 16 million pixels", () => {
    expect(outputScale(1000, 1000, 2)).toBe(2);
    expect(outputScale(4000, 4000, 2)).toBeCloseTo(1.024, 9);
    expect(outputScale(0, 1000, 2)).toBe(2);
  });

  it("names the page that crosses the middle of the view", () => {
    expect(pageAtLine([0, 1000, 2000], 500)).toBe(1);
    expect(pageAtLine([0, 1000, 2000], 1500)).toBe(2);
    expect(pageAtLine([0, 1000, 2000], 2500)).toBe(3);
    expect(pageAtLine([100, 1100], 50)).toBe(1);
  });
});
