import { describe, expect, it } from "vitest";
import type { FixItem } from "@/lib/api/types";
import { providerMessage } from "../fixMessage";
import { finding, noteDetail } from "./fixtures";
import { QUERY } from "./panelHarness";

const DIAGNOSIS = finding({ kind: "diagnosis", key: "dx:E11.9", action: "ask", choice: "ask", allowed: ["ask", "keep"], title: "Type of the diabetes", reasoning: "Which type of diabetes does the patient have?" });

function fix(key: string, change: Partial<FixItem> = {}): FixItem {
  return { key, group: "specificity", text: `Please document ${key}.`, finding_key: null, asked: false, left_out: false, ...change };
}

describe("the message to the provider", () => {
  it("runs the items first and the questions after them, worded as the ask dialog words them", () => {
    const detail = noteDetail([QUERY, DIAGNOSIS], { fixes: [fix("the stage", { provider_detail: "No stage is written." }), fix("the cause")] });
    expect(providerMessage(detail)).toEqual({
      lines: [
        { key: "the stage", text: "Please document the stage.", detail: "No stage is written." },
        { key: "the cause", text: "Please document the cause.", detail: null },
        { key: "cdiq-1", text: "Stage of the kidney disease", detail: null },
        { key: "dx:E11.9", text: "Which type of diabetes does the patient have?", detail: null },
      ],
      waiting: 0,
    });
  });

  it("leaves out what the coder left out and what was asked, and counts what waits for the next request", () => {
    const detail = noteDetail([{ ...QUERY, choice: "skip" }], { fixes: [fix("a", { left_out: true }), fix("b", { asked: true })] });
    expect(providerMessage(detail).lines).toEqual([]);
    const many = noteDetail([], { fixes: Array.from({ length: 12 }, (_, index) => fix(`item ${index}`)) });
    expect(providerMessage(many).lines).toHaveLength(10);
    expect(providerMessage(many).waiting).toBe(2);
  });
});
