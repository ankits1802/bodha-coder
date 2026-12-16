import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { searchHq } from "@/lib/api/hq";
import { searchNotes } from "@/lib/api/search";

const NAME = "Marisol Reyes";

function sent(fetchMock: ReturnType<typeof vi.fn<typeof fetch>>): { url: string; method: string; body: unknown } {
  const [url, init] = fetchMock.mock.calls[0] ?? [];
  return { url: String(url), method: init?.method ?? "GET", body: init?.body ? JSON.parse(String(init.body)) : null };
}

describe("text a person types to find a patient", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockResolvedValue(new Response(JSON.stringify({ items: [], practices: [], people: [], limit: 50 }), { status: 200, headers: { "Content-Type": "application/json" } }));
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    fetchMock.mockReset();
  });

  it.each([
    ["the search palette", () => searchNotes(NAME), "/api/search"],
    ["HQ's search", () => searchHq(NAME), "/api/hq/search"],
  ])("travels in the body of a POST from %s, never in the address", async (_where, run, path) => {
    await run();

    expect(sent(fetchMock)).toEqual({ url: path, method: "POST", body: { q: NAME } });
  });
});
