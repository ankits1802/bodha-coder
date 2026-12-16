import { describe, expect, it } from "vitest";
import { rememberedParams, withLasting } from "../useRememberedParams";

const LASTING = ["folders"];

describe("remembered address parameters", () => {
  it("keeps only the remembered keys that have a value", () => {
    expect(rememberedParams(new URLSearchParams("lane=coder&search=reyes&folders=week&sort="), ["lane", "sort", "folders"])).toBe("lane=coder&folders=week");
  });

  it("adds a lasting key the address leaves out and nothing else", () => {
    expect(withLasting(new URLSearchParams("lane=coder"), "lane=approve&assigned=me&folders=week", LASTING)).toBe("lane=coder&folders=week");
  });

  it("leaves an address that names the lasting key, or that has nothing to add, as it is", () => {
    expect(withLasting(new URLSearchParams("folders=month&folder=2026-11"), "folders=week", LASTING)).toBeNull();
    expect(withLasting(new URLSearchParams("lane=coder"), "lane=approve", LASTING)).toBeNull();
    expect(withLasting(new URLSearchParams("lane=coder"), null, LASTING)).toBeNull();
  });
});
