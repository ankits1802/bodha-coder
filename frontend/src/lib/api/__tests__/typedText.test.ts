import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { signInReturningHere } from "@/lib/api/client";
import { searchHq } from "@/lib/api/hq";
import { getAccessLog } from "@/lib/api/practice";
import { searchNotes } from "@/lib/api/search";
import { getQueue, getQueueBatches, getQueueFolders } from "@/lib/api/work";

const NAME = "Marisol Reyes";
const BORN = "1959-03-02";
const LOG_FILTERS = { start: "2026-11-01", end: "2026-11-27", user_id: null, action: null, note_id: null, patient: NAME, birth_date: BORN };

function sent(fetchMock: ReturnType<typeof vi.fn<typeof fetch>>): { url: string; method: string; body: unknown } {
  const [url, init] = fetchMock.mock.calls[0] ?? [];
  return { url: String(url), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : null };
}

describe("text a person types to find a patient", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    const answer = { items: [], practices: [], people: [], actions: [], limit: 50, total: 0, offset: 0, page_size: 200 };
    fetchMock.mockResolvedValue(new Response(JSON.stringify(answer), { status: 200, headers: { "Content-Type": "application/json" } }));
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    fetchMock.mockReset();
  });

  it.each([
    ["the search palette", () => searchNotes(NAME), "/api/search", { q: NAME }],
    ["HQ's search", () => searchHq(NAME), "/api/hq/search", { q: NAME }],
    ["the access log", () => getAccessLog(LOG_FILTERS, 200), "/api/access-log/search", { ...LOG_FILTERS, offset: 200 }],
    ["the queue's rows", () => getQueue({ lane: "coder", folder: "2026-11", offset: 50 }, NAME), "/api/notes/search", { lane: "coder", folder: "2026-11", offset: 50, search: NAME }],
    ["the queue's folders", () => getQueueFolders({ lane: "coder", by: "week" }, NAME), "/api/notes/folders/search", { lane: "coder", by: "week", search: NAME }],
    ["the queue's batches", () => getQueueBatches({ lane: "coder" }, NAME), "/api/notes/batches/search", { lane: "coder", search: NAME }],
  ])("travels in the body of a POST from %s, never in the address", async (_where, run, path, body) => {
    await run();

    expect(sent(fetchMock)).toEqual({ url: path, method: "POST", body });
  });

  it("leaves the queue a plain GET when nothing was typed", async () => {
    await getQueue({ lane: "coder", offset: 50 });

    expect(sent(fetchMock)).toEqual({ url: "/api/notes?lane=coder&offset=50", method: "GET", body: null });
  });
});

describe("the address the sign-in page returns to", () => {
  afterEach(() => {
    window.history.replaceState(null, "", "/");
  });

  it("keeps the page and its other filters but drops anything typed to find a patient", () => {
    window.history.replaceState(null, "", `/insights/access-log?start=2026-11-01&patient=Reyes&born=${BORN}&birth_date=${BORN}&note=note-1`);
    expect(signInReturningHere()).toBe(`/sign-in?next=${encodeURIComponent("/insights/access-log?start=2026-11-01&note=note-1")}`);

    window.history.replaceState(null, "", "/queue?lane=coder&search=Reyes&q=Reyes");
    expect(signInReturningHere()).toBe(`/sign-in?next=${encodeURIComponent("/queue?lane=coder")}`);
  });
});
