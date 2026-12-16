import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { searchHq } from "@/lib/api/hq";
import { getAccessLog } from "@/lib/api/practice";
import { searchNotes } from "@/lib/api/search";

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
  ])("travels in the body of a POST from %s, never in the address", async (_where, run, path, body) => {
    await run();

    expect(sent(fetchMock)).toEqual({ url: path, method: "POST", body });
  });
});
