import { describe, expect, it } from "vitest";
import { scriptSafeJson } from "../pricing/pricingJsonLd";

describe("structured data inside a script element", () => {
  it("writes no opening angle bracket and still reads back as the same text", () => {
    const written = scriptSafeJson({ name: "Complete </script>" });
    expect(written).toBe('{"name":"Complete \\u003c/script>"}');
    expect(JSON.parse(written)).toEqual({ name: "Complete </script>" });
  });
});
