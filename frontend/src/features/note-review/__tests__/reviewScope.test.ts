import { afterEach, describe, expect, it, vi } from "vitest";
import { urlFor } from "@/lib/api/client";
import type { QueuePage } from "@/lib/api/types";
import { getQueue } from "@/lib/api/work";
import { QUEUE_PATH, notePath } from "@/lib/paths";
import { forgetReviewOrder, parseScope, reviewOrder, scopeQuery } from "../useNoteData";

vi.mock("@/lib/api/work", () => ({ getQueue: vi.fn() }));

const ORDER = { items: [], total: 0 } as unknown as QueuePage;
const WEEK = parseScope(new URLSearchParams("lane=coder&folders=week&folder=2026-11-23&batch=run-1"));
const NEXT_WEEK = parseScope(new URLSearchParams("lane=coder&folders=week&folder=2026-11-30&batch=run-1"));

describe("the part of the queue a note was opened from", () => {
  afterEach(() => {
    forgetReviewOrder(WEEK);
    forgetReviewOrder(NEXT_WEEK);
    vi.mocked(getQueue).mockReset();
  });

  it("is read from the address and written into the next note and the way back", () => {
    expect(urlFor(notePath("note-2"), scopeQuery(WEEK))).toBe("/notes/note-2?lane=coder&folders=week&folder=2026-11-23&batch=run-1");
    expect(urlFor(QUEUE_PATH, scopeQuery(WEEK))).toBe("/queue?lane=coder&folders=week&folder=2026-11-23&batch=run-1");
    expect(urlFor(QUEUE_PATH, scopeQuery(parseScope(new URLSearchParams("folders=upload&batch=earlier"))))).toBe("/queue?folders=upload&batch=earlier");
  });

  it("limits Next and Previous to its folder and batch", async () => {
    vi.mocked(getQueue).mockResolvedValue(ORDER);

    await reviewOrder(WEEK);

    expect(getQueue).toHaveBeenCalledWith(expect.objectContaining({ lane: "coder", folder: "2026-11-23", batch: "run-1" }), "");
  });

  it("asks for each folder's own order every time a note moves on", async () => {
    vi.mocked(getQueue).mockResolvedValue(ORDER);

    await reviewOrder(WEEK);
    await reviewOrder(NEXT_WEEK);
    await reviewOrder(WEEK);

    expect(vi.mocked(getQueue).mock.calls.map(([query]) => query.folder)).toEqual(["2026-11-23", "2026-11-30", "2026-11-23"]);
  });
});
