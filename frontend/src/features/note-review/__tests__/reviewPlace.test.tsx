import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { urlFor } from "@/lib/api/client";
import type { QueuePage, QueueRow } from "@/lib/api/types";
import { getQueue } from "@/lib/api/work";
import { QUEUE_PATH } from "@/lib/paths";
import { holdQueueSearch } from "@/lib/queueSearch";
import { forgetReviewOrder, leaveReviewOrder, nextStepAfter, parseScope, reviewOrder, scopeQuery, useNeighbours } from "../useNoteData";
import { useReviewNavigation } from "../useReviewNavigation";

const router = vi.hoisted(() => ({ push: vi.fn(), replace: vi.fn() }));

vi.mock("next/navigation", () => ({ useRouter: () => router }));
vi.mock("@/lib/api/work", () => ({ getQueue: vi.fn(), getTodayCounts: vi.fn() }));
vi.mock("../useNoteData", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../useNoteData")>()),
  leaveReviewOrder: vi.fn(),
}));

const MINE_BY_IMPACT = "lane=coder&assigned=me&provider_id=provider-2&sort=impact&folders=month&folder=2026-11";
const PAGE_ONE = parseScope(new URLSearchParams(MINE_BY_IMPACT));
const PAGE_TWO = parseScope(new URLSearchParams(`${MINE_BY_IMPACT}&offset=50`));

function notes(first: number, count: number): QueueRow[] {
  return Array.from({ length: count }, (_, index) => ({ id: `note-${first + index}` }) as QueueRow);
}

function order(items: QueueRow[]): QueuePage {
  return { items, total: 60, page_size: 50 } as unknown as QueuePage;
}

function answerByPage(): void {
  vi.mocked(getQueue).mockImplementation((query) => Promise.resolve(query.offset === 50 ? order(notes(51, 10)) : order(notes(1, 50))));
}

describe("the place in the queue a note was opened from", () => {
  afterEach(() => {
    forgetReviewOrder(PAGE_ONE);
    forgetReviewOrder(PAGE_TWO);
  });

  it("asks for the order with the queue's page, sort and filters", async () => {
    vi.mocked(getQueue).mockResolvedValue(order(notes(51, 10)));

    await reviewOrder(PAGE_TWO);

    expect(getQueue).toHaveBeenCalledWith(
      expect.objectContaining({ lane: "coder", folder: "2026-11", assigned: "me", provider_id: "provider-2", sort: "impact", offset: 50 }),
      "",
    );
  });

  it("keeps the page, sort and filters on the way back to the queue", () => {
    expect(urlFor(QUEUE_PATH, scopeQuery(PAGE_TWO))).toBe("/queue?lane=coder&folders=month&folder=2026-11&provider_id=provider-2&assigned=me&sort=impact&offset=50");
  });

  it("moves on from the last note of a page to the first note of the next page", async () => {
    answerByPage();

    await expect(nextStepAfter("note-50", PAGE_ONE)).resolves.toEqual({ id: "note-51", offset: 50 });
  });

  it("offers the last note of the page before as Previous on the first note of a page", async () => {
    answerByPage();

    const { result } = renderHook(() => useNeighbours("note-51", PAGE_TWO));

    await waitFor(() => expect(result.current.previous).toEqual({ id: "note-50", offset: 0 }));
    expect(result.current.next).toEqual({ id: "note-52", offset: 50 });
    expect(result.current.index).toBe(51);
    expect(result.current.total).toBe(60);
  });

  it("takes a voided note out of the order and goes back to the same place in the queue", async () => {
    answerByPage();
    const { result } = renderHook(() => useReviewNavigation("note-52", PAGE_TWO));

    act(() => result.current.voided());

    expect(leaveReviewOrder).toHaveBeenCalledWith("note-52", PAGE_TWO);
    expect(router.push).toHaveBeenCalledWith("/queue?lane=coder&folders=month&folder=2026-11&provider_id=provider-2&assigned=me&sort=impact&offset=50");
  });

describe("a note opened from a searched queue", () => {
  const SEARCHED = parseScope(new URLSearchParams("lane=coder&folders=month&folder=2026-11&searched=1"));
  const PLAIN = parseScope(new URLSearchParams("lane=coder&folders=month&folder=2026-11"));

  afterEach(() => {
    holdQueueSearch("");
    forgetReviewOrder(SEARCHED);
    forgetReviewOrder(PLAIN);
  });

  it("asks for its order with the text the tab holds, which never enters an address", async () => {
    vi.mocked(getQueue).mockResolvedValue(order(notes(1, 3)));
    holdQueueSearch("Reyes");

    await reviewOrder(SEARCHED);
    await reviewOrder(PLAIN);

    expect(getQueue).toHaveBeenCalledWith(expect.objectContaining({ lane: "coder", folder: "2026-11" }), "Reyes");
    expect(getQueue).toHaveBeenLastCalledWith(expect.objectContaining({ lane: "coder", folder: "2026-11" }), "");
    expect(urlFor(QUEUE_PATH, scopeQuery(SEARCHED))).not.toContain("Reyes");
  });

  it("goes back to the queue without the search mark", () => {
    vi.mocked(getQueue).mockResolvedValue(order(notes(1, 3)));
    const { result } = renderHook(() => useReviewNavigation("note-2", SEARCHED));

    expect(result.current.backHref).toBe("/queue?lane=coder&folders=month&folder=2026-11");
  });
});
});
