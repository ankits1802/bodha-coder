import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { FIX_ORDER, inFixOrder } from "../fixOrder";

interface Published {
  components: { schemas: Record<string, { properties: Record<string, { enum?: string[] }> }> };
}

const OPENAPI = join(process.cwd(), "openapi.json");

describe("the order of what the provider could fix", () => {
  it("runs from what is missing from the note to the questions", () => {
    expect(FIX_ORDER).toEqual(["missing", "necessity", "specificity", "finding", "notes", "questions"]);
  });

  it("is the order the API publishes for the provider's lines", () => {
    const published = JSON.parse(readFileSync(OPENAPI, "utf8")) as Published;
    expect(published.components.schemas.ProviderFix?.properties.section?.enum).toEqual([...FIX_ORDER]);
  });

  it("sorts by section and keeps the order the items came in within one section", () => {
    const items = [
      { id: "a", section: "questions" },
      { id: "b", section: "finding" },
      { id: "c", section: "missing" },
      { id: "d", section: "finding" },
      { id: "e", section: "necessity" },
    ] as const;
    expect(inFixOrder(items, (item) => item.section).map((item) => item.id)).toEqual(["c", "e", "b", "d", "a"]);
  });
});
