import { describe, expect, it } from "vitest";
import { heldView, type SectionsShown } from "../useHeldSections";
import { throughTo } from "../useQueueSelection";
import { NOVEMBER, ROW, page } from "./fixtures";
import { folderSection } from "../queueSections";

const LIST = [folderSection(NOVEMBER, "month")];
const PAGE = page([ROW]);
const HELD = { scope: "practice-1", list: LIST, openId: "2026-11", page: PAGE };
const LOADING = { status: "loading" } as const;

describe("the queue while it loads", () => {
  it("keeps the last folders and rows, marked as old, until the new list arrives", () => {
    const view = heldView({ state: LOADING, openId: null, rows: LOADING }, HELD);
    expect(view.stale).toBe(true);
    expect(view.openId).toBe("2026-11");
    expect(view.rows).toEqual({ status: "success", data: PAGE });
    expect(view.counts).toBe(PAGE);
  });

  it("keeps the rows of the folder still open, and lets a newly opened folder load on its own", () => {
    const state = { status: "success", data: LIST } as const;
    expect(heldView({ state, openId: "2026-11", rows: LOADING }, HELD).stale).toBe(true);
    const other = heldView({ state, openId: "2026-10", rows: LOADING }, HELD);
    expect(other.stale).toBe(false);
    expect(other.rows).toEqual(LOADING);
  });

  it("shows the first load and a failed load as they are", () => {
    const first: SectionsShown = { state: LOADING, openId: null, rows: LOADING };
    expect(heldView(first, null)).toEqual({ ...first, stale: false, counts: null });
    const failed: SectionsShown = { state: { status: "success", data: LIST }, openId: "2026-11", rows: { status: "error", error: "No connection" } };
    expect(heldView(failed, HELD)).toMatchObject({ rows: { status: "error", error: "No connection" }, stale: false });
  });
});

describe("selecting a run of notes", () => {
  it("takes every note between the last one ticked and this one, in either direction", () => {
    const order = ["a", "b", "c", "d"];
    expect(throughTo(order, "a", "c")).toEqual(["a", "b", "c"]);
    expect(throughTo(order, "d", "b")).toEqual(["b", "c", "d"]);
    expect(throughTo(order, null, "c")).toEqual(["c"]);
    expect(throughTo(order, "gone", "c")).toEqual(["c"]);
  });
});
